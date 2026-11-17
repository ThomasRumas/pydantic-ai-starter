from __future__ import annotations

import ast
import inspect
from pathlib import Path

from fastapi import FastAPI
from src.presentation.http.api.routers import create_api_router
from src.presentation.http.app import create_app


def _http_dir() -> Path:
    source = inspect.getsourcefile(create_app)
    assert source is not None
    return Path(source).parent


def test_no_module_level_router_construction() -> None:
    offenders: list[tuple[str, int]] = []
    for module in (_http_dir() / "api" / "routers").rglob("*.py"):
        for statement in ast.parse(module.read_text()).body:
            values = []
            if isinstance(statement, ast.Assign):
                values = [statement.value]
            elif isinstance(statement, ast.AnnAssign):
                values = [statement.value] if statement.value is not None else []
            elif isinstance(statement, ast.Expr):
                values = [statement.value]
            for value in values:
                for node in ast.walk(value):
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "APIRouter"
                    ):
                        offenders.append((module.name, node.lineno))
    assert offenders == []


def test_app_mounts_one_prefixed_router() -> None:
    mount_lines = [
        line
        for line in (_http_dir() / "app.py").read_text().splitlines()
        if "include_router(" in line
    ]
    prefixed = [line for line in mount_lines if "prefix=" in line]
    assert len(prefixed) == 1
    assert 'prefix="/api"' in prefixed[0]
    assert "tags=" in prefixed[0]
    # the only other mount is the root liveness probe, deliberately unprefixed.
    unprefixed = [line for line in mount_lines if "prefix=" not in line]
    assert all("create_health_router()" in line and "tags=" in line for line in unprefixed)


def test_composed_router_mounts_exactly_once_per_path() -> None:
    first, second = create_api_router(), create_api_router()
    assert first is not second
    probe = FastAPI()
    probe.include_router(first, prefix="/api")
    assert set(probe.openapi()["paths"]) == {"/api/agents", "/api/chat", "/api/models-info"}


def test_routers_declare_one_payload_mechanism_and_no_hand_built_streams() -> None:
    for module in (_http_dir() / "api" / "routers").rglob("*.py"):
        source = module.read_text()
        assert "response_model" not in source
        assert '"/api' not in source and "'/api" not in source
        assert "StreamingResponse" not in source


def test_no_leftover_routes_package_or_stale_imports() -> None:
    stale_package = _http_dir() / "routes"
    assert not stale_package.exists()
    assert not any(stale_package.rglob("*.py"))
    src_root = _http_dir().parents[1]
    offenders = [
        path
        for path in src_root.rglob("*.py")
        if "presentation.http.routes" in path.read_text()
    ]
    assert offenders == []
