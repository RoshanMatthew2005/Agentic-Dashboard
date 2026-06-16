"""backend/api/middleware/rate_limit.py — Redis-backed per-user rate limiter."""

from __future__ import annotations

import jwt
import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import settings
from backend.services import cache as _cache

logger = structlog.get_logger()

_SKIP_PATHS = {"/api/health", "/api/auth/login"}


def _extract_user_id(request: Request) -> str | None:
    """Try to extract user_id from JWT without full validation.

    Returns the `sub` claim as a string, or None if the token is
    missing/invalid. This is intentionally lenient -- full auth
    validation happens in the `get_current_user` dependency.
    """
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header[7:]
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"verify_exp": False},
        )
        sub = payload.get("sub")
        return str(sub) if sub is not None else None
    except Exception:
        return None


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-user (Redis-backed) fixed-window rate limiter.

    Falls back to per-IP when no valid JWT is present.
    Falls through (allows request) when Redis is unavailable.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip health, login, and CORS preflight requests
        if request.url.path in _SKIP_PATHS or request.method == "OPTIONS":
            return await call_next(request)

        # Determine rate-limit key
        user_id = _extract_user_id(request)
        if user_id:
            key = f"rate_limit:user:{user_id}"
            key_type = "user"
            identifier = user_id
        else:
            client_ip = request.client.host if request.client else "unknown"
            key = f"rate_limit:ip:{client_ip}"
            key_type = "ip"
            identifier = client_ip

        # Atomic INCR-first pattern to avoid TOCTOU race conditions
        try:
            redis = _cache.redis_client
            if redis is None:
                return await call_next(request)

            new_count = await redis.incr(key)
            if new_count == 1:
                await redis.expire(key, 60)

            if new_count > settings.rate_limit_requests_per_minute:
                logger.warning(
                    "rate_limit_exceeded",
                    identifier=identifier,
                    key_type=key_type,
                    current=new_count,
                    limit=settings.rate_limit_requests_per_minute,
                )
                return Response(
                    content='{"detail": "Rate limit exceeded. Try again in a minute."}',
                    status_code=429,
                    media_type="application/json",
                )

        except Exception as exc:
            logger.warning("rate_limit_redis_error", error=str(exc))

        return await call_next(request)
