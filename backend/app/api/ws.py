from __future__ import annotations

import asyncio
import json
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.services.presence import (
    disable_presence,
    enable_or_update_presence,
    get_blocked_user_ids,
    list_nearby_presence_users,
    presence_channel_name,
)
from app.services.redis_client import get_async_redis
from app.services.security import decode_user_token

logger = get_logger(__name__)

ws_router = APIRouter()


@ws_router.websocket("/ws/presence")
async def websocket_presence(websocket: WebSocket, token: Optional[str] = None) -> None:
    """Real-time approximate H3 cell-level presence over FastAPI WebSockets + Redis Pub/Sub."""
    if not token:
        await websocket.close(code=4401, reason="Authentication token required")
        return

    user = decode_user_token(token)
    if user is None:
        await websocket.close(code=4401, reason="Invalid or expired token")
        return

    user_id = user["user_id"]
    display_name = user["display_name"]

    await websocket.accept()
    redis_client = get_async_redis()
    pubsub = redis_client.pubsub()
    subscribed_channels: set[str] = set()
    sharing_enabled = False

    async def _update_subscriptions(cells: list[str]) -> None:
        nonlocal subscribed_channels
        desired = {presence_channel_name(c) for c in cells}
        to_add = desired - subscribed_channels
        to_remove = subscribed_channels - desired
        if to_add:
            await pubsub.subscribe(*to_add)
        if to_remove:
            await pubsub.unsubscribe(*to_remove)
        subscribed_channels = desired

    async def _forward_pubsub() -> None:
        while True:
            if not subscribed_channels:
                await asyncio.sleep(0.25)
                continue
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.5)
            if message and message.get("type") == "message":
                try:
                    data = json.loads(message["data"])
                except (json.JSONDecodeError, TypeError):
                    continue

                sender_id = data.get("user_id") or (data.get("user") or {}).get("user_id")
                if sender_id == user_id:
                    continue

                async with AsyncSessionLocal() as db:
                    blocked_ids = await get_blocked_user_ids(redis_client, user_id, db)
                if sender_id and sender_id in blocked_ids:
                    continue

                await websocket.send_json(data)

    forward_task = asyncio.create_task(_forward_pubsub())
    logger.info("ws_presence_connected", user_id=user_id)

    try:
        while True:
            raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON message"})
                continue

            msg_type = msg.get("type")

            if msg_type == "disable":
                sharing_enabled = False
                await disable_presence(redis_client, user_id)
                if subscribed_channels:
                    await pubsub.unsubscribe(*subscribed_channels)
                    subscribed_channels.clear()
                await websocket.send_json({"type": "disabled"})

            elif msg_type in ("enable", "heartbeat"):
                lat = msg.get("latitude")
                lon = msg.get("longitude")
                if lat is None or lon is None:
                    await websocket.send_json({"type": "error", "detail": "latitude and longitude required"})
                    continue

                sharing_enabled = True
                presence_user, cells, _ = await enable_or_update_presence(
                    redis_client=redis_client,
                    user_id=user_id,
                    display_name=display_name,
                    latitude=float(lat),
                    longitude=float(lon),
                    status_note=msg.get("status_note"),
                    selected_place_id=msg.get("selected_place_id"),
                )
                await _update_subscriptions(cells)

                async with AsyncSessionLocal() as db:
                    nearby = await list_nearby_presence_users(
                        redis_client,
                        float(lat),
                        float(lon),
                        viewer_id=user_id,
                        db=db,
                    )

                await websocket.send_json(
                    {
                        "type": "snapshot",
                        "self": presence_user.model_dump(mode="json"),
                        "subscribed_cells": cells,
                        "users": [u.model_dump(mode="json") for u in nearby],
                    }
                )

            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        logger.info("ws_presence_disconnected", user_id=user_id)
    finally:
        forward_task.cancel()
        if sharing_enabled:
            try:
                await disable_presence(redis_client, user_id)
            except Exception as exc:
                logger.warning("ws_cleanup_disable_failed", user_id=user_id, error=str(exc))
        try:
            await pubsub.close()
        except Exception:
            pass
