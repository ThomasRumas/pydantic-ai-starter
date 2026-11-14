from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from src.bootstrap import get_app
from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.errors import ConfigError
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS, get_settings
from src.infrastructure.config.toml_source import DEFAULT_CONFIG_PATH
from src.infrastructure.model_catalog.httpx_catalog import HttpxModelCatalog
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from starlette.testclient import TestClient

BASE_URL = "https://api.openai.com/v1"
MODEL_URL = f"{BASE_URL}/models"
AGENTS_BODY = {"agents": ["orchestrator", "web_search", "custom_tools"]}

LAYERED_TOML = (
    "[defaults]\n"
    f'api_key = "sk-default"\nbase_url = "{BASE_URL}"\nmodel = "default-model"\n'
    "context_window = 1024\n"
    '[agents.orchestrator]\nmodel = "orchestrator-model"\ncontext_window = 2048\n'
)
FLAT_TOML = (
    f'api_key = "sk-flat"\nbase_url = "{BASE_URL}"\nmodel = "flat-model"\ncontext_window = 8192\n'
)


def _models_body(model_id: str, context_size: int) -> dict[str, object]:
    return {
        "models": [
            {
                "id": model_id,
                "context_size": context_size,
                "input_modalities": ["text"],
                "output_modalities": ["text"],
            }
        ],
        # each provider fake below lists exactly the configured orchestrator model
        "active_model": model_id,
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def _canned_models(
    models: dict[str, int], events: list[str]
) -> Callable[[httpx.Request], httpx.Response]:
    """MockTransport handler: no network, it logs every request the shared client serves."""

    def handler(request: httpx.Request) -> httpx.Response:
        events.append(f"request {request.url}")
        return httpx.Response(
            200,
            json={
                "data": [{"id": name, "meta": {"n_ctx": n_ctx}} for name, n_ctx in models.items()]
            },
        )

    return handler


def _record_shutdown(monkeypatch, events: list[str]) -> None:
    """Append to `events` on each AsyncClient.aclose, leaving aclose's own behaviour intact."""

    real_aclose = httpx.AsyncClient.aclose

    def counted(client: httpx.AsyncClient) -> object:
        events.append("aclose")
        return real_aclose(client)

    monkeypatch.setattr(httpx.AsyncClient, "aclose", counted)


def _inject_shared_client(monkeypatch, models: dict[str, int], events: list[str]) -> None:
    """Patch only the client `get_app` builds: one build means one client, and its hop is canned."""

    monkeypatch.setattr(
        "src.bootstrap.AsyncClient",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(_canned_models(models, events)),
            **kwargs,
        ),
    )


def test_configuration_is_read_once_at_startup(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "config.toml"
    path.write_text(LAYERED_TOML, encoding="utf-8")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("CONFIG_PATH", str(path))
    get_settings.cache_clear()

    events: list[str] = []
    _inject_shared_client(monkeypatch, {"orchestrator-model": 2048}, events)
    _record_shutdown(monkeypatch, events)

    app = get_app()
    # EC-2: the file the startup read is gone before any request runs.
    path.unlink()

    with TestClient(app) as client:
        agents = client.get("/api/agents")
        info = client.get("/api/models-info")
        agents_again = client.get("/api/agents")
        info_again = client.get("/api/models-info")

    assert agents.status_code == agents_again.status_code == 200
    assert agents.json() == agents_again.json() == AGENTS_BODY
    assert info.status_code == info_again.status_code == 200
    assert info.json() == info_again.json() == _models_body("orchestrator-model", 2048)
    assert events == [f"request {MODEL_URL}", f"request {MODEL_URL}", "aclose"]


def test_missing_configuration_fails_at_startup(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("CONFIG_PATH", str(tmp_path / "absent.toml"))
    get_settings.cache_clear()

    # EC-1: build fails, so uvicorn never starts and no request can answer configuration_unavailable.
    with pytest.raises(ConfigError) as raised:
        get_app()

    assert "absent.toml" in str(raised.value)


def test_config_path_selects_the_file_at_startup(tmp_path: Path, monkeypatch) -> None:
    custom = tmp_path / "custom.toml"
    custom.write_text(FLAT_TOML, encoding="utf-8")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("CONFIG_PATH", str(custom))
    get_settings.cache_clear()

    events: list[str] = []
    _inject_shared_client(monkeypatch, {"flat-model": 8192}, events)
    _record_shutdown(monkeypatch, events)

    with TestClient(get_app()) as client:
        response = client.get("/api/models-info")
        agents = client.get("/api/agents")

    assert response.status_code == agents.status_code == 200
    assert response.json() == _models_body("flat-model", 8192)
    assert agents.json() == AGENTS_BODY
    assert events == [f"request {MODEL_URL}", "aclose"]

    monkeypatch.delenv("CONFIG_PATH", raising=False)
    get_settings.cache_clear()
    assert get_settings().config_path == DEFAULT_CONFIG_PATH


def test_shared_client_closed_once_at_shutdown(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    (tmp_path / "config.toml").write_text(LAYERED_TOML, encoding="utf-8")
    monkeypatch.setenv("CONFIG_PATH", str(tmp_path / "config.toml"))
    get_settings.cache_clear()

    events: list[str] = []
    _inject_shared_client(monkeypatch, {"orchestrator-model": 2048}, events)
    _record_shutdown(monkeypatch, events)

    app = get_app()
    with TestClient(app) as client:
        agents = client.get("/api/agents")
        info = client.get("/api/models-info")

    assert agents.status_code == info.status_code == 200
    assert info.json() == _models_body("orchestrator-model", 2048)
    assert events == [f"request {MODEL_URL}", "aclose"]


def test_client_survives_requests_without_its_own_lifespan(monkeypatch) -> None:
    events: list[str] = []
    _record_shutdown(monkeypatch, events)
    client_injected = httpx.AsyncClient(
        transport=httpx.MockTransport(_canned_models({"flat-model": 8192}, events))
    )
    settings = AgentSettings("sk-flat", BASE_URL, "flat-model", 8192)

    app = create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        lifespan=None,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=HttpxModelCatalog(client_injected),
        agent_builder=lambda settings, **kwargs: object(),
        tracker_factory=lambda session: RunTracker(session=session),
    )

    with TestClient(app) as client:
        info = client.get("/api/models-info")
        info_again = client.get("/api/models-info")
        agents = client.get("/api/agents")

    assert info.status_code == info_again.status_code == agents.status_code == 200
    assert info.json() == info_again.json() == _models_body("flat-model", 8192)
    assert agents.json() == AGENTS_BODY
    # EC-5: with no lifecycle owner, the injected client stays open across requests.
    assert events == [f"request {MODEL_URL}", f"request {MODEL_URL}"]
