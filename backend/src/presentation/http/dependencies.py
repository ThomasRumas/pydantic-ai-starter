"""FastAPI dependency adapters."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from src.application.chat import AgentBuilder, RunTrackerFactory, SessionMetricsStore
from src.application.model_info import ModelCatalog
from src.domain.agents import AgentConfiguration


def get_configuration(request: Request) -> AgentConfiguration:
    source = getattr(request.app.state, "configuration_source", None)
    if source is None:
        raise RuntimeError("configuration source is not configured")
    return source()


def get_session_store(request: Request) -> SessionMetricsStore:
    return request.app.state.session_store


def get_session_id(request: Request) -> str | None:
    value = request.headers.get("x-session-id")
    if value is None:
        return None
    try:
        UUID(value)
    except ValueError:
        return None
    return value


def get_model_catalog(request: Request) -> ModelCatalog:
    return request.app.state.model_catalog


def get_agent_builder(request: Request) -> AgentBuilder:
    return request.app.state.agent_builder


def get_tracker_factory(request: Request) -> RunTrackerFactory:
    return request.app.state.tracker_factory


ConfigurationDep = Annotated[AgentConfiguration, Depends(get_configuration)]
SessionStoreDep = Annotated[SessionMetricsStore, Depends(get_session_store)]
SessionIdDep = Annotated[str | None, Depends(get_session_id)]
ModelCatalogDep = Annotated[ModelCatalog, Depends(get_model_catalog)]
AgentBuilderDep = Annotated[AgentBuilder, Depends(get_agent_builder)]
RunTrackerFactoryDep = Annotated[RunTrackerFactory, Depends(get_tracker_factory)]
