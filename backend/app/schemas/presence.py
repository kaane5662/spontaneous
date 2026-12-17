from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SessionAuthRequest(BaseModel):
    display_name: str = Field(..., min_length=2, max_length=32)


class SessionAuthResponse(BaseModel):
    user_id: str
    display_name: str
    access_token: str
    token_type: str = "bearer"


class PresenceUser(BaseModel):
    user_id: str
    display_name: str
    h3_index: str
    approx_lat: float
    approx_lon: float
    status_note: Optional[str] = None
    selected_place_id: Optional[int] = None
    updated_at: datetime


class BlockUserRequest(BaseModel):
    blocked_user_id: str = Field(..., min_length=1, max_length=64)


class ReportUserRequest(BaseModel):
    reported_user_id: str = Field(..., min_length=1, max_length=64)
    reason: str = Field(..., min_length=3, max_length=500)


class PresenceActionResponse(BaseModel):
    ok: bool
    message: str
