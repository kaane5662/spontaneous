from __future__ import annotations

from contextlib import contextmanager
import time
from typing import Any, Generator
import uuid

from redis import WatchError

from app.core.logging import get_logger

logger = get_logger(__name__)


def _release_lock_atomically(redis_client: Any, key: str, token: str) -> None:
    """Release a Redis lock only if the stored value still matches our token."""
    try:
        with redis_client.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(key)
                    if pipe.get(key) != token:
                        pipe.unwatch()
                        break
                    pipe.multi()
                    pipe.delete(key)
                    pipe.execute()
                    break
                except WatchError:
                    continue
    except Exception as exc:
        logger.warning("redis_lock_release_failed", key=key, error=str(exc))


@contextmanager
def distributed_cell_lock(
    redis_client: Any,
    h3_index: str,
    ttl_seconds: int = 180,
) -> Generator[bool, None, None]:
    """Acquire an exclusive Redis lock for an H3 cell and release it on exit."""
    key = f"lock:ingest:h3:{h3_index}"
    token = uuid.uuid4().hex
    acquired = bool(redis_client.set(key, token, nx=True, ex=ttl_seconds))
    try:
        yield acquired
    finally:
        if acquired:
            _release_lock_atomically(redis_client, key, token)


@contextmanager
def acquire_provider_slot(
    redis_client: Any,
    provider_key: str,
    max_concurrent: int = 5,
    slot_ttl_seconds: int = 30,
    wait_timeout_seconds: float = 15.0,
) -> Generator[None, None, None]:
    """Enforce a Redis-backed concurrency limit across distributed workers."""
    set_key = f"ratelimit:inflight:{provider_key}"
    limit = max(1, max_concurrent)
    slot_id = f"{uuid.uuid4().hex}:{time.time():.3f}"
    deadline = time.monotonic() + wait_timeout_seconds
    acquired = False

    while time.monotonic() < deadline:
        now = time.time()
        redis_client.zremrangebyscore(set_key, "-inf", now)
        if redis_client.zcard(set_key) < limit:
            redis_client.zadd(set_key, {slot_id: now + slot_ttl_seconds})
            redis_client.expire(set_key, slot_ttl_seconds * 2)
            acquired = True
            break
        time.sleep(0.1)

    if not acquired:
        raise TimeoutError(f"Timed out waiting for concurrency slot on {set_key}")

    try:
        yield
    finally:
        try:
            redis_client.zrem(set_key, slot_id)
        except Exception as exc:
            logger.warning("rate_limit_release_failed", key=set_key, error=str(exc))
