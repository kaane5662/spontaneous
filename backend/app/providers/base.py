from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from typing import Callable, Optional

from app.core.constants import EXCLUDED_GOOGLE_PLACE_TYPES, EXCLUDED_NAME_KEYWORDS
from app.schemas.place import AIPlaceClassificationOutput, AIQueryStructuredOutput


@dataclass(frozen=True)
class DiscoveredPlaceCandidate:
    external_place_id: str
    name: str
    category: str
    maps_url: Optional[str]
    latitude: float
    longitude: float
    rating: Optional[float]
    review_count: Optional[int]
    price_level: Optional[int]
    editorial_summary: Optional[str] = None
    reviews: list[str] = field(default_factory=list)
    raw_types: list[str] = field(default_factory=list)
    persistence_allowed: bool = True


PlacesSearchFn = Callable[[float, float, float, int], list[DiscoveredPlaceCandidate]]
ParseQueryFn = Callable[[str], AIQueryStructuredOutput]
ClassifyPlaceFn = Callable[
    [str, str, Optional[str], list[str], Optional[int], Optional[float]],
    AIPlaceClassificationOutput,
]


def compute_candidate_hash(candidate: DiscoveredPlaceCandidate) -> str:
    """Compute a deterministic SHA-256 content hash for idempotent AI classification."""
    payload = {
        "name": candidate.name,
        "category": candidate.category,
        "editorial_summary": candidate.editorial_summary,
        "reviews": candidate.reviews[:5],
        "rating": candidate.rating,
        "price_level": candidate.price_level,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def is_excluded_place(name: str, raw_types: list[str]) -> bool:
    """Filter out residential properties, offices, barbers, and unrelated businesses."""
    lower_types = {t.lower() for t in raw_types}
    if lower_types.intersection(EXCLUDED_GOOGLE_PLACE_TYPES):
        return True
    lower_name = name.lower()
    return any(keyword in lower_name for keyword in EXCLUDED_NAME_KEYWORDS)
