from src.domain.agents import (
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)


def test_agent_settings_repr_does_not_include_secret() -> None:
    settings = AgentSettings("secret", "https://api.example/v1", "model")
    assert "secret" not in repr(settings)


def test_agent_configuration_resolves_override_or_defaults() -> None:
    defaults = AgentSettings("key", "https://api.example/v1", "default")
    override = AgentSettingsOverride(model="special")
    configuration = AgentConfiguration(defaults, {AgentRole.WEB_RESEARCH: override})
    assert configuration.overrides[AgentRole.WEB_RESEARCH] == override
    assert configuration.defaults == defaults
