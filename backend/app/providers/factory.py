from __future__ import annotations

from functools import partial
from typing import Optional

from app.core.config import get_app_settings, get_env_settings
from app.providers.base import ClassifyPlaceFn, ParseQueryFn, PlacesSearchFn
from app.providers.google_places import google_nearby_search
from app.providers.mock_data import mock_classify_place, mock_nearby_search, mock_parse_natural_query
from app.providers.openai_provider import openai_classify_place, openai_parse_natural_query
from app.schemas.place import AIPlaceClassificationOutput, AIQueryStructuredOutput


def get_places_provider_key() -> str:
    env = get_env_settings()
    if env.use_mock_providers or not env.google_places_api_key:
        return "mock_google_places"
    return "google_places"


def get_places_search_fn() -> PlacesSearchFn:
    env = get_env_settings()
    if env.use_mock_providers or not env.google_places_api_key:
        return partial(
            mock_nearby_search,
            persistence_allowed=env.google_places_content_persistence_allowed,
        )
    return partial(
        google_nearby_search,
        api_key=env.google_places_api_key,
        persistence_allowed=env.google_places_content_persistence_allowed,
    )


def get_parse_query_fn() -> ParseQueryFn:
    env = get_env_settings()
    settings = get_app_settings()
    if env.use_mock_providers or not env.openai_api_key:
        return mock_parse_natural_query
    return partial(
        openai_parse_natural_query,
        api_key=env.openai_api_key,
        model=settings.openai_model,
    )


def get_classify_place_fn() -> ClassifyPlaceFn:
    env = get_env_settings()
    settings = get_app_settings()
    if env.use_mock_providers or not env.openai_api_key:
        return mock_classify_place
    return partial(
        openai_classify_place,
        api_key=env.openai_api_key,
        model=settings.openai_model,
    )


def parse_natural_query(query: str) -> AIQueryStructuredOutput:
    return get_parse_query_fn()(query)


def classify_place(
    name: str,
    category: str,
    editorial_summary: Optional[str],
    reviews: list[str],
    price_level: Optional[int],
    rating: Optional[float],
) -> AIPlaceClassificationOutput:
    return get_classify_place_fn()(
        name,
        category,
        editorial_summary,
        reviews,
        price_level,
        rating,
    )
