"""Agent configuration view for the administration surface."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from src.application.ports import ModelCatalog
from src.domain.agents import AGENT_ROLES, AgentRole, AgentSettings
from src.domain.model_info import ModelMetadata


@dataclass(frozen=True, slots=True)
class AgentConfigurationView:
    """One agent's read-only administration view; never carries credentials."""

    name: str
    provider: str
    default_model: str
    models: list[ModelMetadata]


@dataclass(slots=True)
class GetAgentConfiguration:
    """Pair each configured agent with its provider's startup-discovered models."""

    resolve_settings: Callable[[AgentRole], AgentSettings]
    catalog: ModelCatalog

    async def execute(self) -> list[AgentConfigurationView]:
        views: list[AgentConfigurationView] = []
        for role in AGENT_ROLES:
            settings = self.resolve_settings(role)
            views.append(
                AgentConfigurationView(
                    name=role.value,
                    provider=settings.base_url,
                    # Startup model discovery guarantees a concrete model.
                    default_model=cast(str, settings.model),
                    models=await self.catalog.discover(settings),
                )
            )
        return views
