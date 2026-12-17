from __future__ import annotations

from typing import Any, Optional

import httpx

from app.core.constants import EXCLUDED_GOOGLE_PLACE_TYPES
from app.core.logging import get_logger
from app.providers.base import DiscoveredPlaceCandidate, PlacesProvider, is_excluded_place

logger = get_logger(__name__)

GOOGLE_PLACES_NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"

INCLUDED_GOOGLE_TYPES = [
    "restaurant",
    "cafe",
    "bar",
    "night_club",
    "park",
    "museum",
    "library",
    "book_store",
    "tourist_attraction",
    "shopping_mall",
    "movie_theater",
    "bowling_alley",
    "art_gallery",
    "amusement_center",
]

GOOGLE_TYPE_TO_STANDARD: dict[str, str] = {
    "restaurant": "restaurants",
    "bakery": "cafes",
    "cafe": "cafes",
    "coffee_shop": "cafes",
    "bar": "bars",
    "pub": "bars",
    "wine_bar": "bars",
    "night_club": "nightclubs",
    "park": "parks",
    "botanical_garden": "parks",
    "museum": "museums",
    "art_gallery": "museums",
    "library": "libraries",
    "book_store": "bookstores",
    "tourist_attraction": "landmarks",
    "historical_landmark": "landmarks",
    "shopping_mall": "shopping",
    "department_store": "shopping",
    "clothing_store": "shopping",
    "movie_theater": "entertainment",
    "bowling_alley": "entertainment",
    "amusement_center": "entertainment",
    "performing_arts_theater": "entertainment",
}

PRICE_LEVEL_MAP: dict[str, int] = {
    "PRICE_LEVEL_FREE": 0,
    "PRICE_LEVEL_INEXPENSIVE": 1,
    "PRICE_LEVEL_MODERATE": 2,
    "PRICE_LEVEL_EXPENSIVE": 3,
    "PRICE_LEVEL_VERY_EXPENSIVE": 4,
}


def map_google_category(types: list[str]) -> str:
    for t in types:
        if t in GOOGLE_TYPE_TO_STANDARD:
            return GOOGLE_TYPE_TO_STANDARD[t]
    return "entertainment"


class GooglePlacesProvider(PlacesProvider):
    provider_name = "google_places"

    def __init__(
        self,
        api_key: str,
        persistence_allowed: bool = True,
        timeout_seconds: float = 12.0,
    ) -> None:
        self.api_key = api_key
        self.persistence_allowed = persistence_allowed
        self.timeout_seconds = timeout_seconds

    def nearby_search(
        self,
        center_lat: float,
        center_lon: float,
        radius_meters: float,
        max_results: int = 20,
    ) -> list[DiscoveredPlaceCandidate]:
        logger.info("Creating search request")
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": (
                "places.id,places.displayName,places.types,places.location,"
                "places.rating,places.userRatingCount,places.priceLevel,"
                "places.googleMapsUri,places.editorialSummary,places.reviews"
            ),
        }
        payload: dict[str, Any] = {
            "includedTypes": INCLUDED_GOOGLE_TYPES,
            "excludedTypes": list(EXCLUDED_GOOGLE_PLACE_TYPES),
            "maxResultCount": min(20, max_results),
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": center_lat, "longitude": center_lon},
                    "radius": min(50000.0, max(50.0, radius_meters)),
                }
            },
        }

        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(GOOGLE_PLACES_NEARBY_URL, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()

        logger.info(f'there is data from this {data}')
        results: list[DiscoveredPlaceCandidate] = []
        for raw in data.get("places", []):
            name = (raw.get("displayName") or {}).get("text") or "Unnamed Place"
            raw_types: list[str] = raw.get("types") or []
            if is_excluded_place(name, raw_types):
                continue
            

            loc = raw.get("location") or {}
            lat = loc.get("latitude")
            lon = loc.get("longitude")
            if lat is None or lon is None:
                continue

            reviews_raw = raw.get("reviews") or []
            reviews: list[str] = []
            for rev in reviews_raw[:5]:
                txt = ((rev.get("text") or {}).get("text")) or ((rev.get("originalText") or {}).get("text"))
                if txt:
                    reviews.append(txt.strip())

            price_str: Optional[str] = raw.get("priceLevel")
            price_level = PRICE_LEVEL_MAP.get(price_str) if price_str else None
            editorial = (raw.get("editorialSummary") or {}).get("text")

            results.append(
                DiscoveredPlaceCandidate(
                    external_place_id=str(raw["id"]),
                    name=name,
                    category=map_google_category(raw_types),
                    maps_url=raw.get("googleMapsUri"),
                    latitude=float(lat),
                    longitude=float(lon),
                    rating=float(raw["rating"]) if raw.get("rating") is not None else None,
                    review_count=int(raw["userRatingCount"]) if raw.get("userRatingCount") is not None else None,
                    price_level=price_level,
                    editorial_summary=editorial,
                    reviews=reviews,
                    raw_types=raw_types,
                    persistence_allowed=self.persistence_allowed,
                )
            )
        logger.info("google_places_nearby_fetched", count=len(results), lat=center_lat, lon=center_lon)
        return results
