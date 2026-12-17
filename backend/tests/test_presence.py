from __future__ import annotations

import json

import pytest

from app.db.models import UserBlock
from app.services.geo import get_cell_center, latlng_to_h3
from app.services.presence import PresenceService


@pytest.mark.asyncio
async def test_presence_uses_approximate_cell_center_never_exact_gps(fake_async_redis, async_db_session):
    service = PresenceService(fake_async_redis)
    exact_lat, exact_lon = 37.776123, -122.417891
    expected_cell = latlng_to_h3(exact_lat, exact_lon, 8)
    cell_lat, cell_lon = get_cell_center(expected_cell)

    user_a, cells, evt = await service.enable_or_update(
        user_id="usr_a",
        display_name="Alice",
        latitude=exact_lat,
        longitude=exact_lon,
        status_note="Studying at a cafe",
    )
    assert evt == "join"
    assert user_a.h3_index == expected_cell
    assert expected_cell in cells
    # Approximate coordinates match cell center, NOT exact GPS
    assert user_a.approx_lat == pytest.approx(cell_lat, abs=1e-4)
    assert user_a.approx_lon == pytest.approx(cell_lon, abs=1e-4)
    assert abs(user_a.approx_lat - exact_lat) > 1e-5 or abs(user_a.approx_lon - exact_lon) > 1e-5

    # Stored Redis payload also contains no raw GPS
    stored = json.loads(await fake_async_redis.get("presence:user:usr_a"))
    assert "latitude" not in stored
    assert "longitude" not in stored


@pytest.mark.asyncio
async def test_presence_heartbeat_ttl_and_immediate_disable(fake_async_redis, async_db_session):
    service = PresenceService(fake_async_redis)
    await service.enable_or_update("usr_a", "Alice", 37.7749, -122.4194)

    ttl = await fake_async_redis.ttl("presence:user:usr_a")
    assert 0 < ttl <= 90

    nearby_for_b = await service.list_nearby_users(37.7752, -122.4191, viewer_id="usr_b", db=async_db_session)
    assert len(nearby_for_b) == 1
    assert nearby_for_b[0].user_id == "usr_a"

    # Disabling sharing immediately removes user from Redis and nearby lists
    await service.disable("usr_a")
    assert await fake_async_redis.get("presence:user:usr_a") is None
    nearby_after = await service.list_nearby_users(37.7752, -122.4191, viewer_id="usr_b", db=async_db_session)
    assert nearby_after == []


@pytest.mark.asyncio
async def test_presence_blocking_filters_nearby_users(fake_async_redis, async_db_session):
    service = PresenceService(fake_async_redis)
    await service.enable_or_update("usr_a", "Alice", 37.7749, -122.4194)
    await service.enable_or_update("usr_c", "Charlie", 37.7750, -122.4195)

    # usr_b blocks usr_a
    async_db_session.add(UserBlock(blocker_id="usr_b", blocked_id="usr_a"))
    await async_db_session.commit()
    await service.add_block_cache("usr_b", "usr_a")

    nearby_for_b = await service.list_nearby_users(37.7750, -122.4194, viewer_id="usr_b", db=async_db_session)
    visible_ids = {u.user_id for u in nearby_for_b}
    assert "usr_a" not in visible_ids
    assert "usr_c" in visible_ids

    # Bidirectional: usr_a also cannot see usr_b
    await service.enable_or_update("usr_b", "Bob", 37.7750, -122.4194)
    nearby_for_a = await service.list_nearby_users(37.7750, -122.4194, viewer_id="usr_a", db=async_db_session)
    assert "usr_b" not in {u.user_id for u in nearby_for_a}
