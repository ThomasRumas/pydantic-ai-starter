"""Shared backend test doubles: canned provider payloads and the app factory under test."""

from __future__ import annotations

import httpx
from fastapi import FastAPI
from src.application.ports import ModelCatalog
from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.model_info import ModelMetadata
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS
from src.infrastructure.model_catalog.httpx_catalog import HttpxModelCatalog
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app

BASE_URL = "https://provider.example/v1"
AGENT_NAMES = ("orchestrator", "web_research", "shopping", "travel")
DETECTED_MODEL = ModelMetadata("detected-model", 131072)


def agents_body(default_model: str, *models: tuple[str, int | None]) -> dict[str, object]:
    """Expected /api/agents payload: one read-only view per role over the canned catalog."""
    entries = [
        {
            "id": name,
            "context_size": context_size,
            "input_modalities": ["text"],
            "output_modalities": ["text"],
        }
        for name, context_size in models
    ]
    return {
        "agents": [
            {
                "name": name,
                "provider": BASE_URL,
                "default_model": default_model,
                "models": entries,
            }
            for name in AGENT_NAMES
        ]
    }


class FixedCatalog:
    """ModelCatalog port that answers with canned metadata, no transport involved."""

    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
        return [DETECTED_MODEL]


def canned_catalog(models: dict[str, int]) -> HttpxModelCatalog:
    """MockTransport client serving one canned /models payload; shortcut: MockTransport never
    opens a socket, so this test double needs no `aclose` bookkeeping."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"data": [{"id": name, "meta": {"n_ctx": size}} for name, size in models.items()]},
        )

    return HttpxModelCatalog(httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def build_test_app(model_catalog: ModelCatalog, model: str = "configured-model") -> FastAPI:
    """House `create_app` seam: one configuration, canned ports, no lifecycle owner."""

    settings = AgentSettings("key", BASE_URL, model, 64000)
    return create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=model_catalog,
        agent_builder=lambda settings, **kwargs: object(),
        log_stream=LogHub(),
        tracker_factory=lambda session: RunTracker(session=session),
    )
