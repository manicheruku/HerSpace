"""Application configuration loaded from environment variables.

Uses pydantic-settings so values are validated and typed. A single cached
``settings`` instance is exposed via :func:`get_settings`.
"""

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "HerSpace API"
    environment: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Database
    database_url: str = "sqlite:///./herspace.db"

    # CORS
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Security (consumed from Phase 2 onwards)
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 30

    # Weather (Open-Meteo)
    weather_geocoding_url: str = "https://geocoding-api.open-meteo.com/v1/search"
    weather_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_reverse_geocoding_url: str = (
        "https://api.bigdatacloud.net/data/reverse-geocode-client"
    )
    weather_cache_ttl_seconds: int = 600

    # Wardrobe AI (all open-source, local, CPU). See docs/WARDROBE_AI.md.
    wardrobe_ai_enabled: bool = True
    wardrobe_clip_model: str = "patrickjohncyh/fashion-clip"
    wardrobe_seg_model: str = "mattmdjaga/segformer_b2_clothes"
    wardrobe_torch_threads: int = 4
    # Initial scoring weights (renormalised to sum to 1). Override with e.g.
    # WARDROBE_SCORE_WEIGHTS='{"color":0.3,"visual":0.25,"style":0.2,"pattern":0.15,"occasion":0.1}'
    wardrobe_score_weights: dict[str, float] = {
        "color": 0.30,
        "visual": 0.25,
        "style": 0.20,
        "pattern": 0.15,
        "occasion": 0.10,
    }
    # Max score points the personal adjustments can add/remove (0-100 scale).
    wardrobe_preference_points: float = 5.0
    wardrobe_repetition_points: float = 15.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        """Allow CORS origins to be provided as a comma-separated string."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()


settings = get_settings()
