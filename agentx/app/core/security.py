"""Optional bearer-token / API-key auth and per-client rate limiting."""

from __future__ import annotations

import secrets

from fastapi import FastAPI, Header, HTTPException, Request, status
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings

_limiter: Limiter | None = None


def get_limiter() -> Limiter:
    global _limiter
    if _limiter is None:
        settings = get_settings()
        _limiter = Limiter(
            key_func=get_remote_address,
            enabled=settings.RATE_LIMIT_PER_MINUTE > 0,
        )
    return _limiter


def rate_limit() -> str:
    """Return the per-minute limit string used by route decorators."""

    return f"{get_settings().RATE_LIMIT_PER_MINUTE}/minute"


async def verify_auth(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Require a configured token; no configured token means dev/open mode."""

    expected = get_settings().API_AUTH_TOKEN
    if not expected:
        return

    supplied = x_api_key
    if not supplied and authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            supplied = token.strip()

    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def setup_security(app: FastAPI) -> None:
    """Attach rate limiting state and its 429 handler to the app."""

    limiter = get_limiter()
    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limited(request: Request, exc: RateLimitExceeded):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"error": "RateLimitExceeded", "detail": "Too many requests"},
        )
