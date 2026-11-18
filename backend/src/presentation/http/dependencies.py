"""FastAPI dependency adapters."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from starlette.requests import HTTPConnection

from src.application.ports import (
    AgentBuilder,
    LogStream,
    ModelCatalog,
    RunObserverFactory,
    SessionMetricsStore,
)
from src.domain.agents import AgentConfiguration


def get_configuration(request: Request) -> AgentConfiguration:
    return request.app.state.configuration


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


def get_tracker_factory(request: Request) -> RunObserverFactory:
    return request.app.state.tracker_factory


def get_log_stream(connection: HTTPConnection) -> LogStream:
    return connection.app.state.log_stream


def get_max_upload_bytes(request: Request) -> int:
    return request.app.state.max_upload_bytes


ConfigurationDep = Annotated[AgentConfiguration, Depends(get_configuration)]
SessionStoreDep = Annotated[SessionMetricsStore, Depends(get_session_store)]
SessionIdDep = Annotated[str | None, Depends(get_session_id)]
ModelCatalogDep = Annotated[ModelCatalog, Depends(get_model_catalog)]
AgentBuilderDep = Annotated[AgentBuilder, Depends(get_agent_builder)]
RunObserverFactoryDep = Annotated[RunObserverFactory, Depends(get_tracker_factory)]
MaxUploadBytesDep = Annotated[int, Depends(get_max_upload_bytes)]
LogStreamDep = Annotated[LogStream, Depends(get_log_stream)]
