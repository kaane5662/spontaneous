from __future__ import annotations

from functools import lru_cache
import redis
import redis.asyncio as aioredis

from app.core.config import get_env_settings


@lru_cache(maxsize=1)
def get_sync_redis() -> redis.Redis:
    env = get_env_settings()
    return redis.Redis.from_url(env.redis_url, decode_responses=True)


@lru_cache(maxsize=1)
def get_async_redis() -> aioredis.Redis:
    env = get_env_settings()
    return aioredis.from_url(env.redis_url, decode_responses=True)
