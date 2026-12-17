from __future__ import annotations

from app.core.config import get_app_settings, get_env_settings
from app.providers.base import AIProvider, PlacesProvider
from app.providers.google_places import GooglePlacesProvider
from app.providers.mock_data import MockAIProvider, MockPlacesProvider
from app.providers.openai_provider import OpenAIProvider


def get_places_provider() -> PlacesProvider:
    env = get_env_settings()
    if env.use_mock_providers or not env.google_places_api_key:
        return MockPlacesProvider(persistence_allowed=env.google_places_content_persistence_allowed)
    return GooglePlacesProvider(
        api_key=env.google_places_api_key,
        persistence_allowed=env.google_places_content_persistence_allowed,
    )


def get_ai_provider() -> AIProvider:
    env = get_env_settings()
    settings = get_app_settings()
    if env.use_mock_providers or not env.openai_api_key:
        return MockAIProvider()
    return OpenAIProvider(
        api_key=env.openai_api_key,
        model=settings.openai_model,
    )
