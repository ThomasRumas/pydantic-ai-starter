"""Application composition root."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from httpx import AsyncClient

from src.application.model_discovery import DiscoverAgentModels
from src.infrastructure.agents.orchestrator import build_orchestrator_agent
from src.infrastructure.config.settings import get_settings
from src.infrastructure.config.toml_source import load_configuration
from src.infrastructure.model_catalog.httpx_catalog import MODEL_FETCH_TIMEOUT_S, HttpxModelCatalog
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app


def get_app() -> FastAPI:
    """Read settings and configuration once, then share one httpx client and close it on shutdown.

    Model discovery runs in lifespan, before requests: one ``/models`` query per distinct
    provider, and a failure there aborts startup.
    """
    settings = get_settings()
    configuration = load_configuration(settings.config_path)
    client = AsyncClient(timeout=MODEL_FETCH_TIMEOUT_S)
    catalog = HttpxModelCatalog(client)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # One /models query per distinct provider, before any request runs; a failure aborts startup.
        discovered = await DiscoverAgentModels(configuration, catalog).execute()
        app.state.configuration = discovered.configuration
        app.state.model_catalog = discovered.catalog
        try:
            yield
        finally:
            await client.aclose()

    return create_app(
        cors_origins=settings.cors_origins,
        lifespan=lifespan,
        configuration=configuration,
        session_store=InMemorySessionMetricsStore(),
        model_catalog=catalog,
        agent_builder=build_orchestrator_agent,
        tracker_factory=lambda session: RunTracker(session=session),
        max_upload_bytes=settings.max_upload_bytes,
    )


__all__ = ["get_app"]
