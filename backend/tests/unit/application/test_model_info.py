import asyncio

import pytest
from src.application.model_info import GetModelInfo
from src.domain.agents import AgentRole, AgentSettings
from src.domain.errors import ModelCatalogError
from src.domain.model_info import ModelMetadata

SETTINGS = AgentSettings("key", "https://api.example/v1", "configured")
DETECTED = [ModelMetadata("first", 131072), ModelMetadata("second", None, ("image",), ("text",))]


class _Catalog:
    def __init__(
        self, models: list[ModelMetadata] | None = None, failure: Exception | None = None
    ) -> None:
        self.models = DETECTED if models is None else models
        self.failure = failure
        self.seen: list[AgentSettings] = []

    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
        if self.failure is not None:
            raise self.failure
        self.seen.append(settings)
        return self.models


def _use_case(catalog: _Catalog) -> GetModelInfo:
    return GetModelInfo(lambda role: SETTINGS, catalog)


def test_models_info_returns_the_catalog_list_unchanged() -> None:
    catalog = _Catalog()

    result = asyncio.run(_use_case(catalog).execute())

    assert result.models == DETECTED
    assert result.active_model == SETTINGS.model
    assert catalog.seen == [SETTINGS]


def test_models_info_resolves_only_the_orchestrator_role() -> None:
    roles: list[AgentRole] = []

    def resolve(role: AgentRole) -> AgentSettings:
        roles.append(role)
        return SETTINGS

    asyncio.run(GetModelInfo(resolve, _Catalog([])).execute())

    assert roles == [AgentRole.ORCHESTRATOR]


def test_models_info_passes_through_an_empty_catalog() -> None:
    result = asyncio.run(_use_case(_Catalog([])).execute())

    assert result.models == []
    assert result.active_model == SETTINGS.model


def test_models_info_propagates_catalog_failure() -> None:
    catalog = _Catalog(failure=ModelCatalogError("offline"))

    with pytest.raises(ModelCatalogError):
        asyncio.run(_use_case(catalog).execute())
