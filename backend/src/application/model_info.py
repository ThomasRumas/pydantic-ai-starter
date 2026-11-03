"""Model information use case and outbound port."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from src.domain.agents import AgentRole, AgentSettings
from src.domain.model_info import ModelMetadata


class ModelCatalog(Protocol):
    async def find(self, settings: AgentSettings) -> ModelMetadata: ...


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
