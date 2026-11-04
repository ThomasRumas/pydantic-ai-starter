from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.responses import PlainTextResponse
from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.model_info import ModelMetadata
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from src.presentation.http.streaming.vercel import DelegationVercelAIAdapter
from starlette.testclient import TestClient


def test_chat_dispatches_with_dependency_composition(monkeypatch) -> None:
    settings = AgentSettings("key", "https://provider.example/v1", "model")
    dispatch = AsyncMock(
        return_value=PlainTextResponse("data: response\n\n", media_type="text/event-stream")
    )
    builder_calls: list[dict] = []

    class Catalog:
        async def find(self, settings: AgentSettings) -> ModelMetadata:
            return ModelMetadata("model")

    def builder(settings: AgentSettings, **kwargs):
        builder_calls.append({"settings": settings, **kwargs})
        return object()

    app = create_app(
        configuration_source=lambda: AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
    )
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)

    with TestClient(app) as client:
        response = client.post("/api/chat", content="{}")

    assert response.status_code == 200
    assert builder_calls[0]["settings"] == settings
    dispatch.assert_awaited_once()


@pytest.mark.parametrize("with_session", [False, True], ids=["no-session", "session"])
def test_chat_metrics_callback_only_with_session_id(monkeypatch, with_session: bool) -> None:
    settings = AgentSettings("key", "https://provider.example/v1", "model")
    dispatch = AsyncMock(return_value=PlainTextResponse("ok"))
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)

    class Catalog:
        async def find(self, settings: AgentSettings) -> ModelMetadata:
            return ModelMetadata("model")

    app = create_app(
        configuration_source=lambda: AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=lambda settings, **kwargs: object(),
        tracker_factory=lambda session: RunTracker(session=session),
    )
    session_id = "019ba8f9-7c1e-4f6a-9d0e-55f9d9b0f4c2"
    headers = {"x-session-id": session_id} if with_session else {}
    with TestClient(app) as client:
        response = client.post("/api/chat", content="{}", headers=headers)

    assert response.status_code == 200
    kwargs = dispatch.call_args.kwargs
    assert kwargs["sdk_version"] == 6
    assert (kwargs["on_complete"] is not None) is with_session
