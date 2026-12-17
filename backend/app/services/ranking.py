from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from app.core.constants import VIBE_ATTRIBUTES
from app.services.geo import haversine_meters

# Evidence penalty coefficient applied when a requested vibe attribute is null on a place.
# A missing attribute contributes a penalty equal to MISSING_ATTRIBUTE_PENALTY * weight
# (capped so match_score stays within [0.0, 1.0]) and reduces the evidence coverage ratio.
MISSING_ATTRIBUTE_PENALTY = 0.65


@dataclass(frozen=True)
class RankedPlace:
    place: Any
    distance_meters: Optional[float]
    match_score: Optional[float]
    compatibility_percent: Optional[int]
    match_labels: list[str]


def extract_vibe_dict(place: Any) -> dict[str, Optional[float]]:
    return {attr: getattr(place, attr, None) for attr in VIBE_ATTRIBUTES}


def compute_match_score(
    vibes: Mapping[str, Optional[float]],
    vibe_targets: Mapping[str, float],
    vibe_weights: Optional[Mapping[str, float]] = None,
) -> Optional[float]:
    """Compute weighted absolute-difference match score with an evidence penalty for missing attributes.

    Formula:
        match_score = 1 - SUM(weight * ABS(actual - target)) / SUM(weight)
    When a requested attribute is null on the candidate place, we treat its error contribution as
    MISSING_ATTRIBUTE_PENALTY * weight so places with complete, verified evidence outrank places
    lacking attribute coverage.
    """
    if not vibe_targets:
        return None

    total_weight = 0.0
    weighted_error = 0.0

    for attr, target in vibe_targets.items():
        if attr not in VIBE_ATTRIBUTES:
            continue
        weight = 1.0
        if vibe_weights and attr in vibe_weights:
            weight = max(0.01, float(vibe_weights[attr]))

        total_weight += weight
        actual = vibes.get(attr)
        if actual is None:
            weighted_error += weight * MISSING_ATTRIBUTE_PENALTY
        else:
            weighted_error += weight * abs(float(actual) - float(target))

    if total_weight <= 0.0:
        return None

    raw_score = 1.0 - (weighted_error / total_weight)
    return round(max(0.0, min(1.0, raw_score)), 4)


def generate_match_labels(
    vibes: Mapping[str, Optional[float]],
    rating: Optional[float],
    review_count: Optional[int],
    category: str,
    match_score: Optional[float] = None,
) -> list[str]:
    """Mathematically derive human-readable match labels from vibe scores, rating, and category."""
    labels: list[str] = []

    def val(key: str) -> float:
        v = vibes.get(key)
        return float(v) if v is not None else 0.0

    if val("productivity") >= 0.72 and val("cozy") >= 0.60 and val("crowded") <= 0.55:
        labels.append("Great for Studying")
    if val("romantic") >= 0.75:
        labels.append("Romantic")
    if val("cozy") >= 0.75:
        labels.append("Cozy")
    if val("aesthetic") >= 0.78:
        labels.append("Aesthetic")
    if val("scenic") >= 0.75 or (val("outdoor") >= 0.80 and val("scenic") >= 0.60):
        labels.append("Scenic")
    if val("energy") >= 0.75 and val("social") >= 0.70:
        labels.append("Lively Social")
    if val("upscale") >= 0.78:
        labels.append("Upscale")
    if val("family_friendly") >= 0.78:
        labels.append("Family Friendly")
    if val("outdoor") >= 0.75 and "Scenic" not in labels:
        labels.append("Fresh Air")
    if val("entertainment") >= 0.75:
        labels.append("High Energy Fun")

    if rating is not None and rating >= 4.6:
        if review_count is not None and review_count < 250:
            labels.append("Hidden Gem")
        else:
            labels.append("Top Rated")

    if match_score is not None and match_score >= 0.88 and "Strong Match" not in labels:
        labels.insert(0, "Strong Match")

    if not labels:
        category_fallback = {
            "cafes": "Chill Spot",
            "libraries": "Quiet Focus",
            "bookstores": "Browse & Unwind",
            "parks": "Outdoor Escape",
            "museums": "Cultural Pick",
            "bars": "Evening Hangout",
            "nightclubs": "Late Night",
            "restaurants": "Local Dining",
            "landmarks": "Must See",
            "shopping": "Local Finds",
            "entertainment": "Fun Pick",
        }
        labels.append(category_fallback.get(category, "Local Pick"))

    return labels[:4]


def rank_places(
    places: list[Any],
    user_lat: Optional[float] = None,
    user_lon: Optional[float] = None,
    vibe_targets: Optional[dict[str, float]] = None,
    vibe_weights: Optional[dict[str, float]] = None,
) -> list[RankedPlace]:
    """Rank candidate places by match_score (when vibe preferences exist), rating, and distance."""
    ranked: list[RankedPlace] = []
    has_vibes = bool(vibe_targets)

    for place in places:
        dist: Optional[float] = None
        if user_lat is not None and user_lon is not None:
            dist = round(
                haversine_meters(user_lat, user_lon, float(place.latitude), float(place.longitude)),
                1,
            )

        vibes = extract_vibe_dict(place)
        score = compute_match_score(vibes, vibe_targets or {}, vibe_weights) if has_vibes else None
        compat = round(score * 100) if score is not None else None
        labels = generate_match_labels(
            vibes=vibes,
            rating=getattr(place, "rating", None),
            review_count=getattr(place, "review_count", None),
            category=getattr(place, "category", ""),
            match_score=score,
        )
        ranked.append(
            RankedPlace(
                place=place,
                distance_meters=dist,
                match_score=score,
                compatibility_percent=compat,
                match_labels=labels,
            )
        )

    def sort_key(item: RankedPlace) -> tuple[float, float, float]:
        rating_val = float(getattr(item.place, "rating", None) or 0.0)
        dist_val = item.distance_meters if item.distance_meters is not None else float("inf")
        if has_vibes:
            score_val = item.match_score if item.match_score is not None else -1.0
            return (-score_val, -rating_val, dist_val)
        return (0.0, -rating_val, dist_val)

    ranked.sort(key=sort_key)
    return ranked
