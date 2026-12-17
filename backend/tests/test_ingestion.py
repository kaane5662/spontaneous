from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.db.models import GeolocationIndex, Place, utcnow
from app.providers.base import DiscoveredPlaceCandidate, is_excluded_place
from app.providers.mock_data import mock_classify_place, mock_nearby_search
from app.services.geo import get_cell_search_circle, get_disk_cells, latlng_to_h3
from app.services.ingestion import (
    create_ingestion_job,
    get_ingestion_job,
    ingest_h3_cell_pipeline,
    is_cell_fresh,
    is_cell_inflight,
    upsert_geolocation_cell,
    upsert_place_record,
)
from app.services.rate_limit import distributed_cell_lock
from app.workers.celery_app import celery_app


def test_only_one_celery_task_registered():
    app_tasks = [name for name in celery_app.tasks if name.startswith("app.workers.tasks.")]
    assert app_tasks == ["app.workers.tasks.ingest_h3_cell_task"]


def test_h3_disk_and_freshness_window(sync_db_session):
    cells = get_disk_cells(37.7749, -122.4194, resolution=8, depth=1)
    assert len(cells) == 7

    center = latlng_to_h3(37.7749, -122.4194, 8)
    assert center in cells

    upsert_geolocation_cell(sync_db_session, center, status="pending")
    sync_db_session.commit()
    pending_rec = sync_db_session.get(GeolocationIndex, center)
    assert is_cell_inflight(pending_rec) is True
    assert is_cell_fresh(pending_rec, expiration_hours=8) is False

    upsert_geolocation_cell(sync_db_session, center, status="completed", last_ingested_at=utcnow())
    sync_db_session.commit()
    fresh_rec = sync_db_session.get(GeolocationIndex, center)
    assert is_cell_fresh(fresh_rec, expiration_hours=8) is True

    stale_time = utcnow() - timedelta(hours=9)
    upsert_geolocation_cell(sync_db_session, center, status="completed", last_ingested_at=stale_time)
    sync_db_session.commit()
    stale_rec = sync_db_session.get(GeolocationIndex, center)
    assert is_cell_fresh(stale_rec, expiration_hours=8) is False


def test_distributed_lock_and_single_pipeline_ingestion(sync_db_session, fake_sync_redis):
    cell = latlng_to_h3(37.7749, -122.4194, 8)
    center_lat, center_lon, radius_meters = get_cell_search_circle(cell)

    with distributed_cell_lock(fake_sync_redis, f"worker:{cell}", ttl_seconds=60) as acquired:
        assert acquired is True
        res = ingest_h3_cell_pipeline(
            session=sync_db_session,
            redis_client=fake_sync_redis,
            search_fn=mock_nearby_search,
            classify_fn=mock_classify_place,
            provider_key="mock_google_places",
            job_id=None,
            h3_index=cell,
            h3_center_lon=center_lon,
            h3_center_lat=center_lat,
            h3_center_radius=radius_meters,
        )
        assert res["skipped_locked"] is True

    job_id = create_ingestion_job(fake_sync_redis, cell, [cell], [cell], [])
    res2 = ingest_h3_cell_pipeline(
        session=sync_db_session,
        redis_client=fake_sync_redis,
        search_fn=mock_nearby_search,
        classify_fn=mock_classify_place,
        provider_key="mock_google_places",
        job_id=job_id,
        h3_index=cell,
        h3_center_lon=center_lon,
        h3_center_lat=center_lat,
        h3_center_radius=radius_meters,
    )
    assert res2["skipped_locked"] is False
    assert res2["discovered"] > 0
    assert res2["classified"] == res2["discovered"]

    geo = sync_db_session.get(GeolocationIndex, cell)
    assert geo is not None
    assert geo.status == "completed"
    assert geo.last_ingested_at is not None

    job = get_ingestion_job(fake_sync_redis, job_id)
    assert job is not None
    assert job["status"] == "completed"
    assert job["progress"] == 100.0


def test_exclusions_content_hashing_and_licensing_guard(sync_db_session):
    assert is_excluded_place("Joe's Barber Shop", ["barber_shop"]) is True
    assert is_excluded_place("Sunset Apartments", ["premise"]) is True
    assert is_excluded_place("Velvet Roast Cafe", ["cafe"]) is False

    unlicensed = DiscoveredPlaceCandidate(
        external_place_id="ext_blocked",
        name="Blocked Cafe",
        category="cafes",
        maps_url=None,
        latitude=37.7749,
        longitude=-122.4194,
        rating=4.5,
        review_count=10,
        price_level=1,
        persistence_allowed=False,
    )
    persisted, needs_cls = upsert_place_record(sync_db_session, unlicensed, base_resolution=8)
    assert persisted is False
    assert needs_cls is False

    licensed = DiscoveredPlaceCandidate(
        external_place_id="ext_ok_1",
        name="Quiet Corner Books",
        category="bookstores",
        maps_url=None,
        latitude=37.7749,
        longitude=-122.4194,
        rating=4.8,
        review_count=90,
        price_level=2,
        editorial_summary="Cozy reading nooks",
        reviews=["Great quiet place"],
        persistence_allowed=True,
    )
    persisted1, needs1 = upsert_place_record(
        sync_db_session,
        licensed,
        base_resolution=8,
        classification_data={"description": "Cozy bookshop", "cozy": 0.9},
    )
    sync_db_session.commit()
    assert persisted1 is True
    assert needs1 is True

    persisted2, needs2 = upsert_place_record(sync_db_session, licensed, base_resolution=8)
    sync_db_session.commit()
    assert persisted2 is True
    assert needs2 is False

    rows = sync_db_session.execute(select(Place)).scalars().all()
    assert len(rows) == 1
