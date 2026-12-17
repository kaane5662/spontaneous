from __future__ import annotations

from typing import Any, Optional

from app.core.config import get_app_settings
from app.core.logging import get_logger
from app.db.session import get_sync_db
from app.providers.base import DiscoveredPlaceCandidate
from app.providers.factory import get_ai_provider, get_places_provider
from app.services.ingestion import classify_candidate_sync, ingest_h3_cell_sync
from app.services.rate_limit import DistributedConcurrencyLimiter
from app.services.redis_client import get_sync_redis
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(
    name="app.workers.tasks.discover_h3_cell_task",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    max_retries=3,
)
def discover_h3_cell_task(self, h3_index: str, job_id: Optional[str] = None) -> dict[str, Any]:
    """Celery task on `discovery` queue: discovers places in an H3 cell and queues classification."""
    redis_client = get_sync_redis()
    places_provider = get_places_provider()

    def _enqueue_classification(candidate_dict: dict[str, Any]) -> None:
        classify_place_task.apply_async(args=[candidate_dict], queue="classification")

    with get_sync_db() as session:
        return ingest_h3_cell_sync(
            session=session,
            redis_client=redis_client,
            places_provider=places_provider,
            ai_provider=None,
            h3_index=h3_index,
            job_id=job_id,
            enqueue_classification_fn=_enqueue_classification,
        )


@celery_app.task(
    name="app.workers.tasks.classify_place_task",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    max_retries=3,
)
def classify_place_task(self, candidate_dict: dict[str, Any]) -> bool:
    """Celery task on `classification` queue: generates description & 12 vibe scores via OpenAI."""
    settings = get_app_settings()
    redis_client = get_sync_redis()
    ai_provider = get_ai_provider()
    candidate = DiscoveredPlaceCandidate(**candidate_dict)

    ai_limiter = DistributedConcurrencyLimiter(
        redis_client,
        provider_key="openai",
        max_concurrent=settings.concurrent_ai_requests,
    )

    with get_sync_db() as session:
        ok = classify_candidate_sync(
            session=session,
            ai_provider=ai_provider,
            limiter=ai_limiter,
            candidate=candidate,
            base_resolution=settings.h3_resolution,
        )
    logger.info("celery_place_classified", external_place_id=candidate.external_place_id, ok=ok)
    return ok
