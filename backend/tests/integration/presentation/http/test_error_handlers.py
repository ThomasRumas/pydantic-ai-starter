from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from hypothesis import given
from hypothesis import strategies as st
from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.errors import (
    ConfigError,
    DomainError,
    FileTooLargeError,
    InvalidModelSelectionError,
    ModelCatalogError,
    UnknownAgentError,
)
from src.domain.model_info import ModelMetadata
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from src.presentation.http.errors import ErrorPayload
from starlette.testclient import TestClient

DOMAIN_ERRORS = (
    ModelCatalogError,
    UnknownAgentError,
    ConfigError,
    FileTooLargeError,
    InvalidModelSelectionError,
)
EXPECTED: dict[type[DomainError], tuple[int, str, str]] = {
    ModelCatalogError: (503, "model_catalog_unavailable", "Model catalog unavailable"),
    UnknownAgentError: (400, "unknown_agent", "Unknown agent"),
    ConfigError: (500, "configuration_unavailable", "Configuration unavailable"),
    FileTooLargeError: (413, "file_too_large", "File too large"),
    InvalidModelSelectionError: (400, "invalid_model_selection", "Invalid model selection"),
}


def _app(
    *,
    catalog_failure: BaseException | None = None,
) -> FastAPI:
    settings = AgentSettings("key", "https://api.example/v1", "model")

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            if catalog_failure is not None:
                raise catalog_failure
            return [ModelMetadata("model")]

    def builder(settings: AgentSettings, **kwargs: Any) -> object:
        return object()

    return create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )


def _probe_app() -> FastAPI:
    # No production route declares a client-validated parameter, so the registered
    # RequestValidationError handler is driven through this local route.
    app = _app()

    @app.get("/probe-echo")
    def probe_echo(depth: int) -> None:
        return None

    return app


def _body(error_type: type[DomainError], detail: str) -> dict[str, Any]:
    status, problem_type, title = EXPECTED[error_type]
    return {"type": problem_type, "title": title, "status": status, "detail": detail, "errors": []}


def test_domain_errors_share_a_base_and_are_not_framework_errors() -> None:
    for error_type in DOMAIN_ERRORS:
        assert issubclass(error_type, DomainError)
        assert not issubclass(error_type, HTTPException)


def test_every_domain_error_is_handled_exactly_once() -> None:
    app = _app()
    registered = [key for key in app.exception_handlers if isinstance(key, type)]
    assert {key for key in registered if issubclass(key, DomainError)} == set(DOMAIN_ERRORS)
    assert len({app.exception_handlers[key] for key in DOMAIN_ERRORS}) == len(DOMAIN_ERRORS)
    assert RequestValidationError in app.exception_handlers


@pytest.mark.parametrize("error_type", DOMAIN_ERRORS, ids=lambda error: error.__name__)
def test_domain_error_maps_to_its_declared_status(error_type: type[DomainError]) -> None:
    app = _app(catalog_failure=error_type("provider down"))
    with TestClient(app) as client:
        response = client.get("/api/models-info")
    assert response.status_code == EXPECTED[error_type][0]
    assert response.json() == _body(error_type, "provider down")


def test_catalog_failure_is_503_payload_not_a_bare_500() -> None:
    app = _app(catalog_failure=ModelCatalogError("provider is offline"))
    with TestClient(app) as client:
        response = client.get("/api/models-info")
    assert response.status_code == 503
    payload = ErrorPayload.model_validate(response.json())
    assert payload.status == 503
    assert payload.detail == "provider is offline"


def test_deleted_not_found_failure_is_gone_from_the_error_layers() -> None:
    import src.domain.errors as domain_errors
    import src.presentation.http.errors as http_errors

    assert not hasattr(domain_errors, "ModelNotFoundError")
    assert not hasattr(http_errors, "handle_model_not_found")


def test_validation_failure_is_422_and_not_500() -> None:
    with TestClient(_probe_app()) as client:
        response = client.get("/probe-echo", params={"depth": "deep"})
    assert response.status_code == 422
    body = response.json()
    assert body["type"] == "request_invalid"
    assert body["status"] == 422
    assert [sorted(entry) for entry in body["errors"]] == [["loc", "msg", "type"]]


@given(message=st.text(max_size=100))
def test_untrusted_catalog_message_never_leaks_past_detail(message: str) -> None:
    app = _app(catalog_failure=ModelCatalogError(message))
    with TestClient(app) as client:
        response = client.get("/api/models-info")
    assert response.status_code == 503
    assert response.json() == _body(ModelCatalogError, message)


@given(message=st.text(max_size=100))
def test_untrusted_unknown_agent_message_stays_in_payload(message: str) -> None:
    app = _app(catalog_failure=UnknownAgentError(message))
    with TestClient(app) as client:
        response = client.get("/api/models-info")
    assert response.status_code == 400
    assert response.json() == _body(UnknownAgentError, message)


@given(value=st.text(max_size=50).map(lambda text: f"probe-{text}"))
def test_untrusted_request_value_never_reaches_500(value: str) -> None:
    with TestClient(_probe_app()) as client:
        response = client.get("/probe-echo", params={"depth": value})
    assert response.status_code == 422
    assert ErrorPayload.model_validate(response.json()).status == 422
    assert [sorted(entry) for entry in response.json()["errors"]] == [["loc", "msg", "type"]]
