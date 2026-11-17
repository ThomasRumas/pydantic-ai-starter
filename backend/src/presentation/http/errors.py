"""Declared HTTP error payload and the handlers that translate failures once."""

from __future__ import annotations

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from src.domain.errors import (
    ConfigError,
    FileTooLargeError,
    InvalidModelSelectionError,
    ModelCatalogError,
    UnknownAgentError,
)


class ErrorPayload(BaseModel):
    """ProblemDetails-style body every failure path returns."""

    type: str = Field(min_length=1)
    title: str = Field(min_length=1)
    status: int
    detail: str
    errors: list[dict[str, str]] = Field(default_factory=list)


def _problem(
    status: int,
    problem_type: str,
    title: str,
    detail: str,
    errors: list[dict[str, str]] | None = None,
) -> JSONResponse:
    payload = ErrorPayload(
        type=problem_type, title=title, status=status, detail=detail, errors=errors or []
    )
    return JSONResponse(status_code=status, content=payload.model_dump(mode="json"))


def _validation_problems(exc: RequestValidationError) -> list[dict[str, str]]:
    # input and ctx are dropped on purpose: they can carry submitted secrets.
    return [
        {
            "type": str(problem["type"]),
            "loc": ".".join(str(part) for part in problem["loc"]),
            "msg": str(problem["msg"]),
        }
        for problem in exc.errors()
    ]


async def handle_model_catalog_error(request: Request, exc: ModelCatalogError) -> JSONResponse:
    return _problem(503, "model_catalog_unavailable", "Model catalog unavailable", str(exc))


async def handle_invalid_model_selection_error(
    request: Request, exc: InvalidModelSelectionError
) -> JSONResponse:
    return _problem(400, "invalid_model_selection", "Invalid model selection", str(exc))


async def handle_unknown_agent_error(request: Request, exc: UnknownAgentError) -> JSONResponse:
    return _problem(400, "unknown_agent", "Unknown agent", str(exc))


async def handle_config_error(request: Request, exc: ConfigError) -> JSONResponse:
    return _problem(500, "configuration_unavailable", "Configuration unavailable", str(exc))


async def handle_file_too_large_error(request: Request, exc: FileTooLargeError) -> JSONResponse:
    return _problem(413, "file_too_large", "File too large", str(exc))


async def handle_request_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return _problem(
        422,
        "request_invalid",
        "Request validation failed",
        "Request parameters did not validate",
        _validation_problems(exc),
    )
