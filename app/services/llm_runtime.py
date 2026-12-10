"""Runtime helpers shared by the advisory LLM providers.

This module is intentionally dependency-light (stdlib + ``requests``) so it can
be imported by tests and by the connectivity diagnostic script without pulling
in the prediction/ML stack.

It provides:
- LLM settings read from environment variables (timeouts, retries, budget).
- A tiny per-provider circuit breaker (in-process, thread-safe).
- Error classification (network / timeout / proxy / http status).
- An in-memory metrics store summarising fallback usage over the last N hours.
- An outbound connectivity probe used by the admin diagnostic endpoint.

No secrets are ever logged or returned from this module.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
from collections import Counter, deque
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlsplit, urlunsplit

import requests

logger = logging.getLogger(__name__)

# Environment variable names / defaults for the advisory LLM runtime.
ENV_LLM_TIMEOUT = "LLM_TIMEOUT_SECONDS"
ENV_LLM_MAX_RETRIES = "LLM_MAX_RETRIES"
ENV_LLM_CIRCUIT_SECONDS = "LLM_CIRCUIT_BREAKER_SECONDS"
ENV_LLM_TOTAL_BUDGET = "LLM_TOTAL_BUDGET_SECONDS"
ENV_METRICS_MAX_EVENTS = "ADVISORY_METRICS_MAX_EVENTS"

DEFAULT_LLM_TIMEOUT = 4.0
DEFAULT_LLM_MAX_RETRIES = 1
DEFAULT_LLM_CIRCUIT_SECONDS = 60.0
DEFAULT_LLM_TOTAL_BUDGET = 8.0
DEFAULT_METRICS_MAX_EVENTS = 5000


def _env_float(name: str, default: float, minimum: float) -> float:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return max(minimum, float(str(raw).strip()))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int, minimum: int) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return max(minimum, int(float(str(raw).strip())))
    except (TypeError, ValueError):
        return default


def get_llm_settings() -> Dict[str, float]:
    """Return the current LLM timeouts/retry budget (read fresh from env)."""
    return {
        "timeout_seconds": _env_float(ENV_LLM_TIMEOUT, DEFAULT_LLM_TIMEOUT, 0.1),
        "max_retries": _env_int(ENV_LLM_MAX_RETRIES, DEFAULT_LLM_MAX_RETRIES, 0),
        "circuit_breaker_seconds": _env_float(
            ENV_LLM_CIRCUIT_SECONDS, DEFAULT_LLM_CIRCUIT_SECONDS, 0.0
        ),
        "total_budget_seconds": _env_float(
            ENV_LLM_TOTAL_BUDGET, DEFAULT_LLM_TOTAL_BUDGET, 0.5
        ),
    }


def classify_error(exc: BaseException) -> str:
    """Map an exception to a short, non-sensitive error category."""
    if isinstance(exc, requests.exceptions.Timeout):
        return "timeout"
    if isinstance(exc, requests.exceptions.ProxyError):
        return "proxy_error"
    if isinstance(exc, requests.exceptions.SSLError):
        return "ssl_error"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "network_error"
    if isinstance(exc, requests.exceptions.RequestException):
        return "request_error"
    return type(exc).__name__


# ---------------------------------------------------------------------------
# Circuit breaker
# ---------------------------------------------------------------------------
_circuit_lock = threading.Lock()
_circuit_open_until: Dict[str, float] = {}
_circuit_last_error: Dict[str, str] = {}


def is_circuit_open(provider: str) -> bool:
    with _circuit_lock:
        until = _circuit_open_until.get(provider)
        if until is None:
            return False
        if time.monotonic() >= until:
            _circuit_open_until.pop(provider, None)
            _circuit_last_error.pop(provider, None)
            return False
        return True


def circuit_remaining_seconds(provider: str) -> float:
    with _circuit_lock:
        until = _circuit_open_until.get(provider)
        if until is None:
            return 0.0
        return max(0.0, until - time.monotonic())


def record_llm_failure(
    provider: str,
    error_type: Optional[str] = None,
    circuit_seconds: Optional[float] = None,
) -> None:
    """Open the circuit for a provider after a failed live attempt."""
    settings = get_llm_settings()
    seconds = settings["circuit_breaker_seconds"] if circuit_seconds is None else circuit_seconds
    with _circuit_lock:
        _circuit_last_error[provider] = error_type or "unknown_error"
        if seconds <= 0:
            _circuit_open_until.pop(provider, None)
            return
        _circuit_open_until[provider] = time.monotonic() + seconds
    logger.warning(
        "llm_circuit_opened provider=%s seconds=%.1f error_type=%s",
        provider,
        seconds,
        error_type or "unknown_error",
    )


def record_llm_success(provider: str) -> None:
    with _circuit_lock:
        _circuit_open_until.pop(provider, None)
        _circuit_last_error.pop(provider, None)


def reset_circuit_breaker() -> None:
    """Clear breaker state (used by tests and diagnostics)."""
    with _circuit_lock:
        _circuit_open_until.clear()
        _circuit_last_error.clear()


def get_circuit_status() -> Dict[str, Dict[str, Any]]:
    with _circuit_lock:
        return {
            provider: {
                "open": time.monotonic() < until,
                "remaining_seconds": round(max(0.0, until - time.monotonic()), 2),
                "last_error": _circuit_last_error.get(provider),
            }
            for provider, until in _circuit_open_until.items()
        }


# ---------------------------------------------------------------------------
# Advisory metrics (fallback percentage monitoring)
# ---------------------------------------------------------------------------
_metrics_lock = threading.Lock()
_advisory_events: deque = deque(maxlen=_env_int(ENV_METRICS_MAX_EVENTS, DEFAULT_METRICS_MAX_EVENTS, 100))


def record_advisory_call(
    *,
    provider: str,
    source: str,
    is_fallback: bool,
    latency_ms: float,
    error_type: Optional[str] = None,
    mode: Optional[str] = None,
) -> None:
    """Record one advisory call for monitoring.

    Deliberately contains no crop/region/user identifiers so the log stream is
    free of personal data.
    """
    event = {
        "timestamp": time.time(),
        "provider": provider or "unknown",
        "source": source or "unknown",
        "is_fallback": bool(is_fallback),
        "latency_ms": round(float(latency_ms or 0.0), 2),
        "error_type": error_type,
        "mode": mode,
    }
    with _metrics_lock:
        _advisory_events.append(event)

    logger.info(
        "advisory_call provider=%s source=%s is_fallback=%s latency_ms=%.1f error_type=%s mode=%s",
        event["provider"],
        event["source"],
        event["is_fallback"],
        event["latency_ms"],
        event["error_type"] or "none",
        event["mode"] or "unknown",
    )


def reset_advisory_metrics() -> None:
    """Clear in-memory advisory metrics (used by tests)."""
    with _metrics_lock:
        _advisory_events.clear()


def get_advisory_metrics(hours: int = 24) -> Dict[str, Any]:
    """Summarise advisory provider/fallback usage for the last ``hours``."""
    hours = max(1, min(int(hours or 24), 24 * 7))
    cutoff = time.time() - hours * 3600
    with _metrics_lock:
        events = [e for e in _advisory_events if e["timestamp"] >= cutoff]

    total = len(events)
    fallback_count = sum(1 for e in events if e["is_fallback"])
    by_provider = Counter(e["provider"] for e in events)
    by_source = Counter(e["source"] for e in events)
    errors = Counter(e["error_type"] for e in events if e["error_type"])
    latencies = [e["latency_ms"] for e in events]

    return {
        "window_hours": hours,
        "total_calls": total,
        "fallback_calls": fallback_count,
        "llm_calls": total - fallback_count,
        "fallback_percentage": round((fallback_count / total) * 100.0, 2) if total else 0.0,
        "average_latency_ms": round(sum(latencies) / total, 2) if total else 0.0,
        "by_provider": dict(by_provider),
        "by_source": dict(by_source),
        "by_error_type": dict(errors),
        "circuit_breaker": get_circuit_status(),
        "note": "In-memory metrics for this API process; reset on restart.",
    }


# ---------------------------------------------------------------------------
# Outbound connectivity diagnostics
# ---------------------------------------------------------------------------
_PROXY_ENV_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")


def _redact_proxy(value: Optional[str]) -> Optional[str]:
    """Strip credentials from a proxy URL before exposing it."""
    if not value:
        return None
    try:
        candidate = value if "://" in value else f"http://{value}"
        parts = urlsplit(candidate)
        if not parts.hostname:
            return "<unparseable>"
        netloc = parts.hostname
        if parts.port:
            netloc = f"{netloc}:{parts.port}"
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        return "<unparseable>"


def _probe_host(host: str, http_url: str, timeout: float) -> Dict[str, Any]:
    result: Dict[str, Any] = {"host": host, "port": 443}

    # DNS
    dns_start = time.monotonic()
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = sorted({info[4][0] for info in infos})
        result["dns"] = {
            "ok": True,
            "addresses": addresses[:5],
            "latency_ms": round((time.monotonic() - dns_start) * 1000.0, 2),
        }
    except Exception as exc:  # noqa: BLE001 - diagnostic best effort
        result["dns"] = {
            "ok": False,
            "error_type": type(exc).__name__,
            "latency_ms": round((time.monotonic() - dns_start) * 1000.0, 2),
        }

    # TCP connect
    tcp_start = time.monotonic()
    sock = None
    try:
        sock = socket.create_connection((host, 443), timeout=timeout)
        result["tcp"] = {
            "ok": True,
            "latency_ms": round((time.monotonic() - tcp_start) * 1000.0, 2),
        }
    except Exception as exc:  # noqa: BLE001
        result["tcp"] = {
            "ok": False,
            "error_type": classify_error(exc),
            "error": type(exc).__name__,
            "latency_ms": round((time.monotonic() - tcp_start) * 1000.0, 2),
        }
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass

    # HTTP (unauthenticated; a 401/403 still proves the endpoint is reachable)
    http_start = time.monotonic()
    try:
        resp = requests.get(http_url, timeout=timeout)
        result["http"] = {
            "ok": True,
            "status_code": resp.status_code,
            "latency_ms": round((time.monotonic() - http_start) * 1000.0, 2),
        }
    except Exception as exc:  # noqa: BLE001
        result["http"] = {
            "ok": False,
            "error_type": classify_error(exc),
            "error": type(exc).__name__,
            "latency_ms": round((time.monotonic() - http_start) * 1000.0, 2),
        }

    return result


def run_connectivity_check() -> Dict[str, Any]:
    """Probe DNS/TCP/HTTP access to Groq and Gemini without changing settings."""
    settings = get_llm_settings()
    timeout = min(settings["timeout_seconds"], 4.0)
    targets = {
        "groq": ("api.groq.com", "https://api.groq.com/openai/v1/models"),
        "gemini": (
            "generativelanguage.googleapis.com",
            "https://generativelanguage.googleapis.com/v1beta/models",
        ),
    }

    proxy_env = {name: bool(os.getenv(name)) for name in _PROXY_ENV_VARS}
    proxy_env["NO_PROXY_value"] = os.getenv("NO_PROXY") or os.getenv("no_proxy")

    proxy_resolution: Dict[str, Any] = {}
    for provider, (_, url) in targets.items():
        try:
            proxies = requests.utils.get_environ_proxies(url)
            proxy_resolution[provider] = {
                "requests_will_use_proxy": bool(proxies),
                "proxies": {k: _redact_proxy(v) for k, v in proxies.items()},
            }
        except Exception as exc:  # noqa: BLE001
            proxy_resolution[provider] = {"error_type": type(exc).__name__}

    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "llm_mode": (os.getenv("LLM_MODE", "replay") or "replay").strip().lower(),
        "keys_present": {
            "GROQ_API_KEY": bool(os.getenv("GROQ_API_KEY")),
            "GEMINI_API_KEY": bool(os.getenv("GEMINI_API_KEY")),
        },
        "models": {
            "groq": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "gemini": os.getenv("GEMINI_MODEL", "gemini-1.5-flash"),
        },
        "settings": settings,
        "requests_trust_env": requests.Session().trust_env,
        "proxy_env_present": proxy_env,
        "proxy_resolution": proxy_resolution,
        "checks": {
            provider: _probe_host(host, url, timeout)
            for provider, (host, url) in targets.items()
        },
        "circuit_breaker": get_circuit_status(),
    }


if __name__ == "__main__":  # pragma: no cover - manual diagnostic script
    import json

    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run_connectivity_check(), ensure_ascii=False, indent=2))
