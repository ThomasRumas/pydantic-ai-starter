"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.application.ports import (
    AgentBuilder,
    LogStream,
    ModelCatalog,
    RunObserverFactory,
    SessionMetricsStore,
)
from src.domain.agents import AgentConfiguration
from src.domain.errors import (
    ConfigError,
    FileTooLargeError,
    InvalidModelSelectionError,
    ModelCatalogError,
    UnknownAgentError,
)
from src.domain.uploads import MAX_UPLOAD_BYTES_DEFAULT
from src.presentation.http.api.routers import create_api_router
from src.presentation.http.api.routers.health import create_health_router
from src.presentation.http.errors import (
    handle_config_error,
    handle_file_too_large_error,
    handle_invalid_model_selection_error,
    handle_model_catalog_error,
    handle_request_validation_error,
    handle_unknown_agent_error,
)


def create_app(
    *,
    cors_origins: list[str],
    configuration: AgentConfiguration,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
    session_store: SessionMetricsStore,
    model_catalog: ModelCatalog,
    agent_builder: AgentBuilder,
    tracker_factory: RunObserverFactory,
    log_stream: LogStream,
    max_upload_bytes: int = MAX_UPLOAD_BYTES_DEFAULT,
    static_dir: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="Pydantic AI Starter API", lifespan=lifespan)
    app.state.configuration = configuration
    app.state.session_store = session_store
    app.state.model_catalog = model_catalog
    app.state.agent_builder = agent_builder
    app.state.tracker_factory = tracker_factory
    app.state.log_stream = log_stream
    app.state.max_upload_bytes = max_upload_bytes
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    app.exception_handler(RequestValidationError)(handle_request_validation_error)
    for error_type, handler in (
        (ModelCatalogError, handle_model_catalog_error),
        (InvalidModelSelectionError, handle_invalid_model_selection_error),
        (UnknownAgentError, handle_unknown_agent_error),
        (ConfigError, handle_config_error),
        (FileTooLargeError, handle_file_too_large_error),
    ):
        app.exception_handler(error_type)(handler)
    app.include_router(create_api_router(), prefix="/api", tags=["api"])
    # Probes expect /health at the root, so it is mounted outside the versioned /api router.
    app.include_router(create_health_router(), tags=["health"])
    # The built frontend last: the routers above match first, so /api and /health win over it.
    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    return app
