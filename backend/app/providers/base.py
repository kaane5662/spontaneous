from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import hashlib
import json
from typing import Optional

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

    def compute_content_hash(self) -> str:
        payload = {
            "name": self.name,
            "category": self.category,
            "editorial_summary": self.editorial_summary,
            "reviews": self.reviews[:5],
            "rating": self.rating,
            "price_level": self.price_level,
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


class PlacesProvider(ABC):
    provider_name: str = "base"

    @abstractmethod
    def nearby_search(
        self,
        center_lat: float,
        center_lon: float,
        radius_meters: float,
        max_results: int = 20,
    ) -> list[DiscoveredPlaceCandidate]:
        """Fetch up to max_results places and up to 5 reviews per place."""
        raise NotImplementedError


class AIProvider(ABC):
    @abstractmethod
    def parse_natural_query(self, query: str) -> AIQueryStructuredOutput:
        """Transform a natural-language query into structured filters and vibe targets."""
        raise NotImplementedError

    @abstractmethod
    def classify_place(
        self,
        name: str,
        category: str,
        editorial_summary: Optional[str],
        reviews: list[str],
        price_level: Optional[int],
        rating: Optional[float],
    ) -> AIPlaceClassificationOutput:
        """Generate a concise description and 12 vibe scores (null when unsupported)."""
        raise NotImplementedError
