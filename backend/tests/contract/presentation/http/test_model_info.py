from __future__ import annotations

from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.model_info import ModelMetadata
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app


class Catalog:
    async def find(self, settings: AgentSettings) -> ModelMetadata:
        return ModelMetadata("detected-model", 131072)


def _app(catalog: Catalog):
    settings = AgentSettings("key", "https://provider.example/v1", "configured-model", 64000)
    return create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=catalog,
        agent_builder=lambda settings, **kwargs: object(),
        tracker_factory=lambda session: RunTracker(session=session),
    )


def test_model_info_returns_detected_metadata() -> None:
    from starlette.testclient import TestClient

    with TestClient(_app(Catalog())) as client:
        response = client.get("/api/model-info")
    assert response.status_code == 200
    assert response.json() == {"name": "detected-model", "context_size": 131072}
