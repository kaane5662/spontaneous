from __future__ import annotations

STANDARD_CATEGORIES: tuple[str, ...] = (
    "restaurants",
    "cafes",
    "bars",
    "nightclubs",
    "parks",
    "museums",
    "libraries",
    "bookstores",
    "landmarks",
    "shopping",
    "entertainment",
)

VIBE_ATTRIBUTES: tuple[str, ...] = (
    "cozy",
    "aesthetic",
    "upscale",
    "energy",
    "crowded",
    "romantic",
    "social",
    "family_friendly",
    "productivity",
    "entertainment",
    "outdoor",
    "scenic",
)

EXCLUDED_GOOGLE_PLACE_TYPES: tuple[str, ...] = (
    "real_estate_agency",
    "corporate_office",
    "lawyer",
    "accounting",
    "insurance_agency",
    "barber_shop",
    "hair_care",
    "dentist",
    "doctor",
    "hospital",
    "pharmacy",
    "funeral_home",
    "storage",
    "moving_company",
    "car_repair",
    "car_dealer",
    "gas_station",
    "bank",
    "atm",
    "post_office",
    "police",
    "fire_station",
    "cemetery",
    "laundry",
)

EXCLUDED_NAME_KEYWORDS: tuple[str, ...] = (
    "apartments",
    "residential",
    "condominium",
    "barber",
    "barbershop",
    "dental",
    "clinic",
    "law office",
    "insurance",
    "accounting",
    "realty",
    "self storage",
)

GEOLOCATION_STATUSES: tuple[str, ...] = (
    "pending",
    "processing",
    "completed",
    "partial",
    "failed",
)

TERMINAL_JOB_STATUSES: tuple[str, ...] = ("completed", "partial", "failed")
