from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_settings_file() -> Path:
    candidates = [
        Path("/app/settings.json"),
        Path(__file__).resolve().parents[3] / "settings.json",
        Path(__file__).resolve().parents[2] / "settings.json",
        Path.cwd() / "settings.json",
        Path.cwd().parent / "settings.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return candidates[1]


class DesignColors(BaseModel):
    primary: str = "#FF3EA5"
    secondary: str = "#FFD1E8"
    surface: str = "#2B2B33"
    muted: str = "#6F7280"
    text: str = "#FFFFFF"
    background: str = "#18181D"


class DesignTokens(BaseModel):
    theme: str = "dark"
    colors: DesignColors = Field(default_factory=DesignColors)


class AppRuntimeSettings(BaseModel):
    h3_resolution: int = 8
    max_discovery_resolution: int = 10
    neighboring_cell_depth: int = 1
    geographic_cache_expiration_hours: int = 8
    concurrent_provider_requests: int = 5
    concurrent_ai_requests: int = 5
    openai_model: str = "gpt-4o-mini"
    pagination: int = 10
    polling_interval_seconds: int = 2
    presence_expiration_seconds: int = 90
    design_tokens: DesignTokens = Field(default_factory=DesignTokens)


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    use_mock_providers: bool = True

    database_url: str = Field(
        default="postgresql+asyncpg://spontaneous:spontaneous@localhost:5432/spontaneous",
        validation_alias="DATABASE_URL",
    )
    database_sync_url: str = Field(
        default="postgresql+psycopg://spontaneous:spontaneous@localhost:5432/spontaneous",
        validation_alias="DATABASE_SYNC_URL",
    )

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    google_places_api_key: str = ""
    google_places_content_persistence_allowed: bool = True
    openai_api_key: str = ""

    jwt_secret_key: str = "dev-secret-change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    settings_path: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_env_settings() -> EnvSettings:
    return EnvSettings()


@lru_cache(maxsize=1)
def get_app_settings() -> AppRuntimeSettings:
    env = get_env_settings()
    path = Path(env.settings_path) if env.settings_path else _find_settings_file()
    if path.is_file():
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return AppRuntimeSettings.model_validate(data)
    return AppRuntimeSettings()
