from __future__ import annotations

from contextlib import contextmanager
import time
from typing import Generator
import uuid

from redis import WatchError

from app.core.logging import get_logger

logger = get_logger(__name__)


class RedisDistributedLock:
    """Atomic Redis distributed lock using SET NX EX and WATCH/MULTI compare-and-delete."""

    def __init__(self, redis_client, key: str, ttl_seconds: int = 120) -> None:
        self.redis = redis_client
        self.key = key
        self.ttl_seconds = ttl_seconds
        self.token = uuid.uuid4().hex

    def acquire(self) -> bool:
        return bool(self.redis.set(self.key, self.token, nx=True, ex=self.ttl_seconds))

    def release(self) -> None:
        try:
            with self.redis.pipeline() as pipe:
                while True:
                    try:
                        pipe.watch(self.key)
                        current = pipe.get(self.key)
                        if current != self.token:
                            pipe.unwatch()
                            break
                        pipe.multi()
                        pipe.delete(self.key)
                        pipe.execute()
                        break
                    except WatchError:
                        continue
        except Exception as exc:
            logger.warning("redis_lock_release_failed", key=self.key, error=str(exc))


@contextmanager
def distributed_cell_lock(redis_client, h3_index: str, ttl_seconds: int = 180) -> Generator[bool, None, None]:
    lock = RedisDistributedLock(redis_client, f"lock:ingest:h3:{h3_index}", ttl_seconds=ttl_seconds)
    acquired = lock.acquire()
    try:
        yield acquired
    finally:
        if acquired:
            lock.release()


class DistributedConcurrencyLimiter:
    """Redis-backed distributed concurrency semaphore enforcing max concurrent requests per provider."""

    def __init__(
        self,
        redis_client,
        provider_key: str,
        max_concurrent: int = 5,
        slot_ttl_seconds: int = 30,
        wait_timeout_seconds: float = 15.0,
    ) -> None:
        self.redis = redis_client
        self.set_key = f"ratelimit:inflight:{provider_key}"
        self.max_concurrent = max(1, max_concurrent)
        self.slot_ttl_seconds = slot_ttl_seconds
        self.wait_timeout_seconds = wait_timeout_seconds

    @contextmanager
    def acquire(self) -> Generator[None, None, None]:
        slot_id = f"{uuid.uuid4().hex}:{time.time():.3f}"
        deadline = time.monotonic() + self.wait_timeout_seconds
        acquired = False

        while time.monotonic() < deadline:
            now = time.time()
            # Prune expired slots using sorted set score = expiration timestamp
            self.redis.zremrangebyscore(self.set_key, "-inf", now)
            current_count = self.redis.zcard(self.set_key)
            if current_count < self.max_concurrent:
                self.redis.zadd(self.set_key, {slot_id: now + self.slot_ttl_seconds})
                self.redis.expire(self.set_key, self.slot_ttl_seconds * 2)
                acquired = True
                break
            time.sleep(0.1)

        if not acquired:
            raise TimeoutError(f"Timed out waiting for concurrency slot on {self.set_key}")

        try:
            yield
        finally:
            try:
                self.redis.zrem(self.set_key, slot_id)
            except Exception as exc:
                logger.warning("rate_limit_release_failed", key=self.set_key, error=str(exc))
