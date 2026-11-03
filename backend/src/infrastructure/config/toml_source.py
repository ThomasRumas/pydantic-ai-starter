"""TOML configuration source and boundary conversion."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.domain.agents import AgentConfiguration
from src.domain.errors import ConfigError
from src.infrastructure.config.schemas import (
    AgentSettingsSchema,
    LayeredConfigurationSchema,
)

DEFAULT_CONFIG_PATH = Path("config.toml")


def load_configuration(path: Path | str = DEFAULT_CONFIG_PATH) -> AgentConfiguration:
    """Load a validated TOML document and convert it to domain settings."""
    config_path = Path(path)
    if not config_path.is_file():
        raise ConfigError(
            f"Config file not found at `{config_path}`. "
            "Copy `config.example.toml` to `config.toml` and set your `api_key` and `base_url`."
        )
    data: dict[str, Any] = tomllib.loads(config_path.read_text(encoding="utf-8"))
    if "defaults" in data or "agents" in data:
        return LayeredConfigurationSchema(**data).to_domain()
    return AgentConfiguration(defaults=AgentSettingsSchema(**data).to_domain())


__all__ = ["DEFAULT_CONFIG_PATH", "ConfigError", "ValidationError", "load_configuration"]
