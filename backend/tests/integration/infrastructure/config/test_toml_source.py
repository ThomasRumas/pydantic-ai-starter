from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError
from src.application.configuration import ConfigurationResolver
from src.domain.agents import AgentRole
from src.infrastructure.config.schemas import (
    AgentSettingsSchema,
    LayeredConfigurationSchema,
)
from src.infrastructure.config.toml_source import ConfigError, load_configuration

VALID_URL = "https://api.openai.com/v1"


def test_loads_flat_configuration(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        f'api_key = "secret"\nbase_url = "{VALID_URL}"\nmodel = "model"\n',
        encoding="utf-8",
    )

    config = load_configuration(path)

    assert config.defaults.model == "model"
    resolver = ConfigurationResolver(config)
    assert resolver.resolve(AgentRole.ORCHESTRATOR).model == "model"
    assert (
        repr(config.defaults)
        == "AgentSettings(base_url='https://api.openai.com/v1', model='model', context_window=64000)"
    )


def test_loads_layered_configuration_and_applies_overrides(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        "[defaults]\n"
        'api_key = "shared"\n'
        f'base_url = "{VALID_URL}"\n'
        'model = "shared"\n'
        "[agents.web_research]\n"
        'model = "search"\n',
        encoding="utf-8",
    )

    config = load_configuration(path)

    resolver = ConfigurationResolver(config)
    assert resolver.resolve(AgentRole.WEB_RESEARCH).model == "search"
    assert resolver.resolve(AgentRole.WEB_RESEARCH).context_window == 64_000
    assert resolver.resolve(AgentRole.SHOPPING).model == "shared"


def test_rejects_unknown_agent_or_configuration_key() -> None:
    with pytest.raises(ValidationError):
        LayeredConfigurationSchema(
            defaults={"api_key": "secret", "base_url": VALID_URL},
            agents={"unknown": {"model": "model"}},
        )
    with pytest.raises(ValidationError):
        AgentSettingsSchema.model_validate(
            {"api_key": "secret", "base_url": VALID_URL, "unexpected": "value"}
        )
    # context_window is no longer configurable: model metadata decides it
    with pytest.raises(ValidationError):
        AgentSettingsSchema.model_validate(
            {"api_key": "secret", "base_url": VALID_URL, "context_window": 4096}
        )


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_configuration(tmp_path / "missing.toml")


def test_invalid_toml_raises(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("not valid =", encoding="utf-8")

    with pytest.raises(tomllib.TOMLDecodeError):
        load_configuration(path)


def test_model_field_is_optional(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(f'[defaults]\napi_key = "secret"\nbase_url = "{VALID_URL}"\n', encoding="utf-8")

    config = load_configuration(path)

    assert config.defaults.model is None
    assert ConfigurationResolver(config).resolve(AgentRole.ORCHESTRATOR).model is None


def test_example_config_is_valid() -> None:
    config = load_configuration(Path(__file__).resolve().parents[4] / "config.example.toml")
    # the example omits `model`: startup discovery selects the provider's first model
    assert config.defaults.model is None
