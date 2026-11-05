"""Contract drive through the shared support seams: canned ports, no network, wire shapes unchanged."""

from __future__ import annotations

from unittest.mock import AsyncMock

from fastapi.responses import PlainTextResponse
from src.presentation.http.streaming.vercel import DelegationVercelAIAdapter
from starlette.testclient import TestClient

from tests.support.fakes import (
    AGENT_NAMES_BODY,
    DETECTED_MODEL,
    FixedCatalog,
    build_test_app,
    canned_catalog,
)


def test_shared_app_seam_answers_the_public_paths() -> None:
    with TestClient(build_test_app(FixedCatalog())) as client:
        agents = client.get("/api/agents")
        info = client.get("/api/model-info")
    assert agents.status_code == info.status_code == 200
    assert agents.json() == AGENT_NAMES_BODY
    assert info.json() == {
        "name": DETECTED_MODEL.name,
        "context_size": DETECTED_MODEL.context_window,
    }


def test_canned_catalog_serves_model_info_without_network() -> None:
    with TestClient(build_test_app(canned_catalog({"canned-model": 4096}), model="canned-model")) as client:
        info = client.get("/api/model-info")
    assert info.status_code == 200
    assert info.json() == {"name": "canned-model", "context_size": 4096}


def test_chat_seam_dispatches_through_the_adapter(monkeypatch) -> None:
    dispatch = AsyncMock(
        return_value=PlainTextResponse("data: response\n\n", media_type="text/event-stream")
    )
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)

    with TestClient(build_test_app(FixedCatalog())) as client:
        response = client.post("/api/chat", content="{}")
    assert response.status_code == 200
    assert response.text == "data: response\n\n"
