from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from src.bootstrap import get_app
from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.errors import ConfigError, ModelCatalogError
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS, get_settings
from src.infrastructure.config.toml_source import DEFAULT_CONFIG_PATH
from src.infrastructure.crawling.duckduckgo import DuckDuckGoSearch
from src.infrastructure.crawling.searxng import SearxngSearch
from src.infrastructure.model_catalog.httpx_catalog import HttpxModelCatalog
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from starlette.testclient import TestClient

BASE_URL = "https://api.openai.com/v1"
ALT_BASE_URL = "https://alt.example/v1"
MODEL_URL = f"{BASE_URL}/models"
ALT_MODEL_URL = f"{ALT_BASE_URL}/models"

LAYERED_TOML = (
    "[defaults]\n"
    f'api_key = "sk-default"\nbase_url = "{BASE_URL}"\n'
    '[agents.orchestrator]\nmodel = "orchestrator-model"\n'
)
FLAT_TOML = f'api_key = "sk-flat"\nbase_url = "{BASE_URL}"\nmodel = "flat-model"\n'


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
        "active_model": model_id,
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def _agents_body(model_id: str, context_size: int) -> dict[str, object]:
    entry = {
        "id": model_id,
        "context_size": context_size,
        "input_modalities": ["text"],
        "output_modalities": ["text"],
    }
    return {
        "agents": [
            {
                "name": name,
                "provider": BASE_URL,
                "default_model": model_id,
                "models": [entry],
            }
            for name in ("orchestrator", "web_research", "shopping", "travel")
        ]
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


def _app_at_startup(tmp_path: Path, monkeypatch, toml: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(toml, encoding="utf-8")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("CONFIG_PATH", str(path))
    get_settings.cache_clear()
    return path


def test_configuration_is_read_once_at_startup(tmp_path: Path, monkeypatch) -> None:
    path = _app_at_startup(tmp_path, monkeypatch, LAYERED_TOML)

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
    assert agents.json() == agents_again.json() == _agents_body("orchestrator-model", 2048)
    assert info.status_code == info_again.status_code == 200
    assert info.json() == info_again.json() == _models_body("orchestrator-model", 2048)
    assert "sk-default" not in agents.text + info.text  # provider credentials never reach the wire
    # EC: one /models query at startup serves every later request.
    assert events == [f"request {MODEL_URL}", "aclose"]


def test_provider_is_discovered_once_per_effective_configuration(
    tmp_path: Path, monkeypatch
) -> None:
    toml = (
        "[defaults]\n"
        f'api_key = "sk-default"\nbase_url = "{BASE_URL}"\n'
        f'[agents.web_research]\napi_key = "sk-search"\nbase_url = "{ALT_BASE_URL}"\n'
    )
    _app_at_startup(tmp_path, monkeypatch, toml)

    events: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        events.append(f"request {request.url}")
        return httpx.Response(200, json={"data": [{"id": "model-0"}]})

    monkeypatch.setattr(
        "src.bootstrap.AsyncClient",
        lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kwargs),
    )

    with TestClient(get_app()) as client:
        # agents inheriting [defaults] reuse its discovered list: no further provider query
        for _ in range(3):
            assert client.get("/api/models-info").status_code == 200

    assert events == [f"request {MODEL_URL}", f"request {ALT_MODEL_URL}"]


def test_unconfigured_model_defaults_to_the_first_discovered(tmp_path: Path, monkeypatch) -> None:
    toml = f'[defaults]\napi_key = "sk-default"\nbase_url = "{BASE_URL}"\n'
    _app_at_startup(tmp_path, monkeypatch, toml)

    events: list[str] = []
    _inject_shared_client(monkeypatch, {"first-model": 4096, "second-model": 1024}, events)
    _record_shutdown(monkeypatch, events)

    with TestClient(get_app()) as client:
        info = client.get("/api/models-info")

    assert info.status_code == 200
    assert info.json()["active_model"] == "first-model"
    assert events == [f"request {MODEL_URL}", "aclose"]


def test_configured_model_absent_from_provider_fails_startup(tmp_path: Path, monkeypatch) -> None:
    toml = f'[defaults]\napi_key = "sk-default"\nbase_url = "{BASE_URL}"\nmodel = "absent-model"\n'
    _app_at_startup(tmp_path, monkeypatch, toml)
    _inject_shared_client(monkeypatch, {"present-model": 1024}, [])

    # EC: a meaningful configuration error, and the agent never runs on a hardcoded fallback.
    with pytest.raises(ConfigError, match="absent-model"), TestClient(get_app()):
        pass


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"data": []}, id="empty-list"),
        pytest.param({"unexpected": "shape"}, id="invalid-shape"),
    ],
)
def test_unusable_model_list_fails_startup(
    tmp_path: Path, monkeypatch, payload: dict[str, object]
) -> None:
    _app_at_startup(tmp_path, monkeypatch, FLAT_TOML)
    monkeypatch.setattr(
        "src.bootstrap.AsyncClient",
        lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)),
            **kwargs,
        ),
    )

    with pytest.raises(ModelCatalogError), TestClient(get_app()):
        pass


def test_unreachable_provider_fails_startup(tmp_path: Path, monkeypatch) -> None:
    _app_at_startup(tmp_path, monkeypatch, FLAT_TOML)

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    monkeypatch.setattr(
        "src.bootstrap.AsyncClient",
        lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(unreachable), **kwargs),
    )

    with pytest.raises(ModelCatalogError), TestClient(get_app()):
        pass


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
    assert agents.json() == _agents_body("flat-model", 8192)
    assert events == [f"request {MODEL_URL}", "aclose"]

    monkeypatch.delenv("CONFIG_PATH", raising=False)
    get_settings.cache_clear()
    assert get_settings().config_path == DEFAULT_CONFIG_PATH


def test_shared_client_closed_once_at_shutdown(tmp_path: Path, monkeypatch) -> None:
    _app_at_startup(tmp_path, monkeypatch, LAYERED_TOML)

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


def test_web_research_searches_duckduckgo_and_shopping_stays_on_searxng(
    tmp_path: Path, monkeypatch
) -> None:
    """AC-1/AC-3: the two search ports the orchestrator's use cases get, and which engine each is."""
    _app_at_startup(tmp_path, monkeypatch, LAYERED_TOML)
    _inject_shared_client(monkeypatch, {"orchestrator-model": 2048}, [])

    captured: dict[str, object] = {}

    def capture(settings, **kwargs):  # the builder seam: wiring is read, nothing runs
        captured.update(kwargs)
        return object()

    monkeypatch.setattr("src.bootstrap.build_orchestrator_agent", capture)

    app = get_app()
    with TestClient(app):
        pass

    app.state.agent_builder(AgentSettings("sk-default", BASE_URL, "orchestrator-model", 2048))
    assert isinstance(captured["research_search"], DuckDuckGoSearch)
    assert isinstance(captured["shopping_search"], SearxngSearch)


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
        log_stream=LogHub(),
    )

    with TestClient(app) as client:
        info = client.get("/api/models-info")
        info_again = client.get("/api/models-info")
        agents = client.get("/api/agents")

    assert info.status_code == info_again.status_code == agents.status_code == 200
    assert info.json() == info_again.json() == _models_body("flat-model", 8192)
    assert agents.json() == _agents_body("flat-model", 8192)
    # EC-5: with no lifecycle owner, the injected client stays open across requests, and an
    # uncached catalog re-queries the provider for every request that needs models.
    assert events == [f"request {MODEL_URL}"] * 6  # two models-info + one per agent
