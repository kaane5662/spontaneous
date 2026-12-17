from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.db.models import GeolocationIndex, Place, utcnow
from app.providers.base import DiscoveredPlaceCandidate, PlacesProvider, is_excluded_place
from app.providers.mock_data import MockAIProvider, MockPlacesProvider
from app.services.geo import get_cell_children, get_disk_cells, latlng_to_h3
from app.services.ingestion import (
    JobTracker,
    discover_cell_with_subdivision,
    ingest_h3_cell_sync,
    is_cell_fresh,
    upsert_geolocation_cell,
    upsert_place_record,
)
from app.services.rate_limit import DistributedConcurrencyLimiter, distributed_cell_lock


class DenseProvider(PlacesProvider):
    """Test provider that returns 20 results at res 8 to trigger adaptive H3 subdivision."""

    provider_name = "dense_mock"

    def __init__(self) -> None:
        self.calls: list[tuple[float, float, float]] = []

    def nearby_search(self, center_lat: float, center_lon: float, radius_meters: float, max_results: int = 20):
        self.calls.append((center_lat, center_lon, radius_meters))
        # At coarse radius (>250m) return 20 items to force subdivision; at fine radius return 2 items
        count = 20 if radius_meters > 260 else 2
        return [
            DiscoveredPlaceCandidate(
                external_place_id=f"dense_{round(center_lat, 4)}_{round(center_lon, 4)}_{i}",
                name=f"Spot {i}",
                category="cafes",
                maps_url=None,
                latitude=center_lat + i * 0.0001,
                longitude=center_lon + i * 0.0001,
                rating=4.5,
                review_count=50,
                price_level=2,
                editorial_summary="Cozy spot",
                reviews=["Great coffee"],
            )
            for i in range(count)
        ]


def test_h3_disk_and_freshness_window(sync_db_session):
    cells = get_disk_cells(37.7749, -122.4194, resolution=8, depth=1)
    assert len(cells) == 7

    center = latlng_to_h3(37.7749, -122.4194, 8)
    assert center in cells

    upsert_geolocation_cell(sync_db_session, center, status="completed", last_ingested_at=utcnow())
    sync_db_session.commit()
    fresh_rec = sync_db_session.get(GeolocationIndex, center)
    assert is_cell_fresh(fresh_rec, expiration_hours=8) is True

    stale_time = utcnow() - timedelta(hours=9)
    upsert_geolocation_cell(sync_db_session, center, status="completed", last_ingested_at=stale_time)
    sync_db_session.commit()
    stale_rec = sync_db_session.get(GeolocationIndex, center)
    assert is_cell_fresh(stale_rec, expiration_hours=8) is False


def test_distributed_lock_prevents_duplicate_cell_ingestion(sync_db_session, fake_sync_redis):
    cell = latlng_to_h3(37.7749, -122.4194, 8)
    places_provider = MockPlacesProvider()
    ai_provider = MockAIProvider()

    with distributed_cell_lock(fake_sync_redis, cell, ttl_seconds=60) as acquired:
        assert acquired is True
        # While lock is held, a concurrent worker attempting the same cell skips cleanly
        res = ingest_h3_cell_sync(
            session=sync_db_session,
            redis_client=fake_sync_redis,
            places_provider=places_provider,
            ai_provider=ai_provider,
            h3_index=cell,
        )
        assert res["skipped_locked"] is True

    # After lock release, ingestion runs and populates places + geolocation_index
    tracker = JobTracker(fake_sync_redis)
    job_id = tracker.create_job(cell, [cell], [cell], [])
    res2 = ingest_h3_cell_sync(
        session=sync_db_session,
        redis_client=fake_sync_redis,
        places_provider=places_provider,
        ai_provider=ai_provider,
        h3_index=cell,
        job_id=job_id,
    )
    assert res2["skipped_locked"] is False
    assert res2["discovered"] > 0

    job = tracker.get_job(job_id)
    assert job is not None
    assert job["status"] == "completed"
    assert job["progress"] == 100.0


def test_adaptive_subdivision_on_20_result_limit(fake_sync_redis):
    cell = latlng_to_h3(37.7749, -122.4194, 8)
    provider = DenseProvider()
    limiter = DistributedConcurrencyLimiter(fake_sync_redis, "dense_mock", max_concurrent=5)

    results = discover_cell_with_subdivision(
        provider=provider,
        limiter=limiter,
        h3_index=cell,
        max_resolution=9,
        result_cap=20,
    )
    children = get_cell_children(cell, 9)
    # 1 initial res-8 call + 7 child res-9 calls
    assert len(provider.calls) == 1 + len(children)
    assert len(results) > 20


def test_exclusions_content_hashing_and_licensing_guard(sync_db_session):
    assert is_excluded_place("Joe's Barber Shop", ["barber_shop"]) is True
    assert is_excluded_place("Sunset Apartments", ["premise"]) is True
    assert is_excluded_place("Velvet Roast Cafe", ["cafe"]) is False

    # Disallowed licensing prevents DB persistence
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

    # Idempotent upsert + content hash skips redundant classification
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

    # Identical content hash -> needs_classification is False
    persisted2, needs2 = upsert_place_record(sync_db_session, licensed, base_resolution=8)
    sync_db_session.commit()
    assert persisted2 is True
    assert needs2 is False

    rows = sync_db_session.execute(select(Place)).scalars().all()
    assert len(rows) == 1
