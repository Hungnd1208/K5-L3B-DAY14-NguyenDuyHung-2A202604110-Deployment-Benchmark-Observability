"""
Kết nối Redis dùng chung cho rate limiter và cost guard.

Không ping Redis lúc import để app vẫn khởi động được khi Redis chưa sẵn sàng.
"""
from __future__ import annotations

import redis

from app.config import settings

r: redis.Redis | None = None


def get_redis() -> redis.Redis | None:
    """Return a shared Redis client configured from REDIS_URL, or None if unset."""
    global r
    if not settings.redis_url:
        return None
    if r is None:
        r = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return r


def redis_healthy() -> bool:
    """Check whether Redis responds to PING."""
    client = get_redis()
    if client is None:
        return False
    try:
        return bool(client.ping())
    except Exception:
        return False


def close_redis() -> None:
    """Close the shared Redis connection pool on shutdown."""
    global r
    if r is not None:
        try:
            r.close()
        except Exception:
            pass
        r = None
