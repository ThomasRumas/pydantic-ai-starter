"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from src.application.chat import AgentBuilder, RunTrackerFactory, SessionMetricsStore
from src.application.model_info import ModelCatalog
from src.domain.agents import AgentConfiguration
from src.domain.errors import (
    ConfigError,
    ModelCatalogError,
    ModelNotFoundError,
    UnknownAgentError,
)
from src.infrastructure.config.settings import get_settings
from src.presentation.http.errors import (
    handle_config_error,
    handle_model_catalog_error,
    handle_model_not_found,
    handle_request_validation_error,
    handle_unknown_agent_error,
)
from src.presentation.http.routes import agents, chat, model_info


def create_app(
    *,
    configuration_source: Callable[[], AgentConfiguration],
    session_store: SessionMetricsStore,
    model_catalog: ModelCatalog,
    agent_builder: AgentBuilder,
    tracker_factory: RunTrackerFactory,
) -> FastAPI:
    app = FastAPI(title="Pydantic AI Starter API")
    app.state.configuration_source = configuration_source
    app.state.session_store = session_store
    app.state.model_catalog = model_catalog
    app.state.agent_builder = agent_builder
    app.state.tracker_factory = tracker_factory
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    app.exception_handler(RequestValidationError)(handle_request_validation_error)
    for error_type, handler in (
        (ModelCatalogError, handle_model_catalog_error),
        (ModelNotFoundError, handle_model_not_found),
        (UnknownAgentError, handle_unknown_agent_error),
        (ConfigError, handle_config_error),
    ):
        app.exception_handler(error_type)(handler)
    app.include_router(agents.router)
    app.include_router(chat.router)
    app.include_router(model_info.router)
    return app
