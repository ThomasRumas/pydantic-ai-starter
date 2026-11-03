from __future__ import annotations

import asyncio

import httpx
import pytest
from src.domain.agents import AgentSettings
from src.domain.errors import ModelNotFoundError
from src.infrastructure.model_catalog.httpx_catalog import HttpxModelCatalog


def _settings() -> AgentSettings:
    return AgentSettings("secret", "https://provider.example/v1", "configured")


def test_catalog_matches_alias_and_context_fallback() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": "real-model", "aliases": ["configured"], "max_context_length": 8192}
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        result = asyncio.run(HttpxModelCatalog(client).find(_settings()))
    finally:
        asyncio.run(client.aclose())
    assert result.name == "real-model"
    assert result.context_window == 8192
    assert requests[0].url == "https://provider.example/v1/models"
    assert requests[0].headers["authorization"] == "Bearer secret"


def test_catalog_rejects_missing_model() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"data": []}))
    )
    try:
        with pytest.raises(ModelNotFoundError):
            asyncio.run(HttpxModelCatalog(client).find(_settings()))
    finally:
        asyncio.run(client.aclose())
