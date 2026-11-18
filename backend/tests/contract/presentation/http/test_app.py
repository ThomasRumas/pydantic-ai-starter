from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from pydantic_settings import SettingsError
from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.model_info import ModelMetadata
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS, get_settings
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from starlette.testclient import TestClient


def _app(*, cors_origins: list[str] = DEFAULT_CORS_ORIGINS):
    settings = AgentSettings("key", "https://api.example/v1", "model")

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata("model")]

    def builder(settings: AgentSettings, **kwargs: Any) -> object:
        return object()

    return create_app(
        cors_origins=cors_origins,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )


EXPECTED_PATHS = {"/api/agents", "/api/chat", "/api/models-info", "/health"}


def test_app_exposes_public_routes() -> None:
    paths = _app().openapi()["paths"]
    assert set(paths) == EXPECTED_PATHS
    assert "get" in paths["/api/agents"]
    assert "post" in paths["/api/chat"]
    assert "get" in paths["/api/models-info"]
    assert "get" in paths["/health"]


def test_health_reports_ok_without_authentication() -> None:
    with TestClient(_app()) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@given(
    prefix=st.sampled_from(["", "/api", "/api/api", "/api//api"]),
    resource=st.sampled_from(("/agents", "/chat", "/models-info")),
)
def test_openapi_mounts_paths_exactly_once(prefix: str, resource: str) -> None:
    path = f"{prefix}{resource}"
    assert (path in _app().openapi()["paths"]) == (path in EXPECTED_PATHS)


def test_app_is_fastapi() -> None:
    assert isinstance(_app(), FastAPI)


def test_agents_returns_read_only_agent_views() -> None:
    with TestClient(_app()) as client:
        first = client.get("/api/agents")
        again = client.get("/api/agents")
    assert first.status_code == 200
    assert first.json() == again.json()
    body = first.json()
    assert [agent["name"] for agent in body["agents"]] == [
        "orchestrator",
        "web_research",
        "shopping",
        "travel",
    ]
    assert all(
        agent["provider"] == "https://api.example/v1" and agent["default_model"] == "model"
        for agent in body["agents"]
    )
    assert "key" not in first.text


def test_agents_rejects_non_get_methods() -> None:
    with TestClient(_app()) as client:
        response = client.post("/api/agents")
    assert response.status_code == 405


def test_cors_defaults_to_local_origins(monkeypatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    get_settings.cache_clear()
    try:
        assert get_settings().cors_origins == DEFAULT_CORS_ORIGINS
    finally:
        get_settings.cache_clear()


def test_cors_rejects_malformed_origins(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://frontend.example")
    get_settings.cache_clear()
    try:
        with pytest.raises((SettingsError, ValidationError)):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_cors_allows_configured_origin() -> None:
    app = _app(cors_origins=["https://frontend.example"])
    with TestClient(app) as client:
        response = client.options(
            "/api/agents",
            headers={
                "Origin": "https://frontend.example",
                "Access-Control-Request-Method": "GET",
            },
        )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://frontend.example"
