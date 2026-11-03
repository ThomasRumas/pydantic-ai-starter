import asyncio

import pytest
from src.application.model_info import GetModelInfo
from src.domain.agents import AgentSettings
from src.domain.errors import ModelCatalogError
from src.domain.model_info import ModelMetadata


def test_model_info_uses_detected_context() -> None:
    expected_settings = AgentSettings("key", "https://api.example/v1", "configured")

    class Catalog:
        async def find(self, settings: AgentSettings):
            assert settings == expected_settings
            return ModelMetadata("detected", 131072)

    result = asyncio.run(GetModelInfo(lambda role: expected_settings, Catalog()).execute())
    assert result.name == "detected"
    assert result.context_size == 131072


def test_model_info_propagates_catalog_failure() -> None:
    expected_settings = AgentSettings("key", "https://api.example/v1", "configured")

    class Catalog:
        async def find(self, settings: AgentSettings):
            raise ModelCatalogError("offline")

    with pytest.raises(ModelCatalogError):
        asyncio.run(GetModelInfo(lambda role: expected_settings, Catalog()).execute())
