from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.ranking import (
    MISSING_ATTRIBUTE_PENALTY,
    compute_match_score,
    generate_match_labels,
    rank_places,
)


def _make_place(**kwargs):
    defaults = {
        "id": 1,
        "external_place_id": "p1",
        "name": "Test Place",
        "category": "cafes",
        "description": "Nice place",
        "maps_url": "https://maps.google.com",
        "latitude": 37.7749,
        "longitude": -122.4194,
        "h3_index": "8828308281fffff",
        "rating": 4.5,
        "review_count": 100,
        "price_level": 2,
        "cozy": None,
        "aesthetic": None,
        "upscale": None,
        "energy": None,
        "crowded": None,
        "romantic": None,
        "social": None,
        "family_friendly": None,
        "productivity": None,
        "entertainment": None,
        "outdoor": None,
        "scenic": None,
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_weighted_absolute_difference_formula():
    vibes = {"cozy": 0.9, "romantic": 0.8}
    targets = {"cozy": 1.0, "romantic": 0.5}
    weights = {"cozy": 2.0, "romantic": 1.0}
    # Expected: 1 - (2*|0.9-1.0| + 1*|0.8-0.5|) / (2 + 1) = 1 - (0.2 + 0.3)/3 = 1 - 0.166667 = 0.8333
    score = compute_match_score(vibes, targets, weights)
    assert score == pytest.approx(0.8333, abs=1e-4)


def test_missing_attribute_evidence_penalty():
    complete = {"cozy": 0.8, "productivity": 0.8}
    incomplete = {"cozy": 0.8, "productivity": None}
    targets = {"cozy": 0.8, "productivity": 0.8}
    weights = {"cozy": 1.0, "productivity": 1.0}

    complete_score = compute_match_score(complete, targets, weights)
    incomplete_score = compute_match_score(incomplete, targets, weights)

    assert complete_score == 1.0
    expected_incomplete = round(1.0 - (MISSING_ATTRIBUTE_PENALTY / 2.0), 4)
    assert incomplete_score == pytest.approx(expected_incomplete, abs=1e-4)
    assert complete_score > incomplete_score


def test_no_vibe_preferences_fallback_orders_by_rating_then_distance():
    near_lower_rated = _make_place(id=1, name="Near", rating=4.2, latitude=37.7750, longitude=-122.4194)
    far_higher_rated = _make_place(id=2, name="Top", rating=4.9, latitude=37.7850, longitude=-122.4194)
    near_same_rating = _make_place(id=3, name="Tie Near", rating=4.9, latitude=37.7751, longitude=-122.4194)

    ranked = rank_places(
        [near_lower_rated, far_higher_rated, near_same_rating],
        user_lat=37.7749,
        user_lon=-122.4194,
        vibe_targets=None,
    )
    assert [r.place.id for r in ranked] == [3, 2, 1]
    assert all(r.match_score is None for r in ranked)


def test_ranking_orders_by_match_score_then_rating_then_distance():
    best_match = _make_place(id=1, cozy=0.95, productivity=0.92, rating=4.5)
    weak_match = _make_place(id=2, cozy=0.20, productivity=0.30, rating=5.0)
    missing_evidence = _make_place(id=3, cozy=0.95, productivity=None, rating=4.8)

    ranked = rank_places(
        [weak_match, missing_evidence, best_match],
        user_lat=37.7749,
        user_lon=-122.4194,
        vibe_targets={"cozy": 0.95, "productivity": 0.90},
        vibe_weights={"cozy": 1.0, "productivity": 1.0},
    )
    assert [r.place.id for r in ranked] == [1, 3, 2]
    assert ranked[0].compatibility_percent >= 98


def test_match_labels_generation():
    labels = generate_match_labels(
        vibes={"cozy": 0.9, "productivity": 0.85, "crowded": 0.2, "romantic": 0.8},
        rating=4.8,
        review_count=120,
        category="cafes",
        match_score=0.92,
    )
    assert "Strong Match" in labels
    assert "Great for Studying" in labels
    assert "Romantic" in labels
    assert len(labels) <= 4
