"""Resolve application configuration without knowing its input format."""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.agents import AgentConfiguration, AgentRole, AgentSettings
from src.domain.errors import UnknownAgentError


@dataclass(frozen=True, slots=True)
class ConfigurationResolver:
    """Resolve role-specific settings from a validated configuration document."""

    configuration: AgentConfiguration

    def resolve(self, role: AgentRole | str) -> AgentSettings:
        try:
            role = AgentRole(role)
        except ValueError as exc:
            raise UnknownAgentError(f"unknown agent {role!r}") from exc
        override = self.configuration.overrides.get(role)
        if override is None:
            return self.configuration.defaults
        defaults = self.configuration.defaults
        return AgentSettings(
            api_key=override.api_key or defaults.api_key,
            base_url=override.base_url or defaults.base_url,
            model=override.model or defaults.model,
            context_window=override.context_window or defaults.context_window,
        )
