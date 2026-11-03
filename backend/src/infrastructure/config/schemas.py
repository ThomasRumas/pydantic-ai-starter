"""Pydantic schemas for the supported TOML configuration formats."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, model_validator

from src.domain.agents import (
    AGENT_ROLES,
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)


class AgentSettingsSchema(BaseModel):
    """Validated settings read from a flat or default TOML table."""

    model_config = ConfigDict(extra="forbid")

    api_key: SecretStr = Field(min_length=1)
    base_url: HttpUrl
    model: str = Field("gpt-4o-mini", min_length=1)
    context_window: int = Field(64_000, ge=1)

    def to_domain(self) -> AgentSettings:
        return AgentSettings(
            api_key=self.api_key.get_secret_value(),
            base_url=str(self.base_url),
            model=self.model,
            context_window=self.context_window,
        )


class AgentSettingsOverrideSchema(BaseModel):
    """Optional settings for one named agent."""

    model_config = ConfigDict(extra="forbid")

    api_key: SecretStr | None = Field(default=None, min_length=1)
    base_url: HttpUrl | None = None
    model: str | None = Field(default=None, min_length=1)
    context_window: int | None = Field(default=None, ge=1)

    def to_domain(self) -> AgentSettingsOverride:
        return AgentSettingsOverride(
            api_key=self.api_key.get_secret_value() if self.api_key else None,
            base_url=str(self.base_url) if self.base_url else None,
            model=self.model,
            context_window=self.context_window,
        )


class LayeredConfigurationSchema(BaseModel):
    """Validated layered configuration document."""

    model_config = ConfigDict(extra="forbid")

    defaults: AgentSettingsSchema
    agents: dict[str, AgentSettingsOverrideSchema] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_agent_names(self) -> LayeredConfigurationSchema:
        known = {role.value for role in AGENT_ROLES}
        unknown = set(self.agents) - known
        if unknown:
            raise ValueError(f"unknown agent configuration: {sorted(unknown)!r}")
        return self

    def to_domain(self) -> AgentConfiguration:
        overrides = {
            AgentRole(name): override.to_domain() for name, override in self.agents.items()
        }
        return AgentConfiguration(defaults=self.defaults.to_domain(), overrides=overrides)
