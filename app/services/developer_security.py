from __future__ import annotations

import hashlib
import hmac

import redis
from fastapi import HTTPException, status

from app.config import settings


def enforce_developer_auth_rate_limit(action: str, client_host: str | None) -> None:
    """Limit public auth endpoints without persisting raw client IP addresses."""
    host = client_host or "unknown"
    identity = hmac.new(
        settings.secret_key.encode("utf-8"),
        host.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if action == "register":
        limit, window, label = settings.developer_registration_limit_per_hour, 3600, "registration"
    elif action == "login":
        limit, window, label = settings.developer_login_attempts_per_15_minutes, 900, "login"
    elif action == "password_reset":
        limit, window, label = settings.developer_password_reset_attempts_per_15_minutes, 900, "password reset"
    elif action == "email_verification":
        limit, window, label = settings.developer_email_verification_attempts_per_15_minutes, 900, "email verification"
    else:
        raise ValueError("Unsupported developer auth action")

    try:
        client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
        key = f"medai:developer-auth:{action}:{identity}"
        count = client.incr(key)
        if count == 1:
            client.expire(key, window)
        if count > limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many developer {label} attempts. Please try again later.",
                headers={"Retry-After": str(window)},
            )
    except HTTPException:
        raise
    except Exception as exc:
        # In production, do not silently disable public authentication protections.
        if settings.environment.lower() == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Developer authentication is temporarily unavailable. Please try again.",
                headers={"Retry-After": "60"},
            ) from exc
        # Local development remains usable without a running Redis instance.
        return
