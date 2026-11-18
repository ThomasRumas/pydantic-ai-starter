from __future__ import annotations

from typing import Any

import httpx
from hypothesis import assume, given
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.infrastructure.model_catalog.httpx_catalog import HttpxModelCatalog
from starlette.testclient import TestClient

from tests.support.fakes import build_test_app
from tests.support.properties import provider_json


def _app(payload: object) -> TestClient:
    """Real adapter over MockTransport behind the real app factory: no network involved."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    catalog = HttpxModelCatalog(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return TestClient(build_test_app(catalog))


def _get(payload: object) -> tuple[int, dict[str, Any]]:
    with _app(payload) as client:
        response = client.get("/api/models-info")
    return response.status_code, response.json()


def test_models_info_lists_every_provider_model_in_order() -> None:
    status, body = _get(
        {
            "data": [
                {
                    "id": "agentic",
                    "aliases": ["agentic-alias"],
                    "meta": {"n_ctx": 32768},
                    "status": {"args": ["--ctx-size", "4096"]},
                    "architecture": {
                        "input_modalities": ["text"],
                        "output_modalities": ["text"],
                    },
                },
                {
                    "id": "audio",
                    "status": {"args": ["--ctx-size", "8192"]},
                    "architecture": {
                        "input_modalities": ["audio", "text"],
                        "output_modalities": ["text"],
                    },
                },
            ]
        }
    )

    assert status == 200
    assert body == {
        "models": [
            {
                "id": "agentic",
                "context_size": 32768,
                "input_modalities": ["text"],
                "output_modalities": ["text"],
            },
            {
                "id": "audio",
                "context_size": 8192,
                "input_modalities": ["audio", "text"],
                "output_modalities": ["text"],
            },
        ],
        "active_model": "configured-model",
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def test_entries_beyond_the_declared_fields_never_reach_the_wire() -> None:
    status, body = _get(
        {"data": [{"id": "agentic", "aliases": ["a", "b"], "tags": ["t"], "sidecars": ["s"]}]}
    )

    assert status == 200
    assert list(body["models"][0]) == [
        "id",
        "context_size",
        "input_modalities",
        "output_modalities",
    ]


def test_unreported_modalities_default_to_text_and_reported_ones_pass_through() -> None:
    status, body = _get(
        {
            "data": [
                {"id": "plain"},
                {
                    "id": "unknown",
                    "architecture": {"input_modalities": ["brand-new"], "output_modalities": [7]},
                },
            ]
        }
    )

    assert status == 200
    assert body["models"][0]["input_modalities"] == ["text"]
    assert body["models"][0]["output_modalities"] == ["text"]
    assert body["models"][1]["input_modalities"] == ["brand-new"]
    assert body["models"][1]["output_modalities"] == ["text"]


def test_an_undiscoverable_context_size_is_reported_as_null() -> None:
    status, body = _get({"data": [{"id": "agentic", "status": {"args": ["--host", "127.0.0.1"]}}]})

    assert status == 200
    assert body == {
        "models": [
            {
                "id": "agentic",
                "context_size": None,
                "input_modalities": ["text"],
                "output_modalities": ["text"],
            }
        ],
        "active_model": "configured-model",
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def test_empty_or_unusable_provider_payload_is_an_empty_model_list() -> None:
    for payload in ({"data": []}, {"models": []}, {}, {"data": None}, {"unexpected": 1}):
        status, body = _get(payload)
        assert (status, body) == (
            200,
            {
                "models": [],
                "active_model": "configured-model",
                "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
            },
        )


def test_active_model_names_the_configured_model_even_when_the_provider_never_lists_it() -> None:
    status, body = _get({"data": [{"id": "other-model", "meta": {"n_ctx": 4096}}]})

    assert status == 200
    assert body["active_model"] == "configured-model"
    assert [entry["id"] for entry in body["models"]] == ["other-model"]


@given(payload=provider_json())
def test_a_successful_catalog_always_names_the_configured_active_model(payload: object) -> None:
    status, body = _get(payload)
    assume(status == 200)

    assert body["active_model"] == "configured-model"


@given(payload=provider_json())
def test_unexpected_provider_payloads_never_produce_a_server_error(payload: object) -> None:
    status, _ = _get(payload)

    assert status in (200, 503)


def test_provider_failure_is_reported_as_a_catalog_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "busy"})

    catalog = HttpxModelCatalog(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    with TestClient(build_test_app(catalog)) as client:
        response = client.get("/api/models-info")

    assert response.status_code == 503
    assert response.json()["type"] == "model_catalog_unavailable"


def test_the_old_single_model_path_is_gone() -> None:
    with _app({"data": [{"id": "agentic"}]}) as client:
        missing = client.get("/api/model-info")
        present = client.get("/api/models-info")

    assert missing.status_code == 404
    assert present.status_code == 200
