from __future__ import annotations

from typing import Any, Optional

from app.db.session import get_sync_db
from app.providers.factory import (
    get_classify_place_fn,
    get_places_provider_key,
    get_places_search_fn,
)
from app.services.ingestion import ingest_h3_cell_pipeline
from app.services.redis_client import get_sync_redis
from app.workers.celery_app import celery_app


@celery_app.task(
    name="app.workers.tasks.ingest_h3_cell_task",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=30,
    max_retries=3,
)
def ingest_h3_cell_task(
    self,
    job_id: Optional[str],
    h3_index: str,
    h3_center_lon: float,
    h3_center_lat: float,
    h3_center_radius: float,
) -> dict[str, Any]:
    """Single Celery task: nearby search -> OpenAI classification -> DB upsert -> GeolocationIndex status."""
    redis_client = get_sync_redis()
    search_fn = get_places_search_fn()
    classify_fn = get_classify_place_fn()
    provider_key = get_places_provider_key()

    with get_sync_db() as session:
        return ingest_h3_cell_pipeline(
            session=session,
            redis_client=redis_client,
            search_fn=search_fn,
            classify_fn=classify_fn,
            provider_key=provider_key,
            job_id=job_id,
            h3_index=h3_index,
            h3_center_lon=h3_center_lon,
            h3_center_lat=h3_center_lat,
            h3_center_radius=h3_center_radius,
        )
