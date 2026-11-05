"""Settings model for values read from the process environment at startup."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings

from src.infrastructure.config.toml_source import DEFAULT_CONFIG_PATH

DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


class Settings(BaseSettings):
    """One settings model, read once: env vars carry framework settings, TOML path carries app config."""

    cors_origins: list[str] = DEFAULT_CORS_ORIGINS  # env CORS_ORIGINS, json: convention
    config_path: Path = DEFAULT_CONFIG_PATH  # env CONFIG_PATH


@lru_cache
def get_settings() -> Settings:
    return Settings()


__all__ = ["DEFAULT_CORS_ORIGINS", "Settings", "get_settings"]
