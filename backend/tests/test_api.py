from __future__ import annotations

import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import routes as api_routes
from app.db.session import get_async_db
from app.main import app
from app.providers.mock_data import MockAIProvider, MockPlacesProvider
from app.services.geo import latlng_to_h3
from app.services.ingestion import ingest_h3_cell_sync


@pytest.mark.asyncio
async def test_api_end_to_end_flow(async_db_session, sync_db_session, fake_sync_redis, fake_async_redis, monkeypatch):
    # Override DB and Redis dependencies with isolated test doubles
    async def _override_db():
        yield async_db_session

    app.dependency_overrides[get_async_db] = _override_db
    monkeypatch.setattr(api_routes, "get_sync_redis", lambda: fake_sync_redis)
    monkeypatch.setattr(api_routes, "get_async_redis", lambda: fake_async_redis)

    # Execute Celery dispatch synchronously against our test sync DB so /poll sees real ingested places
    def _fake_apply_async(args, queue=None):
        h3_idx, job_id = args
        # Mirror into async_db_session by running on the same sqlite file? Even simpler: ingest into async_db via sync engine on same url
        ingest_h3_cell_sync(
            session=sync_db_session,
            redis_client=fake_sync_redis,
            places_provider=MockPlacesProvider(),
            ai_provider=MockAIProvider(),
            h3_index=h3_idx,
            job_id=job_id,
        )

    monkeypatch.setattr(api_routes.discover_h3_cell_task, "apply_async", _fake_apply_async)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Health & config
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        cfg = await client.get("/config")
        assert cfg.status_code == 200
        assert cfg.json()["h3_resolution"] == 8
        assert cfg.json()["pagination"] == 10

        # AI structured query parsing omits unspecified preferences
        ai_res = await client.post("/ai", json={"query": "Cozy aesthetic cafe for studying under $$"})
        assert ai_res.status_code == 200
        ai_json = ai_res.json()
        assert "cafes" in ai_json["categories"]
        assert ai_json["max_price_level"] == 2
        assert "min_rating" not in ai_json  # Omitted because unspecified

        # Create ingestion job
        create_res = await client.post("/create", json={"latitude": 37.7749, "longitude": -122.4194})
        assert create_res.status_code == 200
        create_data = create_res.json()
        assert create_data["center_h3_index"] == latlng_to_h3(37.7749, -122.4194, 8)
        assert len(create_data["target_cells"]) == 7

        # Poll job reaches terminal completed state
        poll_res = await client.get(f"/poll/{create_data['job_id']}")
        assert poll_res.status_code == 200
        poll_data = poll_res.json()
        assert poll_data["status"] == "completed"
        assert poll_data["progress"] == 100.0

        # Auth session & presence block/report
        auth_res = await client.post("/auth/session", json={"display_name": "Tester"})
        assert auth_res.status_code == 200
        token = auth_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        block_res = await client.post("/presence/block", json={"blocked_user_id": "usr_bad"}, headers=headers)
        assert block_res.status_code == 200

        report_res = await client.post(
            "/presence/report",
            json={"reported_user_id": "usr_bad", "reason": "Spam"},
            headers=headers,
        )
        assert report_res.status_code == 200

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_search_endpoint_pagination_and_haversine(async_db_session, monkeypatch):
    from app.db.models import Place

    h3_idx = latlng_to_h3(37.7749, -122.4194, 8)
    for i in range(12):
        async_db_session.add(
            Place(
                external_place_id=f"search_p_{i}",
                name=f"Cafe {i}",
                category="cafes",
                description="Test cafe",
                latitude=37.7749 + i * 0.0002,
                longitude=-122.4194,
                h3_index=h3_idx,
                rating=4.0 + (i % 10) * 0.08,
                review_count=100,
                price_level=1,
                cozy=0.9 if i % 2 == 0 else 0.3,
                productivity=0.85,
            )
        )
    await async_db_session.commit()

    async def _override_db():
        yield async_db_session

    app.dependency_overrides[get_async_db] = _override_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res_p1 = await client.get(
            "/search",
            params={
                "lat": 37.7749,
                "lon": -122.4194,
                "categories": "cafes",
                "vibe_targets": json.dumps({"cozy": 0.95}),
                "page": 1,
            },
        )
        assert res_p1.status_code == 200
        d1 = res_p1.json()
        assert d1["total"] == 12
        assert len(d1["items"]) == 10
        assert d1["total_pages"] == 2
        assert d1["items"][0]["compatibility_percent"] is not None

        res_p2 = await client.get(
            "/search",
            params={
                "lat": 37.7749,
                "lon": -122.4194,
                "categories": "cafes",
                "vibe_targets": json.dumps({"cozy": 0.95}),
                "page": 2,
            },
        )
        assert res_p2.status_code == 200
        assert len(res_p2.json()["items"]) == 2

    app.dependency_overrides.clear()
