"""Application composition root."""

from src.infrastructure.agents.orchestrator import build_orchestrator_agent
from src.infrastructure.config.toml_source import load_configuration
from src.infrastructure.model_catalog.httpx_catalog import HttpxModelCatalog
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app

app = create_app(
    configuration_source=load_configuration,
    session_store=InMemorySessionMetricsStore(),
    model_catalog=HttpxModelCatalog(),
    agent_builder=build_orchestrator_agent,
    tracker_factory=lambda session: RunTracker(session=session),
)

__all__ = ["app"]
