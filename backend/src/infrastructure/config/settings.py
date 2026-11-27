"""Settings model for values read from the process environment at startup."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode

from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.infrastructure.config.toml_source import DEFAULT_CONFIG_PATH

DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


class Settings(BaseSettings):
    """One settings model, read once: env vars carry framework settings, TOML path carries app config."""

    # NoDecode keeps the raw string: pydantic-settings drops any env value that json-decodes to
    # `null`, so `CORS_ORIGINS=null` would silently fall back to the dev origins instead of failing.
    cors_origins: Annotated[list[str], NoDecode] = (
        DEFAULT_CORS_ORIGINS  # env CORS_ORIGINS, json array
    )
    config_path: Path = DEFAULT_CONFIG_PATH  # env CONFIG_PATH
    static_dir: Path | None = None  # env STATIC_DIR, the built frontend to serve at /
    max_upload_bytes: Annotated[int, Field(ge=1)] = MAX_UPLOAD_BYTES_DEFAULT  # env MAX_UPLOAD_BYTES
    searxng_url: str = "http://127.0.0.1:10000"  # env SEARXNG_URL
    trvl_url: str = "http://127.0.0.1:10001/mcp"  # env TRVL_URL
    trvl_token: SecretStr = SecretStr("local-dev-token")  # env TRVL_TOKEN, same as compose.yml
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"  # env LOG_LEVEL

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        # NoDecode also bypasses the upstream `json:` prefix, so honour it here.
        raw = value.removeprefix("json:")
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            raise ValueError("CORS_ORIGINS must be a JSON array of strings")
        return parsed


@lru_cache
def get_settings() -> Settings:
    return Settings()


__all__ = ["DEFAULT_CORS_ORIGINS", "Settings", "get_settings"]
