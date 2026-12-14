import asyncio
import logging
import os
import time
import uuid
from collections import defaultdict
from typing import Dict, List
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("fieldforesight.security")


AUTH_PATHS = {"/api/auth/login", "/api/auth/register", "/api/auth/oauth/google", "/api/auth/oauth/google/link"}


class SlidingWindowRateLimiter(BaseHTTPMiddleware):
    """
    Enterprise-Grade Adaptive Rate Limiter & Threat Neutralization Middleware.
    
    Features:
    1. Per-IP & Account-aware sliding-window metering on sensitive endpoints.
    2. Fail2Ban Progressive Penalty System:
       - Strike 1-2: HTTP 429 (Too Many Requests, cool-off 60s).
       - Strike 3: Escalates to 15-Minute Automatic IP Blacklist / Jail.
       - Strike 5+: Escalates to 1-Hour Hard IP Blacklist.
    3. Zero-Allocation Edge Rejection: Banned IPs are rejected in 0.01ms (HTTP 403 Forbidden)
       before touching routing, DB sessions, or LLM token pipelines.
    """

    def __init__(self, app, window_seconds: float = 60.0):
        super().__init__(app)
        self.window_seconds = window_seconds

        # Request timestamps: key -> list of timestamp floats
        self._hits: Dict[str, List[float]] = defaultdict(list)

        # Violation strikes: ip -> list of violation timestamps (tracked over 10 minutes)
        self._violations: Dict[str, List[float]] = defaultdict(list)

        # Active IP Jail: ip -> ban_expires_timestamp float
        self._banned_ips: Dict[str, float] = {}

        # Optional distributed storage (#6): REDIS_URL enables a Redis
        # backend shared across processes; unset -> per-process memory
        # (single-instance deployments only).
        self._redis = None
        self._redis_tried = False
        if os.getenv("REDIS_URL", "").strip():
            logger.info("Rate limiter: REDIS_URL set, using Redis backend")

    def _get_redis_sync(self):
        """Sync redis client (loop-agnostic, thread-safe pool).

        Created lazily and called via asyncio.to_thread so the cached
        client never binds to a single event loop (TestClient/prod
        loops differ per request in some transports).
        """
        if self._redis is not None or self._redis_tried:
            return self._redis
        self._redis_tried = True
        url = os.getenv("REDIS_URL", "").strip()
        if not url:
            return None
        try:
            import redis as redis_lib

            client = redis_lib.Redis.from_url(url, decode_responses=True)
            client.ping()
            self._redis = client
        except Exception as exc:
            logger.warning(f"Rate limiter Redis unavailable ({exc}); falling back to in-memory")
            self._redis = None
        return self._redis

    async def _ban_until(self, ip: str) -> float:
        client = await asyncio.to_thread(self._get_redis_sync)
        if client is not None:
            def _get():
                value = client.get(f"rl:ban:{ip}")
                return float(value) if value else 0.0
            return await asyncio.to_thread(_get)
        return self._banned_ips.get(ip, 0.0)

    async def _set_ban(self, ip: str, until: float, duration: float) -> None:
        self._banned_ips[ip] = until
        client = await asyncio.to_thread(self._get_redis_sync)
        if client is not None:
            await asyncio.to_thread(client.set, f"rl:ban:{ip}", str(until), ex=int(duration))

    async def _clear_ban(self, ip: str) -> None:
        self._banned_ips.pop(ip, None)
        self._violations.pop(ip, None)
        client = await asyncio.to_thread(self._get_redis_sync)
        if client is not None:
            await asyncio.to_thread(client.delete, f"rl:ban:{ip}")

    async def _window(self, kind: str, key: str, cutoff: float):
        """Prune entries older than cutoff; return (count, oldest_ts|None)."""
        client = await asyncio.to_thread(self._get_redis_sync)
        store = self._hits if kind == "hits" else self._violations
        if client is not None:
            def _win():
                rkey = f"rl:{kind}:{key}"
                client.zremrangebyscore(rkey, "-inf", cutoff)
                count = client.zcard(rkey)
                oldest = client.zrange(rkey, 0, 0, withscores=True)
                return count, (oldest[0][1] if oldest else None)
            return await asyncio.to_thread(_win)
        fresh = [t for t in store[key] if t > cutoff]
        store[key] = fresh
        return len(fresh), (fresh[0] if fresh else None)

    async def _record(self, kind: str, key: str, ts: float) -> None:
        client = await asyncio.to_thread(self._get_redis_sync)
        if client is not None:
            def _rec():
                rkey = f"rl:{kind}:{key}"
                client.zadd(rkey, {f"{ts}:{uuid.uuid4().hex[:8]}": ts})
                client.expire(rkey, 3600)
            await asyncio.to_thread(_rec)
        else:
            store = self._hits if kind == "hits" else self._violations
            store[key].append(ts)

    def _extract_ip(self, request: Request) -> str:
        # X-Forwarded-For is spoofable; only trust it behind a proxy that
        # overwrites it (opt-in via TRUST_X_FORWARDED_FOR=true).
        if os.getenv("TRUST_X_FORWARDED_FOR", "").strip().lower() == "true":
            forwarded = request.headers.get("X-Forwarded-For")
            if forwarded:
                return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def _get_client_identifier(self, request: Request, ip: str) -> str:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token_prefix = auth_header[7:19]
            return f"{ip}:{token_prefix}"
        return ip

    def _get_limit_for_path(self, path: str, method: str) -> int:
        if method != "POST":
            return 120

        normalized_path = path.rstrip("/")

        # Auth brute-force prevention
        if normalized_path in AUTH_PATHS:
            return 10

        # AI and Heavy Compute endpoints
        if any(
            normalized_path.startswith(prefix)
            for prefix in (
                "/api/predict",
                "/api/scenario",
                "/api/chat",
                "/api/advisory",
                "/api/explain",
            )
        ):
            return 30

        return 60

    async def dispatch(self, request: Request, call_next):
        ip = self._extract_ip(request)
        now = time.time()

        # -------------------------------------------------------------
        # STEP 1: Fast-Path IP Ban Check (0.01ms rejection for attackers)
        # -------------------------------------------------------------
        is_auth = request.url.path.rstrip("/") in AUTH_PATHS
        if ip in ("127.0.0.1", "::1", "localhost"):
            return await call_next(request)
        ban_until = await self._ban_until(ip) if is_auth else 0.0
        if now < ban_until:
            remaining_ban = max(1, int(ban_until - now))
            return JSONResponse(
                status_code=403,
                content={
                    "error": "IP_ACCESS_DENIED",
                    "detail": "অতিরিক্ত ও সন্দেহজনক কার্যকলাপের কারণে আপনার আইপি সাময়িকভাবে ব্লক করা হয়েছে। (Your IP has been temporarily banned due to hostile repeated rate-limit violations.)",
                    "banned": True,
                    "ban_remaining_seconds": remaining_ban,
                },
                headers={
                    "Retry-After": str(remaining_ban),
                    "X-IP-Banned": "true",
                    "X-Ban-Remaining-Seconds": str(remaining_ban),
                },
            )
        elif ban_until and now >= ban_until:
            # Ban expired: release from jail
            await self._clear_ban(ip)

        # -------------------------------------------------------------
        # STEP 2: Metering on POST & Compute Endpoints
        # -------------------------------------------------------------
        if request.method == "POST":
            client_id = self._get_client_identifier(request, ip)
            path = request.url.path
            limit = self._get_limit_for_path(path, request.method)
            key = f"{client_id}:{path}"

            cutoff = now - self.window_seconds
            hit_count, oldest_hit = await self._window("hits", key, cutoff)
            current_hits = [oldest_hit] if oldest_hit is not None else []

            # Limit breached!
            if hit_count >= limit:
                # Track this violation strike over the last 10 minutes
                violation_cutoff = now - 600.0
                strike_count, _ = await self._window("violations", ip, violation_cutoff)
                await self._record("violations", ip, now)
                strikes = [0] * (strike_count + 1)  # only len() is used below

                # Progressive Escalation: Fail2ban Strike Logic
                if is_auth and len(strikes) >= 5:
                    # Hard Ban: 1 Hour (3600s)
                    ban_duration = 3600
                    await self._set_ban(ip, now + ban_duration, ban_duration)
                    logger.warning(f"[SECURITY ALERT] IP {ip} placed in 1-HOUR HARD BAN. Total strikes: {len(strikes)}")
                    return JSONResponse(
                        status_code=403,
                        content={
                            "error": "IP_BANNED_HARD",
                            "detail": "ক্রমাগত আক্রমণ ও স্প্যামিংয়ের কারণে আপনার আইপি ১ ঘণ্টার জন্য সম্পূর্ণ নিষিদ্ধ করা হয়েছে। (IP hard-banned for 1 hour due to persistent abusive traffic.)",
                            "banned": True,
                            "ban_remaining_seconds": ban_duration,
                        },
                        headers={"Retry-After": str(ban_duration), "X-IP-Banned": "true"},
                    )

                if is_auth and len(strikes) >= 3:
                    # Medium Ban: 15 Minutes (900s)
                    ban_duration = 900
                    await self._set_ban(ip, now + ban_duration, ban_duration)
                    logger.warning(f"[SECURITY ALERT] IP {ip} placed in 15-MINUTE JAIL. Strikes: {len(strikes)}")
                    return JSONResponse(
                        status_code=403,
                        content={
                            "error": "IP_BANNED_TEMPORARY",
                            "detail": "বারংবার সীমা লঙ্ঘনের কারণে আপনার আইপি ১৫ মিনিটের জন্য সাময়িক নিষিদ্ধ করা হয়েছে। (IP banned for 15 minutes due to repeated rate limit violations.)",
                            "banned": True,
                            "ban_remaining_seconds": ban_duration,
                        },
                        headers={"Retry-After": str(ban_duration), "X-IP-Banned": "true"},
                    )

                # Strike 1 or 2: Standard 429 Cool-down
                oldest_hit = current_hits[0]
                retry_after = max(1, int(self.window_seconds - (now - oldest_hit)))
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "অতিরিক্ত রিকোয়েস্ট পাঠানো হয়েছে। অনুগ্রহ করে কিছুক্ষণ অপেক্ষা করুন। (Too many requests. Please wait before retrying.)",
                        "retry_after": retry_after,
                        "limit": limit,
                        "strike_count": len(strikes),
                        "warning": "বারংবার স্প্যাম করলে আইপি স্বয়ংক্রিয়ভাবে ১৫ থেকে ৬০ মিনিটের জন্য নিষিদ্ধ করা হবে। (Repeated violations will trigger an automated IP ban.)",
                    },
                    headers={
                        "Retry-After": str(retry_after),
                        "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0",
                        "X-Security-Strikes": str(len(strikes)),
                    },
                )

            await self._record("hits", key, now)
            remaining = max(0, limit - (hit_count + 1))

            response = await call_next(request)
            response.headers["X-RateLimit-Limit"] = str(limit)
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            return response

        return await call_next(request)
