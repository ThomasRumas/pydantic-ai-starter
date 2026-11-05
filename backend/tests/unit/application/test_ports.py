"""Ports live in one application module and the agent SDK stays out of business layers."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from src.application.ports import (
    AgentBuilder,
    ModelCatalog,
    RunObserver,
    RunObserverFactory,
    SessionMetricsStore,
)

PORTS = (AgentBuilder, ModelCatalog, RunObserver, RunObserverFactory, SessionMetricsStore)
PORT_NAMES = frozenset(p.__name__ for p in PORTS)


def _src_root() -> Path:
    source = inspect.getsourcefile(SessionMetricsStore)
    assert source is not None
    return Path(source).parents[1]


def _declared_at(port: object) -> str:
    module = inspect.getmodule(port)
    assert module is not None
    return module.__name__


def _protocol_declarations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text())
    return [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(getattr(base, "id", base) == "Protocol" for base in node.bases)
    ]


def _sdk_imports(root: Path) -> list[str]:
    offenders: list[str] = []
    for module in sorted(root.rglob("*.py")):
        for node in ast.walk(ast.parse(module.read_text())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            offenders.extend(str(module) for name in names if name.startswith("pydantic_ai"))
    return sorted(set(offenders))


def test_sdk_never_enters_domain_or_application() -> None:
    root = _src_root()
    offenders = _sdk_imports(root / "domain") + _sdk_imports(root / "application")
    assert offenders == []


def test_every_application_port_lives_in_the_ports_module() -> None:
    assert {_declared_at(port) for port in PORTS} == {"src.application.ports"}
    application = _src_root() / "application"
    for path in sorted(application.rglob("*.py")):
        declared = _protocol_declarations(path)
        if path.name == "ports.py":
            assert frozenset(declared) >= PORT_NAMES
        else:
            assert declared == []


def test_run_observer_reports_the_framework_neutral_outcome() -> None:
    assert inspect.signature(RunObserver.observe).return_annotation == "RunOutcome"
