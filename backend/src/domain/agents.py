"""Agent configuration values used by the application."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class AgentRole(StrEnum):
    ORCHESTRATOR = "orchestrator"
    WEB_RESEARCH = "web_research"
    SHOPPING = "shopping"
    TRAVEL = "travel"


AGENT_ROLES = tuple(AgentRole)


@dataclass(frozen=True, slots=True)
class AgentSettings:
    """Resolved settings for one agent.

    API keys are intentionally excluded from the generated representation.
    """

    api_key: str = field(repr=False)
    base_url: str
    # None means "not configured": startup discovery selects the provider's first model.
    model: str | None = None
    # Internal fallback for providers whose model metadata reports no context window.
    context_window: int = 64_000


@dataclass(frozen=True, slots=True)
class AgentSettingsOverride:
    """Optional role-specific settings before inheritance is applied."""

    api_key: str | None = field(default=None, repr=False)
    base_url: str | None = None
    model: str | None = None
    context_window: int | None = None


@dataclass(frozen=True, slots=True)
class AgentConfiguration:
    """Shared defaults and optional role-specific settings."""

    defaults: AgentSettings
    overrides: dict[AgentRole, AgentSettingsOverride] = field(default_factory=dict)
