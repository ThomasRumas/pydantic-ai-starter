"""Contract of the logs WebSocket: history first, then live entries, strict wire shape."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from src.domain.agents import AgentConfiguration, AgentSettings
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from starlette.testclient import TestClient

from tests.support.fakes import FixedCatalog


def build_app(hub: LogHub) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        hub.bind_loop(asyncio.get_running_loop())
        yield

    return create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(AgentSettings("key", "https://p/v1", "m")),
        lifespan=lifespan,
        session_store=InMemorySessionMetricsStore(),
        model_catalog=FixedCatalog(),
        agent_builder=lambda settings, **kwargs: object(),
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=hub,
    )


def log(hub: LogHub, message: str, level: int = logging.INFO) -> None:
    hub.handle(logging.LogRecord("src.test", level, __file__, 1, message, None, None))


def test_logs_socket_replays_history_then_streams_live_entries() -> None:
    hub = LogHub()
    log(hub, "crawl.page_fetched url=https://a status=200")
    with TestClient(build_app(hub)) as client, client.websocket_connect("/api/logs/ws") as socket:
        replayed = socket.receive_json()
        log(hub, "shopping.merchant_issue merchant=Amazon.fr", logging.WARNING)
        live = socket.receive_json()
    assert replayed["message"] == "crawl.page_fetched url=https://a status=200"
    assert set(replayed) == {
        "seq",
        "timestamp",
        "level",
        "logger",
        "message",
        "session_id",
        "agent",
    }
    assert (replayed["level"], replayed["logger"]) == ("info", "src.test")
    assert (live["level"], live["seq"]) == ("warning", replayed["seq"] + 1)


def test_a_closed_socket_releases_its_subscription() -> None:
    hub = LogHub()
    with TestClient(build_app(hub)) as client:
        with client.websocket_connect("/api/logs/ws"):
            pass
        for _ in range(100):  # the server task unwinds after the client has gone
            if not hub._subscribers:
                break
            time.sleep(0.01)
    assert hub._subscribers == set()
