import hashlib

import redis.asyncio
import structlog

from backend.config import settings

logger = structlog.get_logger()

redis_client: redis.asyncio.Redis | None = None


async def init_redis() -> None:
    """Connect to Redis and verify the connection with a PING."""
    global redis_client
    redis_client = redis.asyncio.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    await redis_client.ping()
    logger.info("redis_connected", url=settings.redis_url)


async def close_redis() -> None:
    """Close the Redis connection gracefully."""
    global redis_client
    if redis_client:
        await redis_client.aclose()
        redis_client = None
        logger.info("redis_disconnected")


async def cache_get(key: str) -> str | None:
    """Get a value from Redis by key. Returns None on miss or error."""
    if not redis_client:
        return None
    try:
        return await redis_client.get(key)
    except Exception as e:
        logger.warning("cache_get_failed", key=key, error=str(e))
        return None


async def cache_set(key: str, value: str, ttl: int | None = None) -> None:
    """Set a value in Redis with optional TTL (seconds). Fails silently."""
    if not redis_client:
        return
    try:
        effective_ttl = ttl if ttl is not None else settings.cache_ttl_seconds
        await redis_client.set(key, value, ex=effective_ttl)
    except Exception as e:
        logger.warning("cache_set_failed", key=key, error=str(e))


async def cache_delete(key: str) -> None:
    """Delete a key from Redis. Fails silently."""
    if not redis_client:
        return
    try:
        await redis_client.delete(key)
    except Exception as e:
        logger.warning("cache_delete_failed", key=key, error=str(e))


def query_cache_key(sql: str, params: list, db: str = "") -> str:
    """Generate a deterministic cache key for a SQL query + parameters + database."""
    raw = f"{db}\x00{sql}\x00{params}"
    hash_val = hashlib.md5(raw.encode()).hexdigest()
    return f"query_cache:{hash_val}"
