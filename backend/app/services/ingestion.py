from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import get_app_settings
from app.core.constants import VIBE_ATTRIBUTES
from app.core.logging import get_logger
from app.db.models import GeolocationIndex, Place, utcnow
from app.providers.base import (
    ClassifyPlaceFn,
    DiscoveredPlaceCandidate,
    PlacesSearchFn,
    compute_candidate_hash,
)
from app.services.geo import get_cell_resolution, get_cell_search_circle, latlng_to_h3
from app.services.rate_limit import acquire_provider_slot, distributed_cell_lock

logger = get_logger(__name__)

JOB_TTL_SECONDS = 3600 * 6
INFLIGHT_STALE_MINUTES = 5


def _job_key(job_id: str) -> str:
    return f"ingestion:job:{job_id}"


def create_ingestion_job(
    redis_client: Any,
    center_h3_index: str,
    target_cells: list[str],
    queued_cells: list[str],
    cached_cells: list[str],
) -> str:
    """Create a multi-cell ingestion job record in Redis."""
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
    key = _job_key(job_id)
    redis_client.hset(key, mapping=payload)
    redis_client.expire(key, JOB_TTL_SECONDS)
    return job_id


def get_ingestion_job(redis_client: Any, job_id: str) -> Optional[dict[str, Any]]:
    """Fetch ingestion job status and progress percentage from Redis."""
    raw = redis_client.hgetall(_job_key(job_id))
    if not raw:
        return None
    target_cells = json.loads(raw.get("target_cells", "[]"))
    completed_cells = json.loads(raw.get("completed_cells", "[]"))
    failed_cells = json.loads(raw.get("failed_cells", "[]"))
    discovered_ids = json.loads(raw.get("discovered_place_ids", "[]"))
    total = max(1, len(target_cells))
    done = len(set(completed_cells) | set(failed_cells))
    return {
        "job_id": raw["job_id"],
        "status": raw["status"],
        "center_h3_index": raw.get("center_h3_index", ""),
        "target_cells": target_cells,
        "completed_cells": completed_cells,
        "failed_cells": failed_cells,
        "discovered_place_ids": discovered_ids,
        "progress": round(min(100.0, (done / total) * 100.0), 1),
        "error": raw.get("error") or None,
    }


def mark_job_processing(redis_client: Any, job_id: str) -> None:
    key = _job_key(job_id)
    if redis_client.exists(key) and redis_client.hget(key, "status") == "pending":
        redis_client.hset(key, "status", "processing")


def record_job_cell_result(
    redis_client: Any,
    job_id: str,
    h3_index: str,
    succeeded: bool,
    place_ids: list[str],
    error: Optional[str] = None,
) -> None:
    """Update Redis job progress after a single H3 cell completes or fails."""
    key = _job_key(job_id)
    if not redis_client.exists(key):
        return

    raw = redis_client.hgetall(key)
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
        status = "completed" if not failed else ("partial" if completed else "failed")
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

    redis_client.hset(key, mapping=updates)


def is_cell_fresh(record: Optional[GeolocationIndex], expiration_hours: int) -> bool:
    """Return True when a cell was successfully ingested within the configured TTL."""
    if record is None or record.last_ingested_at is None:
        return False
    if record.status not in ("completed", "partial"):
        return False
    last_ts = record.last_ingested_at
    if last_ts.tzinfo is None:
        last_ts = last_ts.replace(tzinfo=timezone.utc)
    return (utcnow() - last_ts) < timedelta(hours=expiration_hours)


def is_cell_inflight(record: Optional[GeolocationIndex]) -> bool:
    """Return True when a cell is already pending or processing recently."""
    if record is None or record.status not in ("pending", "processing"):
        return False
    updated_at = record.updated_at
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    return (utcnow() - updated_at) < timedelta(minutes=INFLIGHT_STALE_MINUTES)


def upsert_geolocation_cell(
    session: Session,
    h3_index: str,
    status: str,
    *,
    center_lat: Optional[float] = None,
    center_lon: Optional[float] = None,
    radius_meters: Optional[float] = None,
    last_ingested_at: Optional[datetime] = None,
) -> None:
    """Insert or update a GeolocationIndex row and expire any cached ORM object."""
    if center_lat is None or center_lon is None or radius_meters is None:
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

    dialect = session.get_bind().dialect.name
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

    session.execute(stmt.on_conflict_do_update(index_elements=["h3_index"], set_=update_cols))
    cached_obj = session.get(GeolocationIndex, h3_index)
    if cached_obj is not None:
        session.expire(cached_obj)


def upsert_place_record(
    session: Session,
    candidate: DiscoveredPlaceCandidate,
    base_resolution: int,
    classification_data: Optional[dict[str, Any]] = None,
) -> tuple[bool, bool]:
    """Idempotently save a Place row when provider licensing allows persistence."""
    if not candidate.persistence_allowed:
        logger.warning(
            "provider_licensing_skip_persist",
            external_place_id=candidate.external_place_id,
        )
        return False, False

    place_h3 = latlng_to_h3(candidate.latitude, candidate.longitude, base_resolution)
    content_hash = compute_candidate_hash(candidate)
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

    dialect = session.get_bind().dialect.name
    insert_fn = sqlite_insert if dialect == "sqlite" else pg_insert
    stmt = insert_fn(Place).values(**values)
    update_cols = {k: v for k, v in values.items() if k not in ("external_place_id", "created_at")}
    session.execute(stmt.on_conflict_do_update(index_elements=["external_place_id"], set_=update_cols))

    return True, needs_classification


def ingest_h3_cell_pipeline(
    session: Session,
    redis_client: Any,
    search_fn: PlacesSearchFn,
    classify_fn: ClassifyPlaceFn,
    provider_key: str,
    job_id: Optional[str],
    h3_index: str,
    h3_center_lon: float,
    h3_center_lat: float,
    h3_center_radius: float,
) -> dict[str, Any]:
    """Single-task H3 cell ingestion:
    1. Search nearby places using the cell center & radius
    2. Run OpenAI structured classification for new/changed places
    3. Save Place rows to PostgreSQL
    4. Update GeolocationIndex status and Redis job progress
    """
    settings = get_app_settings()

    with distributed_cell_lock(redis_client, f"worker:{h3_index}", ttl_seconds=180) as acquired:
        if not acquired:
            logger.info("ingest_cell_lock_busy_skipped", h3_index=h3_index, job_id=job_id)
            return {"h3_index": h3_index, "skipped_locked": True, "discovered": 0, "classified": 0}

        if job_id:
            mark_job_processing(redis_client, job_id)

        upsert_geolocation_cell(
            session,
            h3_index,
            status="processing",
            center_lat=h3_center_lat,
            center_lon=h3_center_lon,
            radius_meters=h3_center_radius,
        )
        session.commit()

        try:
            with acquire_provider_slot(
                redis_client,
                provider_key=provider_key,
                max_concurrent=settings.concurrent_provider_requests,
            ):
                candidates = search_fn(h3_center_lat, h3_center_lon, h3_center_radius, 20)

            persisted_ids: list[str] = []
            classified_count = 0

            for candidate in candidates:
                if not candidate.persistence_allowed:
                    continue

                content_hash = compute_candidate_hash(candidate)
                existing = session.execute(
                    select(Place).where(Place.external_place_id == candidate.external_place_id)
                ).scalar_one_or_none()

                needs_ai = (
                    existing is None
                    or existing.content_hash != content_hash
                    or existing.last_classified_at is None
                )

                classification_data: Optional[dict[str, Any]] = None
                if needs_ai:
                    with acquire_provider_slot(
                        redis_client,
                        provider_key="openai",
                        max_concurrent=settings.concurrent_ai_requests,
                    ):
                        classification = classify_fn(
                            candidate.name,
                            candidate.category,
                            candidate.editorial_summary,
                            candidate.reviews,
                            candidate.price_level,
                            candidate.rating,
                        )
                    classification_data = classification.model_dump()
                    classified_count += 1

                persisted, _ = upsert_place_record(
                    session=session,
                    candidate=candidate,
                    base_resolution=settings.h3_resolution,
                    classification_data=classification_data,
                )
                if persisted:
                    persisted_ids.append(candidate.external_place_id)

            upsert_geolocation_cell(
                session,
                h3_index,
                status="completed",
                center_lat=h3_center_lat,
                center_lon=h3_center_lon,
                radius_meters=h3_center_radius,
                last_ingested_at=utcnow(),
            )
            session.commit()

            if job_id:
                record_job_cell_result(
                    redis_client,
                    job_id,
                    h3_index,
                    succeeded=True,
                    place_ids=persisted_ids,
                )

            logger.info(
                "ingest_cell_completed",
                h3_index=h3_index,
                discovered=len(persisted_ids),
                classified=classified_count,
            )
            return {
                "h3_index": h3_index,
                "skipped_locked": False,
                "discovered": len(persisted_ids),
                "classified": classified_count,
                "place_ids": persisted_ids,
            }
        except Exception as exc:
            session.rollback()
            upsert_geolocation_cell(
                session,
                h3_index,
                status="failed",
                center_lat=h3_center_lat,
                center_lon=h3_center_lon,
                radius_meters=h3_center_radius,
            )
            session.commit()
            if job_id:
                record_job_cell_result(
                    redis_client,
                    job_id,
                    h3_index,
                    succeeded=False,
                    place_ids=[],
                    error=str(exc),
                )
            logger.error("ingest_cell_failed", h3_index=h3_index, error=str(exc))
            raise
