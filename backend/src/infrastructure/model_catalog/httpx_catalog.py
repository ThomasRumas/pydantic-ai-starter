"""HTTPX adapter for OpenAI-compatible model catalog responses."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from src.domain.agents import AgentSettings
from src.domain.errors import ModelCatalogError, ModelNotFoundError
from src.domain.model_info import ModelMetadata

MODEL_FETCH_TIMEOUT_S = 5.0


class ModelEntry(BaseModel):
    """Known fields from llama.cpp/OpenAI-compatible model entries."""

    id: str | None = None
    aliases: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
    max_context_length: int | None = None


class ModelCatalogPayload(BaseModel):
    data: list[ModelEntry] | None = None
    models: list[ModelEntry] | None = None


class HttpxModelCatalog:
    """Query and translate a provider's ``/models`` endpoint."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def find(self, settings: AgentSettings) -> ModelMetadata:
        if self._client is None:
            async with httpx.AsyncClient(timeout=MODEL_FETCH_TIMEOUT_S) as client:
                return await self._find(settings, client)
        return await self._find(settings, self._client)

    async def _find(self, settings: AgentSettings, client: httpx.AsyncClient) -> ModelMetadata:
        try:
            response = await client.get(
                f"{settings.base_url.rstrip('/')}/models",
                headers={"Authorization": f"Bearer {settings.api_key}"},
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ModelCatalogError(str(exc)) from exc
        try:
            payload = ModelCatalogPayload.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise ModelNotFoundError(
                f"model {settings.model!r} not found in /models response"
            ) from exc
        models = payload.data if payload.data is not None else payload.models
        if models is None:
            raise ModelNotFoundError(f"model {settings.model!r} not found in /models response")
        for entry in models:
            if entry.id != settings.model and settings.model not in entry.aliases:
                continue
            name = entry.id or next(iter(entry.aliases), settings.model)
            n_ctx = _context_window(entry)
            return ModelMetadata(name=name, context_window=n_ctx)
        raise ModelNotFoundError(f"model {settings.model!r} not found in /models response")


def _context_window(entry: ModelEntry) -> int | None:
    n_ctx = entry.meta.get("n_ctx")
    if _positive_int(n_ctx):
        return n_ctx
    return entry.max_context_length if _positive_int(entry.max_context_length) else None


def _positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


__all__ = ["MODEL_FETCH_TIMEOUT_S", "HttpxModelCatalog", "ModelCatalogError", "ModelNotFoundError"]
