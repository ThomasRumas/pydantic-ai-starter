"""Model information use case."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.application.ports import ModelCatalog
from src.domain.agents import AgentRole, AgentSettings
from src.domain.model_info import ModelMetadata


@dataclass(frozen=True, slots=True)
class ModelCatalogInfo:
    models: list[ModelMetadata]
    active_model: str


@dataclass(slots=True)
class GetModelInfo:
    resolve_settings: Callable[[AgentRole], AgentSettings]
    catalog: ModelCatalog

    async def execute(self) -> ModelCatalogInfo:
        settings = self.resolve_settings(AgentRole.ORCHESTRATOR)
        return ModelCatalogInfo(
            models=await self.catalog.discover(settings),
            active_model=settings.model,
        )
