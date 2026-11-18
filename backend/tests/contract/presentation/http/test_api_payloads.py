from __future__ import annotations

import ast
import inspect
from pathlib import Path

from fastapi import FastAPI
from hypothesis import given
from hypothesis import strategies as st
from src.application.ports import ModelCatalog
from src.domain.agents import AgentConfiguration, AgentSettings
from src.domain.model_info import ModelMetadata
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.infrastructure.config.settings import DEFAULT_CORS_ORIGINS
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker
from src.infrastructure.observability.session_store import InMemorySessionMetricsStore
from src.presentation.http.app import create_app
from starlette.testclient import TestClient

BOUNDARY_MODELS = {
    "AgentConfigurationsResponse",
    "AgentConfigurationItem",
    "ModelsInfoResponse",
    "ModelInfoResponse",
    "HealthResponse",
    "ErrorPayload",
}
# /chat is the documented streaming exception (http-api rule 004): the SDK adapter returns Response.
STREAMING_PATHS = {"/chat", "/logs/ws"}
# /health is a liveness constant with no domain input to map (rule 01-routes payload mapping).
MAPPER_EXEMPT_PATHS = STREAMING_PATHS | {"/health"}
BARE_ANNOTATIONS = {"dict", "Any", "Response"}


def _http_dir() -> Path:
    source = inspect.getsourcefile(create_app)
    assert source is not None
    return Path(source).parent


class _FixedCatalog:
    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
        return [ModelMetadata("detected-model", 131072)]


def _app(model_catalog: ModelCatalog) -> FastAPI:
    settings = AgentSettings("key", "https://provider.example/v1", "configured-model", 64000)
    return create_app(
        cors_origins=DEFAULT_CORS_ORIGINS,
        configuration=AgentConfiguration(settings),
        session_store=InMemorySessionMetricsStore(),
        model_catalog=model_catalog,
        agent_builder=lambda settings, **kwargs: object(),
        tracker_factory=lambda session: RunTracker(session=session),
        log_stream=LogHub(),
    )


def test_agents_wire_body_is_named_by_the_boundary_model() -> None:
    with TestClient(_app(_FixedCatalog())) as client:
        response = client.get("/api/agents")
    assert response.status_code == 200
    entry = {
        "id": "detected-model",
        "context_size": 131072,
        "input_modalities": ["text"],
        "output_modalities": ["text"],
    }
    assert response.json() == {
        "agents": [
            {
                "name": name,
                "provider": "https://provider.example/v1",
                "default_model": "configured-model",
                "models": [entry],
            }
            for name in ("orchestrator", "web_research", "shopping", "travel")
        ]
    }
    assert "key" not in response.text  # the configured api_key never reaches the wire


def _models_body(
    model_id: str, context_size: int | None, modalities: list[str]
) -> dict[str, object]:
    return {
        "models": [
            {
                "id": model_id,
                "context_size": context_size,
                "input_modalities": modalities,
                "output_modalities": modalities,
            }
        ],
        "active_model": "configured-model",
        "max_upload_bytes": MAX_UPLOAD_BYTES_DEFAULT,
    }


def test_models_info_wire_body_carries_every_boundary_field() -> None:
    with TestClient(_app(_FixedCatalog())) as client:
        response = client.get("/api/models-info")
    assert response.status_code == 200
    assert response.json() == _models_body("detected-model", 131072, ["text"])


@given(
    name=st.text(min_size=1, max_size=24),
    context_window=st.one_of(st.none(), st.integers(min_value=1, max_value=10_000_000)),
    modalities=st.lists(st.text(min_size=1, max_size=8), min_size=1, max_size=3),
)
def test_generated_metadata_reaches_the_wire_unchanged(
    name: str, context_window: int | None, modalities: list[str]
) -> None:
    class Catalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            return [ModelMetadata(name, context_window, tuple(modalities), tuple(modalities))]

    with TestClient(_app(Catalog())) as client:
        response = client.get("/api/models-info")
    assert response.status_code == 200
    assert response.json() == _models_body(name, context_window, modalities)


def test_openapi_declares_one_boundary_model_per_payload() -> None:
    document = _app(_FixedCatalog()).openapi()
    components = document["components"]["schemas"]
    assert set(components) == {
        "AgentConfigurationsResponse",
        "AgentConfigurationItem",
        "ModelsInfoResponse",
        "ModelInfoResponse",
        "HealthResponse",
    }
    for path, model, fields in (
        ("/api/agents", "AgentConfigurationsResponse", {"agents"}),
        ("/api/models-info", "ModelsInfoResponse", {"models", "active_model", "max_upload_bytes"}),
        ("/health", "HealthResponse", {"status"}),
    ):
        success = document["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]
        assert success["schema"] == {"$ref": f"#/components/schemas/{model}"}
        component = components[model]
        assert set(component["required"]) == fields
        assert set(component["properties"]) == fields
    entry = components["ModelInfoResponse"]
    entry_fields = {"id", "context_size", "input_modalities", "output_modalities"}
    assert set(entry["required"]) == entry_fields
    assert set(entry["properties"]) == entry_fields
    item = components["AgentConfigurationItem"]
    item_fields = {"name", "provider", "default_model", "models"}
    assert set(item["required"]) == item_fields
    assert set(item["properties"]) == item_fields


def test_routers_annotate_and_map_payloads_without_inline_models() -> None:
    offenders: list[str] = []
    for module in sorted((_http_dir() / "api" / "routers").rglob("*.py")):
        tree = ast.parse(module.read_text())
        route_paths: list[str] = []
        maps_via_from_domain = False
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for decorator in node.decorator_list:
                    if not (
                        isinstance(decorator, ast.Call)
                        and isinstance(decorator.func, ast.Attribute)
                        and isinstance(decorator.func.value, ast.Name)
                        and decorator.func.value.id == "router"
                        and decorator.args
                        and isinstance(decorator.args[0], ast.Constant)
                        and isinstance(decorator.args[0].value, str)
                    ):
                        continue
                    path = decorator.args[0].value
                    route_paths.append(path)
                    if path in STREAMING_PATHS:
                        continue
                    annotation = node.returns
                    if not isinstance(annotation, ast.Name) or annotation.id in BARE_ANNOTATIONS:
                        offenders.append(f"{module}: {node.name} returns {path}")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in BOUNDARY_MODELS:
                    offenders.append(f"{module}: {node.lineno} builds {node.func.id} inline")
                if isinstance(node.func, ast.Attribute) and node.func.attr == "from_domain":
                    maps_via_from_domain = True
        if set(route_paths) - MAPPER_EXEMPT_PATHS and not maps_via_from_domain:
            offenders.append(f"{module}: no from_domain mapper")
    assert offenders == []


def test_boundary_models_are_declared_exactly_once_under_http() -> None:
    source_root = _http_dir().parents[1]
    expected_declaration = {
        "AgentConfigurationsResponse": _http_dir() / "api" / "schemas" / "agents.py",
        "AgentConfigurationItem": _http_dir() / "api" / "schemas" / "agents.py",
        "ModelsInfoResponse": _http_dir() / "api" / "schemas" / "model_info.py",
        "ModelInfoResponse": _http_dir() / "api" / "schemas" / "model_info.py",
        "HealthResponse": _http_dir() / "api" / "schemas" / "health.py",
        "ErrorPayload": _http_dir() / "errors.py",
    }
    for name, declared_at in expected_declaration.items():
        declarations = [
            path
            for path in source_root.rglob("*.py")
            if any(
                isinstance(node, ast.ClassDef) and node.name == name
                for node in ast.walk(ast.parse(path.read_text()))
            )
        ]
        assert declarations == [declared_at]


def _flat_schemas_import(path: Path) -> bool:
    """True when the module still imports the deleted flat schemas module."""
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            imported = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported = [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue
        for name in imported:
            parts = name.split(".")
            if parts[:3] == ["src", "presentation", "http"] and parts[3:4] == ["schemas"]:
                return True
    return False


def test_flat_http_schemas_module_is_gone() -> None:
    assert not (_http_dir() / "schemas.py").exists()
    source_root = _http_dir().parents[1]
    offenders = [
        path
        for path in [*source_root.rglob("*.py"), *(source_root.parent / "tests").rglob("*.py")]
        if _flat_schemas_import(path)
    ]
    assert offenders == []
