"""Model information use case."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.application.ports import ModelCatalog
from src.domain.agents import AgentRole, AgentSettings


@dataclass(frozen=True, slots=True)
class ModelInfoResult:
    name: str
    context_size: int


@dataclass(slots=True)
class GetModelInfo:
    resolve_settings: Callable[[AgentRole], AgentSettings]
    catalog: ModelCatalog

    async def execute(self) -> ModelInfoResult:
        settings = self.resolve_settings(AgentRole.ORCHESTRATOR)
        detected = await self.catalog.find(settings)
        context_size = detected.context_window or settings.context_window
        return ModelInfoResult(detected.name, context_size)
