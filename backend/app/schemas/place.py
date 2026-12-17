from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.core.constants import STANDARD_CATEGORIES, VIBE_ATTRIBUTES


class CreateIngestionRequest(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    neighbor_depth: Optional[int] = Field(default=None, ge=0, le=3)


class CreateIngestionResponse(BaseModel):
    job_id: str
    status: str
    center_h3_index: str
    target_cells: list[str]
    queued_cells: list[str]
    cached_cells: list[str]


class PlaceSummary(BaseModel):
    id: int
    external_place_id: str
    name: str
    category: str
    description: Optional[str] = None
    maps_url: Optional[str] = None
    latitude: float
    longitude: float
    h3_index: str
    rating: Optional[float] = None
    review_count: Optional[int] = None
    price_level: Optional[int] = None
    vibes: dict[str, Optional[float]] = Field(default_factory=dict)
    distance_meters: Optional[float] = None
    match_score: Optional[float] = None
    compatibility_percent: Optional[int] = None
    match_labels: list[str] = Field(default_factory=list)
    last_classified_at: Optional[datetime] = None


class PollJobResponse(BaseModel):
    job_id: str
    status: str
    progress: float = Field(..., ge=0.0, le=100.0)
    total_cells: int
    completed_cells: list[str]
    failed_cells: list[str]
    discovered_count: int
    discovered_places: list[PlaceSummary] = Field(default_factory=list)
    error: Optional[str] = None


class SearchResponse(BaseModel):
    items: list[PlaceSummary]
    page: int
    page_size: int
    total: int
    total_pages: int
    center_h3_index: Optional[str] = None
    searched_cells: list[str] = Field(default_factory=list)


class VibePreference(BaseModel):
    target: float = Field(..., ge=0.0, le=1.0)
    weight: float = Field(default=1.0, gt=0.0, le=10.0)


class AIQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)


class AIQueryStructuredOutput(BaseModel):
    """Structured filter specification extracted from a natural-language query.
    Unspecified preferences are omitted (None)."""

    categories: Optional[list[str]] = None
    min_price_level: Optional[int] = Field(default=None, ge=0, le=4)
    max_price_level: Optional[int] = Field(default=None, ge=0, le=4)
    min_rating: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    vibe_targets: Optional[dict[str, float]] = None
    vibe_weights: Optional[dict[str, float]] = None

    @field_validator("categories")
    @classmethod
    def validate_categories(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return None
        valid = [c for c in value if c in STANDARD_CATEGORIES]
        return valid or None

    @field_validator("vibe_targets")
    @classmethod
    def validate_vibe_targets(cls, value: Optional[dict[str, float]]) -> Optional[dict[str, float]]:
        if value is None:
            return None
        cleaned = {
            k: round(min(1.0, max(0.0, float(v))), 2)
            for k, v in value.items()
            if k in VIBE_ATTRIBUTES and v is not None
        }
        return cleaned or None

    @field_validator("vibe_weights")
    @classmethod
    def validate_vibe_weights(cls, value: Optional[dict[str, float]]) -> Optional[dict[str, float]]:
        if value is None:
            return None
        cleaned = {
            k: round(min(5.0, max(0.1, float(v))), 2)
            for k, v in value.items()
            if k in VIBE_ATTRIBUTES and v is not None
        }
        return cleaned or None


class AIPlaceClassificationOutput(BaseModel):
    """Structured description and 12 vibe scores generated for a place."""

    description: str = Field(..., min_length=10, max_length=600)
    cozy: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    aesthetic: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    upscale: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    energy: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    crowded: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    romantic: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    social: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    family_friendly: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    productivity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    entertainment: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    outdoor: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    scenic: Optional[float] = Field(default=None, ge=0.0, le=1.0)
