"""Application composition root."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from ddgs import DDGS
from fastapi import FastAPI
from httpx import AsyncClient

from src.application.model_discovery import DiscoverAgentModels
from src.domain.agents import AgentSettings
from src.infrastructure.agents.orchestrator import build_orchestrator_agent
from src.infrastructure.config.settings import get_settings
from src.infrastructure.config.toml_source import load_configuration
from src.infrastructure.crawling.crawl4ai_reader import Crawl4AIPageReader
from src.infrastructure.crawling.duckduckgo import DuckDuckGoSearch
from src.infrastructure.crawling.merchants import MERCHANTS
from src.infrastructure.crawling.searxng import SearxngSearch
from src.infrastructure.model_catalog.httpx_catalog import MODEL_FETCH_TIMEOUT_S, HttpxModelCatalog
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.logging_config import configure_logging
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app

logger = logging.getLogger(__name__)


def get_app() -> FastAPI:
    """Read settings and configuration once, then share one httpx client and close it on shutdown.

    Model discovery runs in lifespan, before requests: one ``/models`` query per distinct
    provider, and a failure there aborts startup.
    """
    env = get_settings()
    log_hub = LogHub()
    configure_logging(env.log_level, log_hub)
    configuration = load_configuration(env.config_path)
    client = AsyncClient(timeout=MODEL_FETCH_TIMEOUT_S)
    catalog = HttpxModelCatalog(client)
    reader = Crawl4AIPageReader()
    # shortcut: DDGS keeps no connection of its own (its search thread pool is process-wide), so
    # nothing extra is closed in lifespan; add a close if ddgs ever holds a client.
    research_search = DuckDuckGoSearch(DDGS())
    shopping_search = SearxngSearch(client, env.searxng_url)

    def build_agent(settings: AgentSettings, **kwargs: Any) -> object:  # noqa: ANN401
        return build_orchestrator_agent(
            settings,
            research_search=research_search,
            shopping_search=shopping_search,
            reader=reader,
            merchants=MERCHANTS,
            trvl_url=env.trvl_url,
            trvl_token=env.trvl_token.get_secret_value(),
            **kwargs,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        log_hub.bind_loop(asyncio.get_running_loop())
        # One /models query per distinct provider, before any request runs; a failure aborts startup.
        discovered = await DiscoverAgentModels(configuration, catalog).execute()
        app.state.configuration = discovered.configuration
        app.state.model_catalog = discovered.catalog
        logger.info(
            "app.started searxng_url=%s trvl_url=%s log_level=%s",
            env.searxng_url,
            env.trvl_url,
            env.log_level,
        )
        try:
            yield
        finally:
            await reader.aclose()
            await client.aclose()
            logger.info("app.stopped")

    return create_app(
        cors_origins=env.cors_origins,
        lifespan=lifespan,
        configuration=configuration,
        session_store=InMemorySessionMetricsStore(),
        model_catalog=catalog,
        agent_builder=build_agent,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=log_hub,
        max_upload_bytes=env.max_upload_bytes,
        static_dir=env.static_dir,
    )


__all__ = ["get_app"]
