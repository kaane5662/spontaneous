from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
from typing import Any, Callable, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import get_app_settings
from app.core.constants import VIBE_ATTRIBUTES
from app.core.logging import get_logger
from app.db.models import GeolocationIndex, Place, utcnow
from app.providers.base import AIProvider, DiscoveredPlaceCandidate, PlacesProvider
from app.services.geo import (
    get_cell_children,
    get_cell_resolution,
    get_cell_search_circle,
    latlng_to_h3,
)
from app.services.rate_limit import DistributedConcurrencyLimiter, distributed_cell_lock

logger = get_logger(__name__)

JOB_TTL_SECONDS = 3600 * 6


class JobTracker:
    """Stores and updates multi-cell ingestion job progress in Redis."""

    def __init__(self, redis_client) -> None:
        self.redis = redis_client

    def _key(self, job_id: str) -> str:
        return f"ingestion:job:{job_id}"

    def create_job(
        self,
        center_h3_index: str,
        target_cells: list[str],
        queued_cells: list[str],
        cached_cells: list[str],
    ) -> str:
        job_id = f"job_{uuid.uuid4().hex[:16]}"
        status = "completed" if not queued_cells else "pending"
        payload = {
            "job_id": job_id,
            "status": status,
            "center_h3_index": center_h3_index,
            "target_cells": json.dumps(target_cells),
            "queued_cells": json.dumps(queued_cells),
            "completed_cells": json.dumps(cached_cells),
            "failed_cells": json.dumps([]),
            "discovered_place_ids": json.dumps([]),
            "error": "",
            "created_at": utcnow().isoformat(),
        }
        key = self._key(job_id)
        self.redis.hset(key, mapping=payload)
        self.redis.expire(key, JOB_TTL_SECONDS)
        return job_id

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        raw = self.redis.hgetall(self._key(job_id))
        if not raw:
            return None
        target_cells = json.loads(raw.get("target_cells", "[]"))
        completed_cells = json.loads(raw.get("completed_cells", "[]"))
        failed_cells = json.loads(raw.get("failed_cells", "[]"))
        discovered_ids = json.loads(raw.get("discovered_place_ids", "[]"))
        total = max(1, len(target_cells))
        done = len(set(completed_cells) | set(failed_cells))
        progress = round(min(100.0, (done / total) * 100.0), 1)
        return {
            "job_id": raw["job_id"],
            "status": raw["status"],
            "center_h3_index": raw.get("center_h3_index", ""),
            "target_cells": target_cells,
            "completed_cells": completed_cells,
            "failed_cells": failed_cells,
            "discovered_place_ids": discovered_ids,
            "progress": progress,
            "error": raw.get("error") or None,
        }

    def mark_processing(self, job_id: str) -> None:
        key = self._key(job_id)
        if self.redis.exists(key):
            current = self.redis.hget(key, "status")
            if current == "pending":
                self.redis.hset(key, "status", "processing")

    def record_cell_result(
        self,
        job_id: str,
        h3_index: str,
        succeeded: bool,
        place_ids: list[str],
        error: Optional[str] = None,
    ) -> None:
        key = self._key(job_id)
        if not self.redis.exists(key):
            return

        raw = self.redis.hgetall(key)
        target_cells = json.loads(raw.get("target_cells", "[]"))
        completed = set(json.loads(raw.get("completed_cells", "[]")))
        failed = set(json.loads(raw.get("failed_cells", "[]")))
        discovered = set(json.loads(raw.get("discovered_place_ids", "[]")))

        if succeeded:
            completed.add(h3_index)
            failed.discard(h3_index)
        else:
            failed.add(h3_index)

        discovered.update(place_ids)

        done_count = len(completed | failed)
        if done_count >= len(target_cells):
            if not failed:
                status = "completed"
            elif completed:
                status = "partial"
            else:
                status = "failed"
        else:
            status = "partial" if (completed and failed) else "processing"

        updates = {
            "status": status,
            "completed_cells": json.dumps(sorted(completed)),
            "failed_cells": json.dumps(sorted(failed)),
            "discovered_place_ids": json.dumps(sorted(discovered)),
        }
        if error:
            updates["error"] = error[:400]

        self.redis.hset(key, mapping=updates)


def is_cell_fresh(record: Optional[GeolocationIndex], expiration_hours: int) -> bool:
    if record is None or record.last_ingested_at is None:
        return False
    if record.status not in ("completed", "partial"):
        return False
    last_ts = record.last_ingested_at
    if last_ts.tzinfo is None:
        last_ts = last_ts.replace(tzinfo=timezone.utc)
    return (utcnow() - last_ts) < timedelta(hours=expiration_hours)


def upsert_geolocation_cell(
    session: Session,
    h3_index: str,
    status: str,
    last_ingested_at: Optional[datetime] = None,
) -> None:
    center_lat, center_lon, radius_meters = get_cell_search_circle(h3_index)
    resolution = get_cell_resolution(h3_index)
    now = utcnow()
    values: dict[str, Any] = {
        "h3_index": h3_index,
        "center_lat": center_lat,
        "center_lon": center_lon,
        "radius_meters": radius_meters,
        "resolution": resolution,
        "status": status,
        "created_at": now,
        "updated_at": now,
        "last_ingested_at": last_ingested_at,
    }

    dialect = session.bind.dialect.name if session.bind is not None else "postgresql"
    insert_fn = sqlite_insert if dialect == "sqlite" else pg_insert
    stmt = insert_fn(GeolocationIndex).values(**values)
    update_cols = {
        "center_lat": center_lat,
        "center_lon": center_lon,
        "radius_meters": radius_meters,
        "resolution": resolution,
        "status": status,
        "updated_at": now,
    }
    if last_ingested_at is not None:
        update_cols["last_ingested_at"] = last_ingested_at

    stmt = stmt.on_conflict_do_update(index_elements=["h3_index"], set_=update_cols)
    session.execute(stmt)
    cached_obj = session.get(GeolocationIndex, h3_index)
    if cached_obj is not None:
        session.expire(cached_obj)


def discover_cell_with_subdivision(
    provider: PlacesProvider,
    limiter: DistributedConcurrencyLimiter,
    h3_index: str,
    max_resolution: int,
    result_cap: int = 20,
) -> list[DiscoveredPlaceCandidate]:
    """Search an H3 cell and adaptively subdivide into finer H3 cells if result_cap is hit."""
    deduped: dict[str, DiscoveredPlaceCandidate] = {}

    def _search_recursive(cell: str) -> None:
        center_lat, center_lon, radius_meters = get_cell_search_circle(cell)
        with limiter.acquire():
            batch = provider.nearby_search(
                center_lat=center_lat,
                center_lon=center_lon,
                radius_meters=radius_meters,
                max_results=result_cap,
            )

        for item in batch:
            deduped[item.external_place_id] = item

        current_res = get_cell_resolution(cell)
        if len(batch) >= result_cap and current_res < max_resolution:
            logger.info(
                "h3_adaptive_subdivision",
                cell=cell,
                current_res=current_res,
                next_res=current_res + 1,
                batch_size=len(batch),
            )
            for child_cell in get_cell_children(cell, current_res + 1):
                _search_recursive(child_cell)

    _search_recursive(h3_index)
    return list(deduped.values())


def upsert_place_record(
    session: Session,
    candidate: DiscoveredPlaceCandidate,
    base_resolution: int,
    classification_data: Optional[dict[str, Any]] = None,
) -> tuple[bool, bool]:
    """Idempotently upsert a place when provider licensing permits persistence.

    Returns (persisted, needs_classification).
    """
    if not candidate.persistence_allowed:
        logger.warning(
            "provider_licensing_skip_persist",
            external_place_id=candidate.external_place_id,
        )
        return False, False

    place_h3 = latlng_to_h3(candidate.latitude, candidate.longitude, base_resolution)
    content_hash = candidate.compute_content_hash()
    now = utcnow()

    existing = session.execute(
        select(Place).where(Place.external_place_id == candidate.external_place_id)
    ).scalar_one_or_none()

    needs_classification = (
        existing is None
        or existing.content_hash != content_hash
        or existing.last_classified_at is None
    )

    values: dict[str, Any] = {
        "external_place_id": candidate.external_place_id,
        "name": candidate.name,
        "category": candidate.category,
        "description": (classification_data or {}).get("description")
        or (existing.description if existing else None)
        or candidate.editorial_summary,
        "maps_url": candidate.maps_url,
        "latitude": candidate.latitude,
        "longitude": candidate.longitude,
        "h3_index": place_h3,
        "rating": candidate.rating,
        "review_count": candidate.review_count,
        "price_level": candidate.price_level,
        "content_hash": content_hash,
        "created_at": existing.created_at if existing else now,
        "updated_at": now,
    }

    if classification_data:
        values["last_classified_at"] = now
        for attr in VIBE_ATTRIBUTES:
            values[attr] = classification_data.get(attr)
    elif existing is not None:
        values["last_classified_at"] = existing.last_classified_at
        for attr in VIBE_ATTRIBUTES:
            values[attr] = getattr(existing, attr)

    dialect = session.bind.dialect.name if session.bind is not None else "postgresql"
    insert_fn = sqlite_insert if dialect == "sqlite" else pg_insert
    stmt = insert_fn(Place).values(**values)
    update_cols = {k: v for k, v in values.items() if k not in ("external_place_id", "created_at")}
    stmt = stmt.on_conflict_do_update(index_elements=["external_place_id"], set_=update_cols)
    session.execute(stmt)

    return True, needs_classification


def ingest_h3_cell_sync(
    session: Session,
    redis_client: Any,
    places_provider: PlacesProvider,
    ai_provider: Optional[AIProvider],
    h3_index: str,
    job_id: Optional[str] = None,
    enqueue_classification_fn: Optional[Callable[[dict[str, Any]], None]] = None,
) -> dict[str, Any]:
    """Ingest a single H3 cell under a Redis distributed lock.

    When `enqueue_classification_fn` is provided, changed/new places are dispatched to the
    separate Celery classification queue. Otherwise, if `ai_provider` is provided, they are
    classified inline (useful for tests or eager execution).
    """
    settings = get_app_settings()
    tracker = JobTracker(redis_client)

    with distributed_cell_lock(redis_client, h3_index, ttl_seconds=180) as acquired:
        if not acquired:
            logger.info("ingest_cell_lock_busy_skipped", h3_index=h3_index, job_id=job_id)
            if job_id:
                existing_places = session.execute(
                    select(Place.external_place_id).where(Place.h3_index == h3_index)
                ).scalars().all()
                tracker.record_cell_result(job_id, h3_index, succeeded=True, place_ids=list(existing_places))
            return {"h3_index": h3_index, "skipped_locked": True, "discovered": 0}

        if job_id:
            tracker.mark_processing(job_id)

        upsert_geolocation_cell(session, h3_index, status="processing")
        session.commit()

        try:
            provider_limiter = DistributedConcurrencyLimiter(
                redis_client,
                provider_key=places_provider.provider_name,
                max_concurrent=settings.concurrent_provider_requests,
            )
            candidates = discover_cell_with_subdivision(
                provider=places_provider,
                limiter=provider_limiter,
                h3_index=h3_index,
                max_resolution=settings.max_discovery_resolution,
                result_cap=20,
            )

            persisted_ids: list[str] = []
            classified_count = 0

            for candidate in candidates:
                persisted, needs_classification = upsert_place_record(
                    session=session,
                    candidate=candidate,
                    base_resolution=settings.h3_resolution,
                )
                if not persisted:
                    continue
                persisted_ids.append(candidate.external_place_id)

                if needs_classification:
                    if enqueue_classification_fn is not None:
                        enqueue_classification_fn(asdict(candidate))
                    elif ai_provider is not None:
                        ai_limiter = DistributedConcurrencyLimiter(
                            redis_client,
                            provider_key="openai",
                            max_concurrent=settings.concurrent_ai_requests,
                        )
                        classify_candidate_sync(
                            session=session,
                            ai_provider=ai_provider,
                            limiter=ai_limiter,
                            candidate=candidate,
                            base_resolution=settings.h3_resolution,
                        )
                        classified_count += 1

            upsert_geolocation_cell(
                session,
                h3_index,
                status="completed",
                last_ingested_at=utcnow(),
            )
            session.commit()

            if job_id:
                tracker.record_cell_result(
                    job_id,
                    h3_index,
                    succeeded=True,
                    place_ids=persisted_ids,
                )

            logger.info(
                "ingest_cell_completed",
                h3_index=h3_index,
                discovered=len(persisted_ids),
                classified_inline=classified_count,
            )
            return {
                "h3_index": h3_index,
                "skipped_locked": False,
                "discovered": len(persisted_ids),
                "place_ids": persisted_ids,
            }
        except Exception as exc:
            session.rollback()
            upsert_geolocation_cell(session, h3_index, status="failed")
            session.commit()
            if job_id:
                tracker.record_cell_result(
                    job_id,
                    h3_index,
                    succeeded=False,
                    place_ids=[],
                    error=str(exc),
                )
            logger.error("ingest_cell_failed", h3_index=h3_index, error=str(exc))
            raise


def classify_candidate_sync(
    session: Session,
    ai_provider: AIProvider,
    limiter: DistributedConcurrencyLimiter,
    candidate: DiscoveredPlaceCandidate,
    base_resolution: int,
) -> bool:
    if not candidate.persistence_allowed:
        logger.warning(
            "provider_licensing_skip_classify",
            external_place_id=candidate.external_place_id,
        )
        return False

    with limiter.acquire():
        classification = ai_provider.classify_place(
            name=candidate.name,
            category=candidate.category,
            editorial_summary=candidate.editorial_summary,
            reviews=candidate.reviews,
            price_level=candidate.price_level,
            rating=candidate.rating,
        )

    upsert_place_record(
        session=session,
        candidate=candidate,
        base_resolution=base_resolution,
        classification_data=classification.model_dump(),
    )
    session.commit()
    return True
