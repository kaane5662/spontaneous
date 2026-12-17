from __future__ import annotations

import json
import time
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_app_settings
from app.core.logging import get_logger
from app.db.models import UserBlock, utcnow
from app.schemas.presence import PresenceUser
from app.services.geo import get_cell_center, get_disk_cells, latlng_to_h3

logger = get_logger(__name__)


def _user_key(user_id: str) -> str:
    return f"presence:user:{user_id}"


def _cell_key(h3_index: str) -> str:
    return f"presence:cell:{h3_index}"


def presence_channel_name(h3_index: str) -> str:
    return f"presence:channel:{h3_index}"


def _block_key(user_id: str) -> str:
    return f"presence:blocks:{user_id}"


async def _broadcast_to_cells(redis_client: Any, cells: list[str], payload: dict[str, Any]) -> None:
    message = json.dumps(payload)
    for cell in cells:
        await redis_client.publish(presence_channel_name(cell), message)


async def enable_or_update_presence(
    redis_client: Any,
    user_id: str,
    display_name: str,
    latitude: float,
    longitude: float,
    status_note: Optional[str] = None,
    selected_place_id: Optional[int] = None,
) -> tuple[PresenceUser, list[str], str]:
    """Store cell-level presence (never raw GPS) and broadcast join or update event."""
    settings = get_app_settings()
    res = settings.h3_resolution
    depth = settings.neighboring_cell_depth
    ttl = settings.presence_expiration_seconds

    h3_index = latlng_to_h3(latitude, longitude, res)
    approx_lat, approx_lon = get_cell_center(h3_index)
    subscribed_cells = get_disk_cells(latitude, longitude, res, depth)

    existing_raw = await redis_client.get(_user_key(user_id))
    event_type = "join"
    if existing_raw:
        old_cell = json.loads(existing_raw).get("h3_index")
        if old_cell and old_cell != h3_index:
            await redis_client.srem(_cell_key(old_cell), user_id)
        event_type = "update"

    now = utcnow()
    user_payload = {
        "user_id": user_id,
        "display_name": display_name,
        "h3_index": h3_index,
        "approx_lat": round(approx_lat, 5),
        "approx_lon": round(approx_lon, 5),
        "status_note": status_note[:120] if status_note else None,
        "selected_place_id": selected_place_id,
        "updated_at": now.isoformat(),
        "expires_at": time.time() + ttl,
    }

    await redis_client.set(_user_key(user_id), json.dumps(user_payload), ex=ttl)
    await redis_client.sadd(_cell_key(h3_index), user_id)
    await redis_client.expire(_cell_key(h3_index), ttl * 2)

    presence_user = PresenceUser.model_validate(
        {k: v for k, v in user_payload.items() if k != "expires_at"}
    )
    await _broadcast_to_cells(
        redis_client,
        subscribed_cells,
        {"type": event_type, "user": presence_user.model_dump(mode="json")},
    )
    logger.info("presence_updated", user_id=user_id, h3_index=h3_index, event_type=event_type)
    return presence_user, subscribed_cells, event_type


async def disable_presence(redis_client: Any, user_id: str) -> Optional[str]:
    """Immediately remove user presence and broadcast leave event."""
    settings = get_app_settings()
    raw = await redis_client.get(_user_key(user_id))
    await redis_client.delete(_user_key(user_id))

    if not raw:
        return None

    h3_index = json.loads(raw).get("h3_index")
    if h3_index:
        await redis_client.srem(_cell_key(h3_index), user_id)
        approx_lat, approx_lon = get_cell_center(h3_index)
        neighbor_cells = get_disk_cells(
            approx_lat,
            approx_lon,
            settings.h3_resolution,
            settings.neighboring_cell_depth,
        )
        await _broadcast_to_cells(
            redis_client,
            neighbor_cells,
            {"type": "leave", "user_id": user_id, "h3_index": h3_index},
        )
    logger.info("presence_disabled", user_id=user_id, h3_index=h3_index)
    return h3_index


async def get_blocked_user_ids(
    redis_client: Any,
    viewer_id: str,
    db: Optional[AsyncSession] = None,
) -> set[str]:
    """Return all user IDs blocked by or blocking viewer_id."""
    blocked: set[str] = set()
    cached = await redis_client.smembers(_block_key(viewer_id))
    if cached:
        blocked.update(cached)

    if db is not None:
        stmt = select(UserBlock).where(
            (UserBlock.blocker_id == viewer_id) | (UserBlock.blocked_id == viewer_id)
        )
        rows = (await db.execute(stmt)).scalars().all()
        for row in rows:
            blocked.add(row.blocked_id if row.blocker_id == viewer_id else row.blocker_id)
        if blocked:
            await redis_client.sadd(_block_key(viewer_id), *blocked)
            await redis_client.expire(_block_key(viewer_id), 3600)

    return blocked


async def add_block_cache(redis_client: Any, blocker_id: str, blocked_id: str) -> None:
    await redis_client.sadd(_block_key(blocker_id), blocked_id)
    await redis_client.sadd(_block_key(blocked_id), blocker_id)
    await redis_client.expire(_block_key(blocker_id), 3600)
    await redis_client.expire(_block_key(blocked_id), 3600)


async def remove_block_cache(redis_client: Any, blocker_id: str, blocked_id: str) -> None:
    await redis_client.srem(_block_key(blocker_id), blocked_id)


async def list_nearby_presence_users(
    redis_client: Any,
    latitude: float,
    longitude: float,
    viewer_id: Optional[str] = None,
    db: Optional[AsyncSession] = None,
) -> list[PresenceUser]:
    """List active participating users in surrounding H3 cells, excluding expired and blocked users."""
    settings = get_app_settings()
    cells = get_disk_cells(
        latitude,
        longitude,
        settings.h3_resolution,
        settings.neighboring_cell_depth,
    )
    blocked_ids = await get_blocked_user_ids(redis_client, viewer_id, db) if viewer_id else set()

    candidate_ids: set[str] = set()
    for cell in cells:
        candidate_ids.update(await redis_client.smembers(_cell_key(cell)))

    users: list[PresenceUser] = []
    now_ts = time.time()
    for uid in candidate_ids:
        if uid == viewer_id or uid in blocked_ids:
            continue
        raw = await redis_client.get(_user_key(uid))
        if not raw:
            for cell in cells:
                await redis_client.srem(_cell_key(cell), uid)
            continue
        data = json.loads(raw)
        if data.get("expires_at", 0) < now_ts:
            continue
        users.append(
            PresenceUser.model_validate({k: v for k, v in data.items() if k != "expires_at"})
        )
    return users
