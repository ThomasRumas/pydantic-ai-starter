"""Settings model for values read from the process environment at startup."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsError

from src.infrastructure.config.toml_source import DEFAULT_CONFIG_PATH

DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


class Settings(BaseSettings):
    """One settings model, read once: env vars carry framework settings, TOML path carries app config."""

    cors_origins: list[str] = DEFAULT_CORS_ORIGINS  # env CORS_ORIGINS, json: convention
    # shortcut: config_path is documented but nothing consumes it yet, 037 wires it into bootstrap
    config_path: Path = DEFAULT_CONFIG_PATH  # env CONFIG_PATH


@lru_cache
def get_settings() -> Settings:
    # shortcut: an unusable env value (bad JSON, non-string items) falls back to declared defaults
    # instead of crashing app startup; 037 owns reporting the rejected value at startup.
    try:
        return Settings()
    except (SettingsError, ValidationError):
        # model_construct: field defaults only, so the rejected env value is not parsed again.
        return Settings.model_construct(cors_origins=DEFAULT_CORS_ORIGINS)


__all__ = ["DEFAULT_CORS_ORIGINS", "Settings", "get_settings"]
