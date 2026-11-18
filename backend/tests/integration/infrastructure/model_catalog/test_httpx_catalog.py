from __future__ import annotations

import asyncio
from collections.abc import Callable

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.domain.agents import AgentSettings
from src.domain.errors import ModelCatalogError
from src.domain.model_info import ModelMetadata
from src.infrastructure.model_catalog.httpx_catalog import HttpxModelCatalog

from tests.support.properties import provider_json

TEXT = ("text",)
SETTINGS = AgentSettings("secret", "https://provider.example/v1", "configured")


def _run(
    response_for: Callable[[httpx.Request], httpx.Response],
    requests: list[httpx.Request],
    settings: AgentSettings = SETTINGS,
) -> list[ModelMetadata]:
    """Drive the real adapter over MockTransport: no socket, every request recorded."""

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response_for(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        return asyncio.run(HttpxModelCatalog(client).discover(settings))
    finally:
        asyncio.run(client.aclose())


def _json(payload: object) -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: httpx.Response(200, json=payload)


def _models(payload: object, settings: AgentSettings = SETTINGS) -> list[ModelMetadata]:
    return _run(_json(payload), [], settings)


def test_request_is_the_models_endpoint_bearing_only_the_api_key() -> None:
    requests: list[httpx.Request] = []
    _run(_json({"data": [{"id": "agentic"}]}), requests)

    request = requests[0]
    assert str(request.url) == "https://provider.example/v1/models"
    assert request.url.query == b""
    assert request.content == b""
    assert request.headers["authorization"] == "Bearer secret"
    assert "secret" not in str(request.url)


def test_n_ctx_wins_over_the_ctx_size_flag() -> None:
    models = _models(
        {
            "data": [
                {
                    "id": "agentic",
                    "meta": {"n_ctx": 4096},
                    "status": {"args": ["--ctx-size", "32768"]},
                }
            ]
        }
    )
    assert models[0].context_window == 4096


@given(n_ctx=st.integers(1, 10_000_000), flag=st.integers(1, 10_000_000))
def test_meta_n_ctx_always_wins_when_it_is_positive(n_ctx: int, flag: int) -> None:
    models = _models(
        {
            "data": [
                {
                    "id": "agentic",
                    "meta": {"n_ctx": n_ctx},
                    "status": {"args": ["--ctx-size", str(flag)]},
                }
            ]
        }
    )
    assert models[0].context_window == n_ctx


def test_ctx_size_is_scraped_from_a_token_list() -> None:
    models = _models(
        {
            "data": [
                {"id": "audio", "status": {"args": ["--host", "127.0.0.1", "--ctx-size", "32768"]}}
            ]
        }
    )
    assert models[0].context_window == 32768


def test_ctx_size_is_scraped_from_a_single_string() -> None:
    models = _models(
        {"data": [{"id": "audio", "status": {"args": "--host 127.0.0.1 --ctx-size=8192"}}]}
    )
    assert models[0].context_window == 8192


@pytest.mark.parametrize(
    "status",
    [
        {"args": ["--ctx-size", "0"]},
        {"args": ["--ctx-size", "abc"]},
        {"args": ["--host", "127.0.0.1"]},
        {"args": None},
        {"args": ["--ctx-size"]},
        {},
    ],
    ids=["zero", "non-numeric", "absent-flag", "null-args", "dangling-flag", "no-status"],
)
def test_unusable_context_reporting_is_absent(status: object) -> None:
    models = _models({"data": [{"id": "audio", "status": status}]})
    assert models[0].context_window is None


def test_non_positive_n_ctx_falls_through_to_the_flag() -> None:
    models = _models(
        {
            "data": [
                {"id": "audio", "meta": {"n_ctx": 0}, "status": {"args": ["--ctx-size", "8192"]}}
            ]
        }
    )
    assert models[0].context_window == 8192


def test_modalities_come_from_the_provider_architecture() -> None:
    models = _models(
        {
            "data": [
                {
                    "id": "vision",
                    "architecture": {
                        "input_modalities": ["text", "image"],
                        "output_modalities": ["text"],
                    },
                }
            ]
        }
    )
    assert models[0].input_modalities == ("text", "image")
    assert models[0].output_modalities == ("text",)


@pytest.mark.parametrize(
    "entry",
    [
        {"id": "agentic"},
        {"id": "agentic", "architecture": None},
        {"id": "agentic", "architecture": {}},
        {"id": "agentic", "architecture": {"input_modalities": [], "output_modalities": []}},
        {
            "id": "agentic",
            "architecture": {"input_modalities": [5, None], "output_modalities": [True]},
        },
    ],
    ids=["absent", "null", "empty-object", "empty-lists", "non-strings"],
)
def test_missing_or_unusable_modalities_default_to_text(entry: dict[str, object]) -> None:
    models = _models({"data": [entry]})
    assert models[0].input_modalities == TEXT
    assert models[0].output_modalities == TEXT


def test_non_string_modalities_are_dropped_from_an_otherwise_valid_list() -> None:
    models = _models(
        {
            "data": [
                {
                    "id": "agentic",
                    "architecture": {
                        "input_modalities": ["text", 5, None],
                        "output_modalities": ["audio"],
                    },
                }
            ]
        }
    )
    assert models[0].input_modalities == ("text",)
    assert models[0].output_modalities == ("audio",)


def test_one_reported_modality_field_keeps_the_other_defaulted() -> None:
    models = _models({"data": [{"id": "agentic", "architecture": {"input_modalities": ["audio"]}}]})

    assert models[0].input_modalities == ("audio",)
    assert models[0].output_modalities == TEXT


def test_unknown_modality_values_pass_through_unvalidated() -> None:
    models = _models(
        {
            "data": [
                {
                    "id": "weird",
                    "architecture": {
                        "input_modalities": ["audio", "image", "brand-new"],
                        "output_modalities": ["code"],
                    },
                }
            ]
        }
    )
    assert models[0].input_modalities == ("audio", "image", "brand-new")
    assert models[0].output_modalities == ("code",)


def test_entries_without_a_usable_id_are_skipped() -> None:
    models = _models(
        {
            "data": [
                {"aliases": ["no-id"]},
                {"id": None},
                {"id": ""},
                {"id": 42},
                "not-an-object",
                {"id": "agentic"},
            ]
        }
    )
    assert [model.name for model in models] == ["agentic"]


@pytest.mark.parametrize(
    "payload",
    [
        {"data": []},
        {"models": []},
        {},
        {"data": None},
        {"models": None},
        {"unexpected": "shape"},
        [1, 2, 3],
        "list",
    ],
    ids=[
        "empty-data",
        "empty-models",
        "empty-object",
        "null-data",
        "null-models",
        "unexpected",
        "array-payload",
        "string-payload",
    ],
)
def test_payload_without_usable_models_is_empty(payload: object) -> None:
    assert _models(payload) == []


def test_json_null_body_is_an_empty_model_list() -> None:
    assert _run(lambda request: httpx.Response(200, content=b"null"), []) == []


@pytest.mark.parametrize("status", [401, 503], ids=["client-error", "server-error"])
def test_provider_error_status_is_a_catalog_failure(status: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": "busy"})

    with pytest.raises(ModelCatalogError):
        _run(handler, [])


def test_provider_connect_failure_is_a_catalog_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    with pytest.raises(ModelCatalogError):
        _run(handler, [])


def test_non_json_success_body_is_a_catalog_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>gateway</html>")

    with pytest.raises(ModelCatalogError):
        _run(handler, [])


@given(payload=provider_json())
def test_any_provider_payload_is_a_list_or_a_catalog_failure(payload: object) -> None:
    try:
        models = _models(payload)
    except ModelCatalogError:
        return
    assert isinstance(models, list)
    for model in models:
        assert isinstance(model.name, str) and model.name
        assert model.context_window is None or model.context_window > 0
        assert model.input_modalities and all(isinstance(m, str) for m in model.input_modalities)
        assert model.output_modalities and all(isinstance(m, str) for m in model.output_modalities)
