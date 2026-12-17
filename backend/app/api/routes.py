from __future__ import annotations

import json
import math
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_app_settings
from app.core.constants import STANDARD_CATEGORIES, VIBE_ATTRIBUTES
from app.core.logging import get_logger
from app.db.models import GeolocationIndex, Place, UserBlock, UserReport
from app.db.session import get_async_db
from app.providers.factory import get_ai_provider
from app.schemas.place import (
    AIQueryRequest,
    CreateIngestionRequest,
    CreateIngestionResponse,
    PlaceSummary,
    PollJobResponse,
    SearchResponse,
)
from app.schemas.presence import (
    BlockUserRequest,
    PresenceActionResponse,
    PresenceUser,
    ReportUserRequest,
    SessionAuthRequest,
    SessionAuthResponse,
)
from app.services.geo import get_cells_for_radius, get_disk_cells, latlng_to_h3
from app.services.ingestion import JobTracker, is_cell_fresh
from app.services.presence import PresenceService
from app.services.ranking import extract_vibe_dict, rank_places
from app.services.redis_client import get_async_redis, get_sync_redis
from app.services.security import create_user_token, decode_user_token
from app.workers.tasks import discover_h3_cell_task

logger = get_logger(__name__)

router = APIRouter()


def _place_to_summary(
    place: Place,
    distance_meters: Optional[float] = None,
    match_score: Optional[float] = None,
    compatibility_percent: Optional[int] = None,
    match_labels: Optional[list[str]] = None,
) -> PlaceSummary:
    return PlaceSummary(
        id=place.id,
        external_place_id=place.external_place_id,
        name=place.name,
        category=place.category,
        description=place.description,
        maps_url=place.maps_url,
        latitude=place.latitude,
        longitude=place.longitude,
        h3_index=place.h3_index,
        rating=place.rating,
        review_count=place.review_count,
        price_level=place.price_level,
        vibes=extract_vibe_dict(place),
        distance_meters=distance_meters,
        match_score=match_score,
        compatibility_percent=compatibility_percent,
        match_labels=match_labels or [],
        last_classified_at=place.last_classified_at,
    )


def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict[str, str]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    user = decode_user_token(token)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    return user


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[dict[str, str]]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    return decode_user_token(token)


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "spontaneous-api"}


@router.get("/config")
async def public_config() -> dict[str, Any]:
    settings = get_app_settings()
    return {
        "h3_resolution": settings.h3_resolution,
        "max_discovery_resolution": settings.max_discovery_resolution,
        "neighboring_cell_depth": settings.neighboring_cell_depth,
        "geographic_cache_expiration_hours": settings.geographic_cache_expiration_hours,
        "pagination": settings.pagination,
        "polling_interval_seconds": settings.polling_interval_seconds,
        "presence_expiration_seconds": settings.presence_expiration_seconds,
        "design_tokens": settings.design_tokens.model_dump(),
        "categories": list(STANDARD_CATEGORIES),
        "vibes": list(VIBE_ATTRIBUTES),
    }


@router.post("/auth/session", response_model=SessionAuthResponse)
async def create_session(payload: SessionAuthRequest) -> SessionAuthResponse:
    user_id, token = create_user_token(payload.display_name)
    return SessionAuthResponse(
        user_id=user_id,
        display_name=payload.display_name.strip(),
        access_token=token,
    )


@router.post("/create", response_model=CreateIngestionResponse)
async def create_ingestion(
    payload: CreateIngestionRequest,
    db: AsyncSession = Depends(get_async_db),
) -> CreateIngestionResponse:
    """Check H3 geographic coverage and queue Celery discovery tasks for missing/stale cells."""
    settings = get_app_settings()
    depth = (
        payload.neighbor_depth
        if payload.neighbor_depth is not None
        else settings.neighboring_cell_depth
    )
    center_h3 = latlng_to_h3(payload.latitude, payload.longitude, settings.h3_resolution)
    target_cells = get_disk_cells(payload.latitude, payload.longitude, settings.h3_resolution, depth)

    stmt = select(GeolocationIndex).where(GeolocationIndex.h3_index.in_(target_cells))
    existing_rows = (await db.execute(stmt)).scalars().all()
    by_cell = {row.h3_index: row for row in existing_rows}

    cached_cells: list[str] = []
    cells_to_ingest: list[str] = []

    for cell in target_cells:
        record = by_cell.get(cell)
        if is_cell_fresh(record, settings.geographic_cache_expiration_hours):
            cached_cells.append(cell)
        else:
            cells_to_ingest.append(cell)

    sync_redis = get_sync_redis()
    tracker = JobTracker(sync_redis)
    job_id = tracker.create_job(
        center_h3_index=center_h3,
        target_cells=target_cells,
        queued_cells=cells_to_ingest,
        cached_cells=cached_cells,
    )

    # Queue Celery ingestion tasks; distributed locks inside workers prevent duplicate cell ingestion.
    queued_cells: list[str] = []
    for cell in cells_to_ingest:
        lock_exists = sync_redis.exists(f"lock:ingest:h3:{cell}")
        if lock_exists:
            logger.info("cell_ingestion_already_locked", h3_index=cell, job_id=job_id)
        discover_h3_cell_task.apply_async(args=[cell, job_id], queue="discovery")
        queued_cells.append(cell)

    status_value = "completed" if not queued_cells else "pending"
    logger.info(
        "create_ingestion_dispatched",
        job_id=job_id,
        center_h3=center_h3,
        queued=len(queued_cells),
        cached=len(cached_cells),
    )
    return CreateIngestionResponse(
        job_id=job_id,
        status=status_value,
        center_h3_index=center_h3,
        target_cells=target_cells,
        queued_cells=queued_cells,
        cached_cells=cached_cells,
    )


@router.get("/poll/{job_id}", response_model=PollJobResponse)
async def poll_ingestion(
    job_id: str,
    db: AsyncSession = Depends(get_async_db),
) -> PollJobResponse:
    """Return ingestion status, progress, completed cells, and discovered places (including partial results)."""
    sync_redis = get_sync_redis()
    tracker = JobTracker(sync_redis)
    job = tracker.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found")

    target_cells: list[str] = job["target_cells"]
    places: list[Place] = []
    if target_cells:
        stmt = (
            select(Place)
            .where(Place.h3_index.in_(target_cells))
            .order_by(Place.rating.desc().nullslast())
            .limit(40)
        )
        places = list((await db.execute(stmt)).scalars().all())

    summaries = [_place_to_summary(p) for p in places]
    return PollJobResponse(
        job_id=job["job_id"],
        status=job["status"],
        progress=job["progress"],
        total_cells=len(target_cells),
        completed_cells=job["completed_cells"],
        failed_cells=job["failed_cells"],
        discovered_count=len(summaries),
        discovered_places=summaries,
        error=job["error"],
    )


@router.post("/ai")
async def parse_ai_query(payload: AIQueryRequest) -> JSONResponse:
    """Transform a natural-language query into validated JSON filters, omitting unspecified preferences."""
    provider = get_ai_provider()
    structured = provider.parse_natural_query(payload.query)
    # Omit unspecified preferences cleanly
    return JSONResponse(content=structured.model_dump(exclude_none=True))


@router.get("/search", response_model=SearchResponse)
async def search_places(
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lon: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    h3_index: Optional[str] = Query(default=None),
    radius_meters: Optional[float] = Query(default=None, gt=0.0, le=50000.0),
    neighbor_depth: Optional[int] = Query(default=None, ge=0, le=5),
    categories: Optional[str] = Query(default=None, description="Comma-separated standardized categories"),
    price_level: Optional[int] = Query(default=None, ge=0, le=4),
    min_price: Optional[int] = Query(default=None, ge=0, le=4),
    max_price: Optional[int] = Query(default=None, ge=0, le=4),
    min_rating: Optional[float] = Query(default=None, ge=0.0, le=5.0),
    vibe_targets: Optional[str] = Query(default=None, description="JSON object of vibe->target(0..1)"),
    vibe_weights: Optional[str] = Query(default=None, description="JSON object of vibe->weight"),
    page: int = Query(default=1, ge=1),
    page_size: Optional[int] = Query(default=None, ge=1, le=50),
    db: AsyncSession = Depends(get_async_db),
) -> SearchResponse:
    """Retrieve candidate places via PostgreSQL B-tree H3 index, filter by Haversine, and rank."""
    settings = get_app_settings()
    effective_page_size = page_size or settings.pagination
    depth = neighbor_depth if neighbor_depth is not None else settings.neighboring_cell_depth

    center_h3: Optional[str] = h3_index
    searched_cells: list[str] = []

    if lat is not None and lon is not None:
        center_h3 = latlng_to_h3(lat, lon, settings.h3_resolution)
        if radius_meters is not None:
            searched_cells = get_cells_for_radius(lat, lon, settings.h3_resolution, radius_meters, depth)
        else:
            searched_cells = get_disk_cells(lat, lon, settings.h3_resolution, depth)
    elif h3_index:
        searched_cells = [h3_index]

    stmt = select(Place)
    if searched_cells:
        stmt = stmt.where(Place.h3_index.in_(searched_cells))

    if categories:
        cat_list = [c.strip().lower() for c in categories.split(",") if c.strip() in STANDARD_CATEGORIES]
        if cat_list:
            stmt = stmt.where(Place.category.in_(cat_list))

    if price_level is not None:
        stmt = stmt.where(Place.price_level == price_level)
    else:
        if min_price is not None:
            stmt = stmt.where(Place.price_level >= min_price)
        if max_price is not None:
            stmt = stmt.where(Place.price_level <= max_price)

    if min_rating is not None:
        stmt = stmt.where(Place.rating >= min_rating)

    candidates = list((await db.execute(stmt)).scalars().all())

    parsed_targets: dict[str, float] = {}
    if vibe_targets:
        try:
            raw_t = json.loads(vibe_targets)
            if isinstance(raw_t, dict):
                parsed_targets = {
                    k: float(v)
                    for k, v in raw_t.items()
                    if k in VIBE_ATTRIBUTES and v is not None
                }
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid vibe_targets JSON: {exc}") from exc

    parsed_weights: dict[str, float] = {}
    if vibe_weights:
        try:
            raw_w = json.loads(vibe_weights)
            if isinstance(raw_w, dict):
                parsed_weights = {
                    k: float(v)
                    for k, v in raw_w.items()
                    if k in VIBE_ATTRIBUTES and v is not None
                }
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid vibe_weights JSON: {exc}") from exc

    ranked = rank_places(
        places=candidates,
        user_lat=lat,
        user_lon=lon,
        vibe_targets=parsed_targets or None,
        vibe_weights=parsed_weights or None,
    )

    # Apply exact Haversine radius filter when requested
    if radius_meters is not None and lat is not None and lon is not None:
        ranked = [
            item
            for item in ranked
            if item.distance_meters is not None and item.distance_meters <= radius_meters
        ]

    total = len(ranked)
    total_pages = max(1, math.ceil(total / effective_page_size)) if total > 0 else 0
    start = (page - 1) * effective_page_size
    end = start + effective_page_size
    page_items = ranked[start:end]

    summaries = [
        _place_to_summary(
            place=item.place,
            distance_meters=item.distance_meters,
            match_score=item.match_score,
            compatibility_percent=item.compatibility_percent,
            match_labels=item.match_labels,
        )
        for item in page_items
    ]

    return SearchResponse(
        items=summaries,
        page=page,
        page_size=effective_page_size,
        total=total,
        total_pages=total_pages,
        center_h3_index=center_h3,
        searched_cells=searched_cells,
    )


@router.get("/presence/nearby", response_model=list[PresenceUser])
async def get_nearby_presence(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    user: dict[str, str] = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> list[PresenceUser]:
    service = PresenceService(get_async_redis())
    return await service.list_nearby_users(lat, lon, viewer_id=user["user_id"], db=db)


@router.post("/presence/block", response_model=PresenceActionResponse)
async def block_user(
    payload: BlockUserRequest,
    user: dict[str, str] = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> PresenceActionResponse:
    if payload.blocked_user_id == user["user_id"]:
        raise HTTPException(status_code=400, detail="Cannot block yourself")

    existing = await db.execute(
        select(UserBlock).where(
            UserBlock.blocker_id == user["user_id"],
            UserBlock.blocked_id == payload.blocked_user_id,
        )
    )
    if existing.scalar_one_or_none() is None:
        db.add(UserBlock(blocker_id=user["user_id"], blocked_id=payload.blocked_user_id))
        await db.commit()

    service = PresenceService(get_async_redis())
    await service.add_block_cache(user["user_id"], payload.blocked_user_id)
    return PresenceActionResponse(ok=True, message="User blocked")


@router.delete("/presence/block/{blocked_user_id}", response_model=PresenceActionResponse)
async def unblock_user(
    blocked_user_id: str,
    user: dict[str, str] = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> PresenceActionResponse:
    await db.execute(
        delete(UserBlock).where(
            UserBlock.blocker_id == user["user_id"],
            UserBlock.blocked_id == blocked_user_id,
        )
    )
    await db.commit()
    service = PresenceService(get_async_redis())
    await service.remove_block_cache(user["user_id"], blocked_user_id)
    return PresenceActionResponse(ok=True, message="User unblocked")


@router.post("/presence/report", response_model=PresenceActionResponse)
async def report_user(
    payload: ReportUserRequest,
    user: dict[str, str] = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> PresenceActionResponse:
    if payload.reported_user_id == user["user_id"]:
        raise HTTPException(status_code=400, detail="Cannot report yourself")

    db.add(
        UserReport(
            reporter_id=user["user_id"],
            reported_id=payload.reported_user_id,
            reason=payload.reason.strip(),
        )
    )
    await db.commit()
    logger.warning(
        "presence_user_reported",
        reporter_id=user["user_id"],
        reported_id=payload.reported_user_id,
    )
    return PresenceActionResponse(ok=True, message="Report submitted")
