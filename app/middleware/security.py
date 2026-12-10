"""Security hardening middleware (audit findings #3, #13, #14, #16, #17).

- SecurityHeadersMiddleware: CSP, X-Content-Type-Options, Referrer-Policy,
  X-Frame-Options on every response.
- BodySizeLimitMiddleware: rejects requests whose Content-Length exceeds
  MAX_BODY_BYTES (default 10 MiB) with 413 before routing.
- AdminIPAllowlistMiddleware: legacy guard kept for any future /admin
  mount. No SQLAdmin panel is mounted anymore (PostgreSQL is used
  directly); the class now ignores spoofable X-Forwarded-For unless
  TRUST_X_FORWARDED_FOR=true.

Note: the body limit keys off Content-Length; chunked bodies without the
header are not covered (documented residual).
"""

from __future__ import annotations

import logging
import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("fieldforesight.security")

# Strict API CSP: JSON responses need no scripts/eval at all. The relaxed
# variant is applied ONLY to the interactive docs pages (Swagger UI needs
# inline script/eval) and only in non-production (docs are off in prod).
CSP = (
    "default-src 'none'; "
    "script-src 'none'; "
    "style-src 'none'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'; "
    "form-action 'none'"
)
CSP_DOCS = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; "
    "font-src 'self' data: https:; "
    "connect-src 'self' https: http://localhost:* http://127.0.0.1:*; "
    "frame-ancestors 'self'; "
    "base-uri 'self'"
)


def _is_production() -> bool:
    env = os.getenv("ENVIRONMENT", "").strip().lower()
    return env == "production" or os.getenv("RENDER", "").strip().lower() == "true"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        csp = CSP_DOCS if path.startswith(("/docs", "/redoc", "/openapi.json")) else CSP
        response.headers.setdefault("Content-Security-Policy", csp)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return response


def _max_body_bytes() -> int:
    try:
        return int(os.getenv("MAX_BODY_BYTES", str(10 * 1024 * 1024)))
    except ValueError:
        return 10 * 1024 * 1024


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        raw = request.headers.get("content-length")
        if raw:
            try:
                if int(raw) > _max_body_bytes():
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request body too large"},
                    )
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
        return await call_next(request)


_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class AdminIPAllowlistMiddleware(BaseHTTPMiddleware):
    """IP restriction for the SQLAdmin panel mounted at /admin (#13)."""

    def __init__(self, app):
        super().__init__(app)
        allowed = os.getenv("ADMIN_ALLOWED_IPS", "").strip()
        self.allowed = {ip.strip() for ip in allowed.split(",") if ip.strip()}
        if not self.allowed and _is_production():
            logger.warning(
                "ADMIN_ALLOWED_IPS not set in production: SQLAdmin restricted to loopback. "
                "Set ADMIN_ALLOWED_IPS to your VPN/admin IPs."
            )

    def _client_ip(self, request: Request) -> str:
        # X-Forwarded-For is client-controlled unless a trusted proxy in
        # front overwrites it; only honor it when explicitly enabled.
        if os.getenv("TRUST_X_FORWARDED_FOR", "").strip().lower() == "true":
            forwarded = request.headers.get("X-Forwarded-For")
            if forwarded:
                return forwarded.split(",")[0].strip()
        return request.client.host if request.client else ""

    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/admin"):
            if self.allowed:
                if self._client_ip(request) not in self.allowed:
                    return JSONResponse(status_code=403, content={"detail": "Admin panel access denied"})
            elif _is_production():
                if self._client_ip(request) not in _LOOPBACK:
                    return JSONResponse(status_code=403, content={"detail": "Admin panel access denied"})
        return await call_next(request)
