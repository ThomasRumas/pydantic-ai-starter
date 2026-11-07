"""Model information use case."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.application.ports import ModelCatalog
from src.domain.agents import AgentRole, AgentSettings
from src.domain.model_info import ModelMetadata


@dataclass(slots=True)
class GetModelInfo:
    resolve_settings: Callable[[AgentRole], AgentSettings]
    catalog: ModelCatalog

    async def execute(self) -> list[ModelMetadata]:
        return await self.catalog.discover(self.resolve_settings(AgentRole.ORCHESTRATOR))
