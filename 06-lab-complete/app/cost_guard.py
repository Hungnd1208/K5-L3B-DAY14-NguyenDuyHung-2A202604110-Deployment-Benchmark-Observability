"""
Cost guard (tiêu chí 8) — theo dõi tổng chi phí LLM trong Redis.
"""
from datetime import datetime, timezone
import logging

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import get_redis

logger = logging.getLogger(__name__)

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006
BUDGET_KEY_TTL_SECONDS = 48 * 3600


def _budget_key() -> str:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"cost:daily:{day}"


def check_budget() -> None:
    """Check accumulated spend in Redis before calling LLM; raise HTTP 402 if exceeded."""
    client = get_redis()
    if client is None:
        logger.warning("cost_guard_skipped_no_redis")
        return

    try:
        raw = client.get(_budget_key())
        current_spend = float(raw) if raw is not None else 0.0
        if current_spend >= settings.daily_budget_usd:
            raise HTTPException(
                status_code=402,
                detail="Daily budget exceeded",
            )
    except HTTPException:
        raise
    except RedisError as exc:
        logger.warning("cost_guard_redis_error: %s", exc)


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Add request LLM cost into Redis and return the request cost in USD."""
    cost = (
        (input_tokens / 1000.0) * PRICE_INPUT_PER_1K
        + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    )
    client = get_redis()
    if client is None:
        return cost

    key = _budget_key()
    try:
        pipe = client.pipeline()
        pipe.incrbyfloat(key, cost)
        pipe.expire(key, BUDGET_KEY_TTL_SECONDS)
        pipe.execute()
    except RedisError as exc:
        logger.warning("cost_record_redis_error: %s", exc)
    return cost
