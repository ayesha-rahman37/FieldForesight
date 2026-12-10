"""Ollama open-weight fallback client (self-hosted qwen2.5:3b).

Provider order everywhere: Groq/Gemini -> Ollama -> rule-based fallback.
This client is only ever called AFTER the cloud providers fail, and its
output still goes through the same guardrails/validation as cloud output.

Configuration (environment only, never hardcoded):
  OLLAMA_URL      e.g. http://localhost:11434 (local) or the authenticated
                  Hugging Face Space wrapper URL (production, port 7860)
  OLLAMA_MODEL    default "qwen2.5:3b" (coder variants are refused)
  OLLAMA_API_KEY  optional Bearer key for the wrapper API
  OLLAMA_TIMEOUT  seconds, default 30 (clamped 1..120)

Missing/unreachable/timing-out Ollama must never crash the app: every
entry point returns None / a not-reachable status instead of raising.
Secrets (API key, credentialed URL parts) are never logged or returned.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

logger = logging.getLogger("fieldforesight.ollama")

DEFAULT_MODEL = "qwen2.5:3b"
_MAX_ATTEMPTS = 2  # initial try + exactly one retry


def ollama_configured() -> bool:
    return bool(os.getenv("OLLAMA_URL", "").strip())


def ollama_model() -> str:
    model = os.getenv("OLLAMA_MODEL", "").strip() or DEFAULT_MODEL
    if "coder" in model.lower():
        logger.warning("ollama coder model refused (advisory/chat need general model); using default")
        return DEFAULT_MODEL
    return model


def _base_url() -> str:
    return os.getenv("OLLAMA_URL", "").strip().rstrip("/")


def _timeout() -> float:
    try:
        return max(1.0, min(120.0, float(os.getenv("OLLAMA_TIMEOUT", "30"))))
    except ValueError:
        return 30.0


def _headers() -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    key = os.getenv("OLLAMA_API_KEY", "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _post_json(path: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """POST with exactly one retry on transient failure. None on failure."""
    if not ollama_configured():
        return None
    import requests

    url = f"{_base_url()}{path}"
    last_status: Optional[int] = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            resp = requests.post(url, headers=_headers(), json=payload, timeout=_timeout())
            last_status = resp.status_code
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except Exception:
                    return None
                return data if isinstance(data, dict) else None
            if resp.status_code < 500:
                logger.warning(
                    "ollama provider=%s model=%s http=%s attempt=%s (no retry)",
                    "ollama", ollama_model(), resp.status_code, attempt,
                )
                return None
            logger.warning(
                "ollama provider=%s model=%s http=%s attempt=%s (will retry once)",
                "ollama", ollama_model(), resp.status_code, attempt,
            )
        except Exception as exc:  # noqa: BLE001 - fallback handles it
            logger.warning(
                "ollama provider=%s model=%s error=%s attempt=%s",
                "ollama", ollama_model(), type(exc).__name__, attempt,
            )
    logger.warning("ollama exhausted retries status=%s", last_status)
    return None


def ollama_chat(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    json_mode: bool = False,
    max_tokens: int = 700,
) -> Optional[str]:
    """Chat completion via Ollama native /api/chat. None on any failure."""
    if not ollama_configured():
        return None
    payload: Dict[str, Any] = {
        "model": ollama_model(),
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature, "num_predict": max_tokens},
    }
    if json_mode:
        payload["format"] = "json"
    data = _post_json("/api/chat", payload)
    if not data:
        return None
    content = (data.get("message") or {}).get("content") or ""
    content = str(content).strip()
    return content or None


def ollama_generate(
    prompt: str,
    system: Optional[str] = None,
    temperature: float = 0.2,
    json_mode: bool = False,
) -> Optional[str]:
    """Single-prompt generate via /api/generate. None on any failure."""
    if not ollama_configured():
        return None
    payload: Dict[str, Any] = {
        "model": ollama_model(),
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if system:
        payload["system"] = system
    if json_mode:
        payload["format"] = "json"
    data = _post_json("/api/generate", payload)
    if not data:
        return None
    content = str(data.get("response") or "").strip()
    return content or None


def ollama_status() -> Dict[str, Any]:
    """Health for status endpoints. Never exposes key or URL."""
    configured = ollama_configured()
    model = ollama_model()
    if not configured:
        return {
            "configured": False,
            "reachable": False,
            "model": model,
            "error": "OLLAMA_URL not set",
        }
    import requests

    base = _base_url()
    for path in ("/api/tags", "/health"):
        try:
            resp = requests.get(f"{base}{path}", headers=_headers(), timeout=min(_timeout(), 10.0))
            if resp.status_code == 200:
                models = []
                try:
                    data = resp.json()
                    if isinstance(data, dict):
                        models = [str(m.get("name")) for m in data.get("models", []) if isinstance(m, dict)]
                except Exception:
                    pass
                return {"configured": True, "reachable": True, "model": model, "models": models[:20]}
        except Exception as exc:  # noqa: BLE001
            logger.warning("ollama health probe failed error=%s", type(exc).__name__)
            return {"configured": True, "reachable": False, "model": model, "error": type(exc).__name__}
    return {"configured": True, "reachable": False, "model": model, "error": "unhealthy"}
