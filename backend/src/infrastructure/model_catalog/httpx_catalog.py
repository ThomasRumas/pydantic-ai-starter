"""HTTPX adapter for OpenAI-compatible model catalog responses."""

from __future__ import annotations

import re
from typing import Any, TypeGuard

import httpx

from src.domain.agents import AgentSettings
from src.domain.errors import ModelCatalogError
from src.domain.model_info import TEXT_MODALITIES, ModelMetadata

MODEL_FETCH_TIMEOUT_S = 5.0
_CTX_SIZE = re.compile(r"--ctx-size(?:[= ])(\d+)")


class HttpxModelCatalog:
    """Query and translate a provider's ``/models`` endpoint."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
        if self._client is None:
            async with httpx.AsyncClient(timeout=MODEL_FETCH_TIMEOUT_S) as client:
                return await self._discover(settings, client)
        return await self._discover(settings, self._client)

    async def _discover(
        self, settings: AgentSettings, client: httpx.AsyncClient
    ) -> list[ModelMetadata]:
        try:
            response = await client.get(
                f"{settings.base_url.rstrip('/')}/models",
                headers={"Authorization": f"Bearer {settings.api_key}"},
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelCatalogError(str(exc)) from exc
        models: list[ModelMetadata] = []
        for entry in _entries(payload):
            model_id = _model_id(entry)
            if model_id is not None:
                models.append(_metadata(model_id, entry))
        return models


def _entries(payload: object) -> list[dict[str, Any]]:
    """Provider list under ``data`` or ``models``, unvalidated and kept in provider order."""
    if isinstance(payload, dict):
        for key in ("data", "models"):
            value = payload.get(key)
            if isinstance(value, list):
                return [entry for entry in value if isinstance(entry, dict)]
    return []


def _model_id(entry: dict[str, Any]) -> str | None:
    model_id = entry.get("id")
    return model_id if isinstance(model_id, str) and model_id else None


def _metadata(model_id: str, entry: dict[str, Any]) -> ModelMetadata:
    return ModelMetadata(
        name=model_id,
        context_window=_context_window(entry),
        input_modalities=_modalities(entry, "input_modalities"),
        output_modalities=_modalities(entry, "output_modalities"),
    )


def _context_window(entry: dict[str, Any]) -> int | None:
    n_ctx = _field(entry, "meta", "n_ctx")
    if _positive_int(n_ctx):
        return n_ctx
    args = _field(entry, "status", "args")
    if isinstance(args, list):
        args = " ".join(str(token) for token in args)
    # shortcut: llama.cpp reports its window only as a --ctx-size launch flag; upgrade when
    # providers expose meta.n_ctx.
    if isinstance(args, str):
        match = _CTX_SIZE.search(args)
        if match is not None and int(match[1]) > 0:
            return int(match[1])
    return None


def _modalities(entry: dict[str, Any], key: str) -> tuple[str, ...]:
    value = _field(entry, "architecture", key)
    if isinstance(value, list):
        modalities = tuple(item for item in value if isinstance(item, str))
        if modalities:
            return modalities
    return TEXT_MODALITIES


def _field(entry: dict[str, Any], parent: str, key: str) -> object:
    container = entry.get(parent)
    return container.get(key) if isinstance(container, dict) else None


def _positive_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


__all__ = ["MODEL_FETCH_TIMEOUT_S", "HttpxModelCatalog", "ModelCatalogError"]
