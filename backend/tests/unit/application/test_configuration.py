import pytest
from src.application.configuration import ConfigurationResolver
from src.domain.agents import (
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)
from src.domain.errors import UnknownAgentError


def test_configuration_resolver_accepts_role_strings() -> None:
    settings = AgentSettings("key", "https://api.example/v1", "model")
    assert ConfigurationResolver(AgentConfiguration(settings)).resolve("orchestrator") == settings


def test_configuration_resolver_rejects_unknown_role() -> None:
    settings = AgentSettings("key", "https://api.example/v1", "model")
    with pytest.raises(UnknownAgentError):
        ConfigurationResolver(AgentConfiguration(settings)).resolve("unknown")


def test_configuration_resolver_applies_partial_override() -> None:
    settings = AgentSettings("key", "https://api.example/v1", "model", 100)
    configuration = AgentConfiguration(
        settings,
        {AgentRole.WEB_RESEARCH: AgentSettingsOverride(model="search", context_window=200)},
    )
    resolved = ConfigurationResolver(configuration).resolve(AgentRole.WEB_RESEARCH)
    assert resolved.api_key == "key"
    assert resolved.base_url == "https://api.example/v1"
    assert resolved.model == "search"
    assert resolved.context_window == 200
