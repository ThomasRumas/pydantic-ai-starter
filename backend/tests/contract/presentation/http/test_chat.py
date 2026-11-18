from __future__ import annotations

import base64
import json
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st
from pydantic_ai import Agent
from src.domain.agents import AgentConfiguration, AgentRole, AgentSettings, AgentSettingsOverride
from src.domain.model_info import ModelMetadata
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from src.presentation.http.streaming.vercel import DelegationVercelAIAdapter
from starlette.testclient import TestClient


def test_chat_dispatches_with_dependency_composition(monkeypatch) -> None:
    settings = AgentSettings("key", "https://provider.example/v1", "model")
    dispatch = AsyncMock(
        return_value=PlainTextResponse("data: response\n\n", media_type="text/event-stream")
    )
    builder_calls: list[dict] = []

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata("model")]

    def builder(settings: AgentSettings, **kwargs):
        builder_calls.append({"settings": settings, **kwargs})
        return object()

    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content="{}")

    assert response.status_code == 200
    assert builder_calls[0]["settings"] == settings
    dispatch.assert_awaited_once()


@pytest.mark.parametrize("with_session", [False, True], ids=["no-session", "session"])
def test_chat_metrics_callback_only_with_session_id(monkeypatch, with_session: bool) -> None:
    settings = AgentSettings("key", "https://provider.example/v1", "model")
    dispatch = AsyncMock(return_value=PlainTextResponse("ok"))
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata("model")]

    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=lambda settings, **kwargs: object(),
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )
    session_id = "019ba8f9-7c1e-4f6a-9d0e-55f9d9b0f4c2"
    headers = {"x-session-id": session_id} if with_session else {}
    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content="{}", headers=headers)

    assert response.status_code == 200
    kwargs = dispatch.call_args.kwargs
    assert kwargs["sdk_version"] == 6
    assert (kwargs["on_complete"] is not None) is with_session


# The SDK adapter (pydantic-ai >= 2.70) rejects a chat body that does not declare JSON.
JSON_HEADERS = {"content-type": "application/json"}
RUN_INPUT = json.dumps(
    {
        "trigger": "submit-message",
        "id": "conversation-1",
        "messages": [
            {"role": "user", "parts": [{"type": "text", "text": "hi"}], "id": "message-1"}
        ],
    }
).encode()
SESSION_ID = "019ba8f9-7c1e-4f6a-9d0e-55f9d9b0f4c2"


@pytest.mark.parametrize("with_session", [False, True], ids=["no-session", "session"])
def test_chat_wire_carries_the_session_metrics_frame(with_session: bool) -> None:
    """Drive the real SDK adapter so the frame's bytes are the SDK encoder's own output."""
    settings = AgentSettings("key", "https://provider.example/v1", "model")
    store = InMemorySessionMetricsStore()

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata("model")]

    def builder(settings: AgentSettings, **kwargs):
        tracker = kwargs.get("tracker")
        capabilities = [tracker.build_hooks()] if tracker is not None else []
        return Agent(
            "test", name="orchestrator_agent", instructions="hi", capabilities=capabilities
        )

    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=store,
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )
    headers = {"x-session-id": SESSION_ID} if with_session else {}
    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=RUN_INPUT, headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.rstrip("\n").endswith("data: [DONE]")
    payloads = [
        json.loads(frame.removeprefix("data: "))
        for frame in response.text.split("\n\n")
        if frame.startswith("data: {")
    ]
    metrics = [payload for payload in payloads if payload["type"] == "data-session-metrics"]
    assert len(metrics) == int(with_session)
    if with_session:
        session = store.get_or_create(SESSION_ID)
        assert metrics[0]["data"] == {
            "input_tokens": session.input_tokens,
            "output_tokens": session.output_tokens,
            "cache_read_tokens": session.cached_tokens,
            "total_tokens": session.total_tokens,
        }


def test_chat_body_model_override_reaches_the_builder(monkeypatch) -> None:
    settings = AgentSettings("key", "https://provider.example/v1", "model")
    dispatch = AsyncMock(return_value=PlainTextResponse("ok"))
    builder_calls: list[dict] = []

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata("model"), ModelMetadata("selected-model")]

    def builder(settings: AgentSettings, **kwargs):
        builder_calls.append({"settings": settings, **kwargs})
        return object()

    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post(
            "/api/chat",
            content=json.dumps(
                {
                    "trigger": "submit-message",
                    "id": "conversation-1",
                    "messages": [],
                    "model": "selected-model",
                }
            ),
        )

    assert response.status_code == 200
    call = builder_calls[0]
    assert call["settings"].model == "selected-model"
    assert call["settings"].api_key == "key"  # only the model was replaced
    assert call["web_research_settings"].model == "model"
    assert call["shopping_settings"].model == "model"
    assert settings.model == "model"  # the shared startup configuration is never mutated
    dispatch.assert_awaited_once()


UNTRUSTED_MODEL_VALUES = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(-3, 3),
    st.floats(allow_nan=False, allow_infinity=False),
    st.lists(st.none(), max_size=2),
    st.dictionaries(st.text(max_size=3), st.none(), max_size=2),
    st.just(""),
)


@hypothesis_settings(deadline=None, max_examples=25)
@given(model=UNTRUSTED_MODEL_VALUES)
def test_chat_falls_back_to_the_configured_model_for_untrusted_model_values(model: object) -> None:
    settings = AgentSettings("key", "https://provider.example/v1", "configured")
    builder_calls: list[dict] = []

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata("model")]

    def builder(settings: AgentSettings, **kwargs):
        builder_calls.append({"settings": settings})
        return Agent("test", name="orchestrator_agent", instructions="hi")

    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )
    body = json.dumps(
        {
            "trigger": "submit-message",
            "id": "conversation-1",
            "messages": [
                {"role": "user", "parts": [{"type": "text", "text": "hi"}], "id": "message-1"}
            ],
            "model": model,
        }
    )

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=body)

    assert response.status_code == 200
    assert len(builder_calls) == 1
    assert builder_calls[0]["settings"].model == "configured"


def _override_app(discovered: list[str]) -> tuple[FastAPI, list[dict]]:
    settings = AgentSettings("key", "https://provider.example/v1", "configured")
    builder_calls: list[dict] = []

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata(name) for name in discovered]

    def builder(settings: AgentSettings, **kwargs):
        builder_calls.append({"settings": settings})
        return Agent("test", name="orchestrator_agent", instructions="hi")

    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )
    return app, builder_calls


def _override_body(model: object) -> str:
    return json.dumps(
        {
            "trigger": "submit-message",
            "id": "conversation-1",
            "messages": [
                {"role": "user", "parts": [{"type": "text", "text": "hi"}], "id": "message-1"}
            ],
            "model": model,
        }
    )


def test_chat_rejects_a_model_the_orchestrator_provider_has_not_discovered() -> None:
    app, builder_calls = _override_app(["discovered"])

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=_override_body("not-discovered"))

    assert response.status_code == 400
    assert response.json()["type"] == "invalid_model_selection"
    assert builder_calls == []  # the rejected selection never reaches an agent


@hypothesis_settings(deadline=None, max_examples=25)
@given(model=st.text(max_size=40))
def test_chat_validates_every_string_model_override_against_the_discovered_models(
    model: str,
) -> None:
    app, builder_calls = _override_app(["discovered"])

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=_override_body(model))

    # empty is not a selection; any other string must have been discovered at startup
    accepted = model in ("", "discovered")
    assert response.status_code == (200 if accepted else 400)
    assert len(builder_calls) == int(accepted)


def _agent_models_body(agent_models: object, model: object = None) -> str:
    body = {
        "trigger": "submit-message",
        "id": "conversation-1",
        "messages": [
            {"role": "user", "parts": [{"type": "text", "text": "hi"}], "id": "message-1"}
        ],
    }
    if agent_models is not None:
        body["agent_models"] = agent_models
    if model is not None:
        body["model"] = model
    return json.dumps(body)


def _layered_app(
    monkeypatch, discovered: list[str], *, live: bool = False
) -> tuple[FastAPI, list[dict]]:
    """Layered config app; ``live`` skips the dispatch mock so the SDK adapter really runs."""
    settings = AgentSettings("key", "https://provider.example/v1", "configured")
    configuration = AgentConfiguration(
        settings, {AgentRole.WEB_RESEARCH: AgentSettingsOverride(model="search-default")}
    )
    builder_calls: list[dict] = []

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata(name) for name in discovered]

    def builder(settings: AgentSettings, **kwargs):
        builder_calls.append({"settings": settings, **kwargs})
        if live:
            return Agent("test", name="orchestrator_agent", instructions="hi")
        return object()

    if monkeypatch is not None:
        dispatch = AsyncMock(return_value=PlainTextResponse("ok"))
        monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)
    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=configuration,
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=builder,
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )
    return app, builder_calls


def test_chat_body_agent_models_apply_to_their_own_agents(monkeypatch) -> None:
    app, builder_calls = _layered_app(monkeypatch, ["configured", "search-default", "alt-search"])

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post(
            "/api/chat",
            content=_agent_models_body(
                {"orchestrator": "alt-search", "web_research": "alt-search"}
            ),
        )

    assert response.status_code == 200
    call = builder_calls[0]
    assert call["settings"].model == "alt-search"
    assert call["web_research_settings"].model == "alt-search"
    assert call["shopping_settings"].model == "configured"


def test_chat_session_model_beats_the_administration_orchestrator_choice(monkeypatch) -> None:
    app, builder_calls = _layered_app(
        monkeypatch, ["configured", "admin-orchestrator", "session-model"]
    )

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post(
            "/api/chat",
            content=_agent_models_body(
                {"orchestrator": "admin-orchestrator"}, model="session-model"
            ),
        )

    assert response.status_code == 200
    assert builder_calls[0]["settings"].model == "session-model"


def test_chat_rejects_an_agent_model_its_provider_has_not_discovered(monkeypatch) -> None:
    app, builder_calls = _layered_app(monkeypatch, ["configured", "search-default"])

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post(
            "/api/chat", content=_agent_models_body({"web_research": "not-discovered"})
        )

    assert response.status_code == 400
    assert response.json()["type"] == "invalid_model_selection"
    assert "not-discovered" in response.json()["detail"]
    assert builder_calls == []


@hypothesis_settings(deadline=None, max_examples=25)
@given(
    agent_models=st.dictionaries(
        st.text(max_size=20),
        st.one_of(st.none(), st.integers(-3, 3), st.just(""), st.lists(st.none(), max_size=2)),
        max_size=4,
    )
)
def test_chat_ignores_untrusted_agent_model_values(agent_models: dict) -> None:
    app, builder_calls = _layered_app(None, ["configured", "search-default"], live=True)

    with TestClient(app, headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=_agent_models_body(agent_models))

    assert response.status_code == 200
    call = builder_calls[0]
    assert call["settings"].model == "configured"
    assert call["web_research_settings"].model == "search-default"


def _adapter_app(max_upload_bytes: int = 5 * 1024 * 1024) -> FastAPI:
    settings = AgentSettings("key", "https://provider.example/v1", "model")

    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata("model"), ModelMetadata("other")]

    return create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=Catalog(),
        agent_builder=lambda settings, **kwargs: Agent(
            "test", name="orchestrator_agent", instructions="hi"
        ),
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
        max_upload_bytes=max_upload_bytes,
    )


def test_chat_still_defers_body_validation_to_the_adapter_with_a_model_key() -> None:
    with TestClient(_adapter_app(), headers=JSON_HEADERS) as client:
        invalid_shape = client.post(
            "/api/chat",
            content=json.dumps({"trigger": "submit-message", "id": "c", "model": "other"}),
        )
        malformed_json = client.post(
            "/api/chat", content='{"trigger": "submit-message", "model": "other"'
        )

    assert invalid_shape.status_code == 422
    assert invalid_shape.headers["content-type"].startswith("application/json")
    errors = invalid_shape.json()  # the SDK adapter's own ValidationError payload: a bare list
    assert isinstance(errors, list) and errors
    assert any(error.get("loc") and error.get("msg") for error in errors)
    assert malformed_json.status_code == 422


def test_chat_stream_completes_with_extra_model_key() -> None:
    body = json.dumps(
        {
            "trigger": "submit-message",
            "id": "conversation-1",
            "messages": [
                {"role": "user", "parts": [{"type": "text", "text": "hi"}], "id": "message-1"}
            ],
            "model": "other",
        }
    )

    with TestClient(_adapter_app(), headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=body)

    assert response.status_code == 200
    assert response.text.rstrip("\n").endswith("data: [DONE]")


def _file_run(file_bytes: bytes, filename: str = "clip.mp3") -> str:
    encoded = base64.b64encode(file_bytes).decode()
    return json.dumps(
        {
            "trigger": "submit-message",
            "id": "conversation-1",
            "messages": [
                {
                    "role": "user",
                    "id": "message-1",
                    "parts": [
                        {"type": "text", "text": "listen"},
                        {
                            "type": "file",
                            "url": f"data:audio/mpeg;base64,{encoded}",
                            "mediaType": "audio/mpeg",
                            "filename": filename,
                        },
                    ],
                }
            ],
        }
    )


@hypothesis_settings(deadline=None, max_examples=25)
@given(file_bytes=st.binary(min_size=1, max_size=256), cap_slack=st.integers(-1, 8))
def test_generated_file_parts_are_rejected_exactly_when_over_the_cap(
    file_bytes: bytes, cap_slack: int
) -> None:
    max_bytes = max(len(file_bytes) + cap_slack, 1)
    body = _file_run(file_bytes)

    with TestClient(_adapter_app(max_upload_bytes=max_bytes), headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=body)

    if len(file_bytes) <= max_bytes:
        assert response.status_code == 200
        assert response.text.rstrip("\n").endswith("data: [DONE]")
    else:
        assert response.status_code == 413
        assert response.json() == {
            "type": "file_too_large",
            "title": "File too large",
            "status": 413,
            "detail": f"clip.mp3 exceeds the {max_bytes}-byte upload limit",
            "errors": [],
        }


def test_chat_rejects_a_file_part_the_client_claimed_was_small_enough(monkeypatch) -> None:
    dispatch = AsyncMock(return_value=PlainTextResponse("ok"))
    monkeypatch.setattr(DelegationVercelAIAdapter, "dispatch_request", dispatch)
    body = _file_run(b"x" * 64)

    with TestClient(_adapter_app(max_upload_bytes=63), headers=JSON_HEADERS) as client:
        response = client.post("/api/chat", content=body)

    assert (
        response.status_code == 413
    )  # the size guard runs before dispatch, whatever the client says
    dispatch.assert_not_awaited()


def test_chat_size_guard_leaves_the_adapters_body_validation_contract_intact() -> None:
    with TestClient(_adapter_app(max_upload_bytes=4), headers=JSON_HEADERS) as client:
        remote_url_part = client.post(
            "/api/chat",
            content=json.dumps(
                {
                    "trigger": "submit-message",
                    "id": "conversation-1",
                    "messages": [
                        {
                            "role": "user",
                            "id": "message-1",
                            "parts": [
                                {"type": "file", "url": "https://provider.example/a.mp3"},
                            ],
                        }
                    ],
                }
            ),
        )
        malformed_file_part = client.post(
            "/api/chat",
            content=json.dumps(
                {
                    "trigger": "submit-message",
                    "id": "conversation-1",
                    "messages": [
                        {
                            "role": "user",
                            "id": "message-1",
                            "parts": [{"type": "file", "url": "data:audio/mpeg;base64,Q"}],
                        }
                    ],
                }
            ),
        )

    assert remote_url_part.status_code == 422  # unmeasurable parts stay the adapter's decision
    assert isinstance(remote_url_part.json(), list)
    assert malformed_file_part.status_code == 422
