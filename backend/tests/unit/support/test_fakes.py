"""Contract drive through the shared support seams: canned ports, no network, wire shapes unchanged."""

from __future__ import annotations

from unittest.mock import AsyncMock

from fastapi.responses import PlainTextResponse
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.presentation.http.streaming.vercel import DelegationVercelAIAdapter
from starlette.testclient import TestClient

from tests.support.fakes import (
    DETECTED_MODEL,
    FixedCatalog,
    agents_body,
    build_test_app,
    canned_catalog,
)


def _models_body(active_model: str, *models: tuple[str, int | None]) -> dict[str, object]:
    return {
        "models": [
            {
                "id": model_id,
                "context_size": context_size,
                "input_modalities": ["text"],
                "output_modalities": ["text"],
            }
            for model_id, context_size in models
        ],
        "active_model": active_model,
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def test_shared_app_seam_answers_the_public_paths() -> None:
    with TestClient(build_test_app(FixedCatalog())) as client:
        agents = client.get("/api/agents")
        info = client.get("/api/models-info")
    assert agents.status_code == info.status_code == 200
    assert agents.json() == agents_body(
        "configured-model", (DETECTED_MODEL.name, DETECTED_MODEL.context_window)
    )
    assert info.json() == _models_body(
        "configured-model", (DETECTED_MODEL.name, DETECTED_MODEL.context_window)
    )


def test_canned_catalog_serves_models_info_without_network() -> None:
    with TestClient(
        build_test_app(canned_catalog({"canned-model": 4096}), model="canned-model")
    ) as client:
        info = client.get("/api/models-info")
    assert info.status_code == 200
    assert info.json() == _models_body("canned-model", ("canned-model", 4096))


def test_chat_seam_dispatches_through_the_adapter(monkeypatch) -> None:
    dispatch = AsyncMock(
        return_value=PlainTextResponse("data: response\n\n", media_type="text/event-stream")
    )
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)

    with TestClient(build_test_app(FixedCatalog())) as client:
        response = client.post("/api/chat", content="{}")
    assert response.status_code == 200
    assert response.text == "data: response\n\n"
