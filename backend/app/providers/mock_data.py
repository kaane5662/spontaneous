from __future__ import annotations

import hashlib
import math
import re
from typing import Optional

from app.providers.base import AIProvider, DiscoveredPlaceCandidate, PlacesProvider, is_excluded_place
from app.schemas.place import AIPlaceClassificationOutput, AIQueryStructuredOutput

# Realistic template places scattered deterministically around any requested H3 cell center
# so developers and reviewers can explore anywhere in the world in mock mode.
MOCK_PLACE_TEMPLATES: list[dict] = [
    {
        "slug": "velvet-roast-atelier",
        "name": "Velvet Roast Atelier",
        "category": "cafes",
        "rating": 4.8,
        "review_count": 340,
        "price_level": 2,
        "editorial_summary": "Warm wood-toned espresso bar with pour-over flights, plush corner booths, and fast Wi-Fi.",
        "reviews": [
            "Super cozy interior with warm Edison bulbs and quiet acoustic playlists. My favorite study spot.",
            "Aesthetic ceramic mugs and sunlight pouring through tall windows. Great matcha and espresso.",
            "Calm energy on weekdays, plenty of outlets for laptop productivity.",
        ],
        "dlat": 0.0014,
        "dlon": 0.0011,
        "vibes": {
            "cozy": 0.94, "aesthetic": 0.90, "upscale": 0.45, "energy": 0.25,
            "crowded": 0.35, "romantic": 0.65, "social": 0.55, "family_friendly": 0.60,
            "productivity": 0.92, "entertainment": 0.15, "outdoor": 0.30, "scenic": 0.40,
        },
    },
    {
        "slug": "lumina-rooftop-bistro",
        "name": "Lumina Rooftop Bistro",
        "category": "restaurants",
        "rating": 4.7,
        "review_count": 512,
        "price_level": 3,
        "editorial_summary": "Candlelit seasonal kitchen overlooking the skyline with natural wine and small plates.",
        "reviews": [
            "Unbelievable sunset views and romantic candlelit tables. Worth every penny for date night.",
            "Upscale atmosphere without feeling stiff. Service is attentive and aesthetic plating.",
            "Outdoor terrace heaters keep it comfortable year-round.",
        ],
        "dlat": -0.0018,
        "dlon": 0.0022,
        "vibes": {
            "cozy": 0.68, "aesthetic": 0.92, "upscale": 0.85, "energy": 0.55,
            "crowded": 0.62, "romantic": 0.95, "social": 0.74, "family_friendly": 0.35,
            "productivity": 0.10, "entertainment": 0.45, "outdoor": 0.82, "scenic": 0.91,
        },
    },
    {
        "slug": "neon-fern-listening-bar",
        "name": "Neon Fern Listening Bar",
        "category": "bars",
        "rating": 4.6,
        "review_count": 218,
        "price_level": 2,
        "editorial_summary": "Vinyl-only hi-fi cocktail lounge tucked behind a botanical courtyard.",
        "reviews": [
            "Incredible warm analog sound system and inventive yuzu cocktails. Intimate yet social crowd.",
            "Not too loud to talk, moody pink lighting and velvet banquettes.",
            "Hidden gem for late-evening drinks and music lovers.",
        ],
        "dlat": 0.0021,
        "dlon": -0.0017,
        "vibes": {
            "cozy": 0.76, "aesthetic": 0.89, "upscale": 0.68, "energy": 0.72,
            "crowded": 0.58, "romantic": 0.82, "social": 0.86, "family_friendly": 0.05,
            "productivity": 0.05, "entertainment": 0.78, "outdoor": 0.40, "scenic": 0.35,
        },
    },
    {
        "slug": "folio-and-fern-books",
        "name": "Folio & Fern Bookshop",
        "category": "bookstores",
        "rating": 4.9,
        "review_count": 185,
        "price_level": 2,
        "editorial_summary": "Independent art & literature bookstore with reading nooks and a small tea counter.",
        "reviews": [
            "Floor-to-ceiling oak shelves, quiet reading benches, and thoughtful staff picks.",
            "Peaceful hideaway on a rainy afternoon. Very cozy and inspiring.",
            "Great for slow browsing with kids or solo reading.",
        ],
        "dlat": -0.0011,
        "dlon": -0.0024,
        "vibes": {
            "cozy": 0.96, "aesthetic": 0.87, "upscale": 0.40, "energy": 0.15,
            "crowded": 0.25, "romantic": 0.62, "social": 0.32, "family_friendly": 0.85,
            "productivity": 0.80, "entertainment": 0.20, "outdoor": None, "scenic": None,
        },
    },
    {
        "slug": "botanic-promenade-park",
        "name": "Botanic Promenade Park",
        "category": "parks",
        "rating": 4.8,
        "review_count": 940,
        "price_level": 0,
        "editorial_summary": "Tree-lined lakeside walking path with wildflower meadows, sculpture lawns, and picnic benches.",
        "reviews": [
            "Gorgeous golden-hour reflections on the water. Free, peaceful, and family friendly.",
            "Plenty of shaded benches and scenic bridges for an afternoon walk or sketch session.",
            "Clean trails, popular with joggers and picnic groups on weekends.",
        ],
        "dlat": 0.0028,
        "dlon": 0.0019,
        "vibes": {
            "cozy": 0.55, "aesthetic": 0.84, "upscale": 0.20, "energy": 0.45,
            "crowded": 0.42, "romantic": 0.78, "social": 0.65, "family_friendly": 0.96,
            "productivity": 0.40, "entertainment": 0.30, "outdoor": 1.0, "scenic": 0.95,
        },
    },
    {
        "slug": "civic-modern-gallery",
        "name": "Civic Modern Art Pavilion",
        "category": "museums",
        "rating": 4.7,
        "review_count": 410,
        "price_level": 1,
        "editorial_summary": "Minimalist concrete-and-glass gallery showcasing contemporary light installations and local sculpture.",
        "reviews": [
            "Thought-provoking exhibitions and serene sunlit atrium. Budget-friendly entry.",
            "Very photogenic architecture and calm vibe.",
            "Interactive kids workshop room on Sundays.",
        ],
        "dlat": -0.0025,
        "dlon": 0.0008,
        "vibes": {
            "cozy": 0.35, "aesthetic": 0.95, "upscale": 0.65, "energy": 0.30,
            "crowded": 0.38, "romantic": 0.68, "social": 0.48, "family_friendly": 0.82,
            "productivity": 0.45, "entertainment": 0.62, "outdoor": 0.25, "scenic": 0.70,
        },
    },
    {
        "slug": "atrium-public-library",
        "name": "Atrium Commons Library",
        "category": "libraries",
        "rating": 4.8,
        "review_count": 290,
        "price_level": 0,
        "editorial_summary": "Sun-drenched reading hall with quiet study carrels, reservable pods, and local history archives.",
        "reviews": [
            "Silent top floor is unbeatable for deep work and studying. Free fast wifi.",
            "Beautiful vaulted ceiling and warm desk lamps.",
            "Welcoming community space with zero pressure to spend money.",
        ],
        "dlat": 0.0007,
        "dlon": -0.0029,
        "vibes": {
            "cozy": 0.78, "aesthetic": 0.82, "upscale": 0.25, "energy": 0.10,
            "crowded": 0.30, "romantic": 0.20, "social": 0.22, "family_friendly": 0.88,
            "productivity": 0.98, "entertainment": 0.10, "outdoor": None, "scenic": 0.35,
        },
    },
    {
        "slug": "pulse-underground-club",
        "name": "Pulse Underground",
        "category": "nightclubs",
        "rating": 4.5,
        "review_count": 620,
        "price_level": 2,
        "editorial_summary": "High-energy house and techno dance floor with custom spatial lighting.",
        "reviews": [
            "Electric crowd after midnight and top-tier resident DJs.",
            "Packed dance floor, great sound, loud and high energy all night.",
            "Drinks are reasonably priced compared to downtown clubs.",
        ],
        "dlat": -0.0029,
        "dlon": -0.0014,
        "vibes": {
            "cozy": 0.10, "aesthetic": 0.74, "upscale": 0.55, "energy": 0.98,
            "crowded": 0.92, "romantic": 0.30, "social": 0.94, "family_friendly": 0.0,
            "productivity": 0.0, "entertainment": 0.95, "outdoor": None, "scenic": None,
        },
    },
    {
        "slug": "lantern-alley-market",
        "name": "Lantern Alley Night Market",
        "category": "shopping",
        "rating": 4.6,
        "review_count": 780,
        "price_level": 1,
        "editorial_summary": "Open-air artisan stalls, indie ceramics, street bites, and string-lit courtyards.",
        "reviews": [
            "Vibrant weekend hangout with unique handmade gifts and cheap eats.",
            "Fun outdoor atmosphere for groups and families.",
            "Can get bustling around 7pm, lots to see and browse.",
        ],
        "dlat": 0.0019,
        "dlon": 0.0027,
        "vibes": {
            "cozy": 0.52, "aesthetic": 0.80, "upscale": 0.25, "energy": 0.78,
            "crowded": 0.80, "romantic": 0.58, "social": 0.88, "family_friendly": 0.84,
            "productivity": 0.05, "entertainment": 0.82, "outdoor": 0.90, "scenic": 0.65,
        },
    },
    {
        "slug": "harbor-arcade-bowl",
        "name": "Starlight Retro Arcade & Lounge",
        "category": "entertainment",
        "rating": 4.6,
        "review_count": 430,
        "price_level": 2,
        "editorial_summary": "Restored vintage pinball, rhythm games, craft sodas, and friendly tournament nights.",
        "reviews": [
            "Super fun group date or friends night out. Good mix of classic cabinets and cozy booths.",
            "Lively without feeling overwhelming, great value tokens.",
            "Kids loved it in the afternoon; adults take over in the evening.",
        ],
        "dlat": -0.0008,
        "dlon": 0.0031,
        "vibes": {
            "cozy": 0.45, "aesthetic": 0.76, "upscale": 0.30, "energy": 0.85,
            "crowded": 0.68, "romantic": 0.48, "social": 0.92, "family_friendly": 0.80,
            "productivity": 0.05, "entertainment": 0.97, "outdoor": None, "scenic": None,
        },
    },
    {
        "slug": "solstice-espresso-yard",
        "name": "Solstice Espresso Yard",
        "category": "cafes",
        "rating": 4.5,
        "review_count": 145,
        "price_level": 1,
        "editorial_summary": "Budget-friendly neighborhood coffee window with shaded garden tables.",
        "reviews": [
            "Affordable iced lattes and sunny courtyard seating. Great quick study or catch-up spot.",
            "Friendly baristas, laid-back outdoor vibe.",
            "Not fancy, just really good coffee and peaceful plants.",
        ],
        "dlat": 0.0004,
        "dlon": 0.0016,
        "vibes": {
            "cozy": 0.82, "aesthetic": 0.70, "upscale": 0.18, "energy": 0.38,
            "crowded": 0.35, "romantic": 0.45, "social": 0.66, "family_friendly": 0.78,
            "productivity": 0.76, "entertainment": 0.20, "outdoor": 0.88, "scenic": 0.58,
        },
    },
    {
        "slug": "belvedere-clocktower-overlook",
        "name": "Belvedere Heritage Overlook",
        "category": "landmarks",
        "rating": 4.9,
        "review_count": 1120,
        "price_level": 0,
        "editorial_summary": "Historic stone terrace and bell tower offering panoramic views of the district.",
        "reviews": [
            "Best free panoramic spot in the area, especially at dusk.",
            "Romantic and memorable landmark for visitors and locals alike.",
            "Easy cobblestone walk, great photos.",
        ],
        "dlat": -0.0019,
        "dlon": -0.0005,
        "vibes": {
            "cozy": 0.40, "aesthetic": 0.90, "upscale": 0.35, "energy": 0.35,
            "crowded": 0.52, "romantic": 0.88, "social": 0.55, "family_friendly": 0.90,
            "productivity": 0.10, "entertainment": 0.40, "outdoor": 0.96, "scenic": 0.99,
        },
    },
    # Intentionally include an excluded entry to validate exclusion logic in pipelines/tests
    {
        "slug": "apex-barber-and-office",
        "name": "Apex Barber & Corporate Office",
        "category": "shopping",
        "rating": 4.2,
        "review_count": 20,
        "price_level": 1,
        "editorial_summary": "Haircuts and office suites.",
        "reviews": ["Quick trim."],
        "dlat": 0.0002,
        "dlon": -0.0002,
        "raw_types": ["barber_shop", "corporate_office"],
        "vibes": {},
    },
]


class MockPlacesProvider(PlacesProvider):
    provider_name = "mock_google_places"

    def __init__(self, persistence_allowed: bool = True) -> None:
        self.persistence_allowed = persistence_allowed

    def nearby_search(
        self,
        center_lat: float,
        center_lon: float,
        radius_meters: float,
        max_results: int = 20,
    ) -> list[DiscoveredPlaceCandidate]:
        # Create a deterministic spatial bucket key (~3km grid) so nearby cells share/overlap places cleanly
        bucket_lat = round(center_lat, 2)
        bucket_lon = round(center_lon, 2)
        bucket_hash = hashlib.md5(f"{bucket_lat:.2f}:{bucket_lon:.2f}".encode()).hexdigest()[:8]

        candidates: list[DiscoveredPlaceCandidate] = []
        for idx, tpl in enumerate(MOCK_PLACE_TEMPLATES):
            raw_types = tpl.get("raw_types", [])
            if is_excluded_place(tpl["name"], raw_types):
                continue

            # Deterministic offset scaled to keep places within the search circle
            scale = max(0.4, min(1.3, radius_meters / 550.0))
            lat = round(bucket_lat + tpl["dlat"] * scale, 6)
            lon = round(bucket_lon + tpl["dlon"] * scale, 6)

            # Check approximate distance from requested center
            dlat_m = (lat - center_lat) * 111_320.0
            dlon_m = (lon - center_lon) * 111_320.0 * max(0.2, math.cos(math.radians(center_lat)))
            if math.hypot(dlat_m, dlon_m) > max(radius_meters * 1.6, 1200.0):
                continue

            ext_id = f"mock_{bucket_hash}_{tpl['slug']}"
            candidates.append(
                DiscoveredPlaceCandidate(
                    external_place_id=ext_id,
                    name=tpl["name"],
                    category=tpl["category"],
                    maps_url=f"https://www.google.com/maps/search/?api=1&query={lat},{lon}",
                    latitude=lat,
                    longitude=lon,
                    rating=tpl["rating"],
                    review_count=tpl["review_count"],
                    price_level=tpl["price_level"],
                    editorial_summary=tpl["editorial_summary"],
                    reviews=list(tpl["reviews"][:5]),
                    raw_types=raw_types,
                    persistence_allowed=self.persistence_allowed,
                )
            )
            if len(candidates) >= max_results:
                break

        return candidates


class MockAIProvider(AIProvider):
    """Deterministic rule-based + keyword AI mock for development without an OpenAI key."""

    def parse_natural_query(self, query: str) -> AIQueryStructuredOutput:
        q = query.lower()
        categories: list[str] = []
        vibe_targets: dict[str, float] = {}
        vibe_weights: dict[str, float] = {}
        max_price: Optional[int] = None
        min_price: Optional[int] = None
        min_rating: Optional[float] = None

        category_keywords = {
            "cafes": ["cafe", "coffee", "espresso", "matcha", "latte", "tea"],
            "restaurants": ["restaurant", "dinner", "lunch", "brunch", "food", "eat", "bistro", "dining"],
            "bars": ["bar", "cocktail", "drinks", "pub", "wine", "listening bar"],
            "nightclubs": ["club", "nightclub", "dance", "dj", "rave", "techno"],
            "parks": ["park", "walk", "picnic", "nature", "trail", "garden"],
            "museums": ["museum", "gallery", "art", "exhibition"],
            "libraries": ["library", "libraries", "quiet hall"],
            "bookstores": ["bookstore", "bookshop", "books", "reading"],
            "landmarks": ["landmark", "overlook", "viewpoint", "monument", "historic"],
            "shopping": ["shop", "shopping", "market", "boutique", "stalls"],
            "entertainment": ["arcade", "bowling", "entertainment", "games", "fun", "cinema"],
        }
        for cat, words in category_keywords.items():
            if any(re.search(rf"\b{re.escape(w)}s?\b", q) for w in words):
                categories.append(cat)

        # Price cues (check longest / most specific dollar tiers first)
        if any(w in q for w in ["free", "no cost"]):
            max_price = 0
        elif any(w in q for w in ["upscale", "fancy", "luxury", "fine dining", "splurge"]) or "$$$" in q:
            min_price = 2
        elif any(w in q for w in ["moderate", "reasonable"]) or "$$" in q:
            max_price = 2
        elif any(w in q for w in ["cheap", "budget", "affordable", "inexpensive", "under 15"]) or re.search(
            r"\bunder \$(?!\$)", q
        ):
            max_price = 1

        # Rating cues
        if any(w in q for w in ["top rated", "best", "highly rated", "4.5+", "great reviews"]):
            min_rating = 4.5

        # Vibe mappings
        vibe_cues: list[tuple[list[str], str, float, float]] = [
            (["cozy", "warm", "snug", "intimate", "comfy"], "cozy", 0.9, 1.5),
            (["aesthetic", "instagram", "pretty", "photogenic", "design", "vibey"], "aesthetic", 0.88, 1.3),
            (["upscale", "fancy", "elegant", "classy", "luxury"], "upscale", 0.85, 1.3),
            (["energetic", "lively", "energetic", "high energy", "party", "upbeat"], "energy", 0.85, 1.3),
            (["quiet", "calm", "chill", "relaxed", "peaceful"], "energy", 0.2, 1.3),
            (["uncrowded", "not crowded", "empty", "quiet"], "crowded", 0.25, 1.2),
            (["bustling", "crowded", "packed"], "crowded", 0.8, 1.1),
            (["romantic", "date", "date night", "anniversary"], "romantic", 0.92, 1.6),
            (["social", "friends", "group", "hangout", "meet people"], "social", 0.85, 1.4),
            (["family", "kids", "family friendly", "children"], "family_friendly", 0.9, 1.5),
            (["study", "studying", "work", "laptop", "focus", "productive", "read"], "productivity", 0.9, 1.6),
            (["fun", "games", "entertainment", "exciting"], "entertainment", 0.85, 1.3),
            (["outdoor", "outside", "patio", "rooftop", "open air", "fresh air"], "outdoor", 0.88, 1.4),
            (["scenic", "view", "views", "sunset", "skyline", "lake"], "scenic", 0.88, 1.4),
        ]
        for cues, attr, target, weight in vibe_cues:
            if any(c in q for c in cues):
                vibe_targets[attr] = target
                vibe_weights[attr] = weight

        return AIQueryStructuredOutput(
            categories=categories or None,
            min_price_level=min_price,
            max_price_level=max_price,
            min_rating=min_rating,
            vibe_targets=vibe_targets or None,
            vibe_weights=vibe_weights or None,
        )

    def classify_place(
        self,
        name: str,
        category: str,
        editorial_summary: Optional[str],
        reviews: list[str],
        price_level: Optional[int],
        rating: Optional[float],
    ) -> AIPlaceClassificationOutput:
        # Match against mock templates when available for ultra-clean scores
        for tpl in MOCK_PLACE_TEMPLATES:
            if tpl["name"].lower() == name.lower():
                vibes = tpl["vibes"]
                return AIPlaceClassificationOutput(
                    description=tpl["editorial_summary"],
                    **vibes,
                )

        # Fallback heuristic from text evidence only; leave unsupported attributes None
        text = " ".join(filter(None, [editorial_summary, *reviews])).lower()
        scores: dict[str, Optional[float]] = {
            "cozy": 0.85 if any(w in text for w in ("cozy", "warm", "intimate")) else None,
            "aesthetic": 0.85 if any(w in text for w in ("aesthetic", "design", "photogenic")) else None,
            "upscale": 0.85 if (price_level is not None and price_level >= 3) or "upscale" in text else None,
            "energy": 0.85 if any(w in text for w in ("lively", "electric", "loud")) else (0.25 if "quiet" in text else None),
            "crowded": 0.80 if any(w in text for w in ("packed", "bustling")) else (0.30 if "quiet" in text else None),
            "romantic": 0.85 if any(w in text for w in ("romantic", "date", "candlelit")) else None,
            "social": 0.80 if any(w in text for w in ("friends", "social", "group")) else None,
            "family_friendly": 0.85 if any(w in text for w in ("family", "kids")) else None,
            "productivity": 0.85 if any(w in text for w in ("study", "wifi", "laptop", "work")) else None,
            "entertainment": 0.85 if any(w in text for w in ("music", "games", "fun")) else None,
            "outdoor": 0.85 if any(w in text for w in ("outdoor", "patio", "park", "trail")) else None,
            "scenic": 0.85 if any(w in text for w in ("scenic", "view", "sunset")) else None,
        }
        desc = editorial_summary or f"A {category[:-1] if category.endswith('s') else category} spot rated {rating or 'well'} by visitors."
        return AIPlaceClassificationOutput(description=desc[:580], **scores)
