"""Composed API router factory: the only place routers are assembled."""

from __future__ import annotations

from fastapi import APIRouter

from src.presentation.http.api.routers.agents import create_agents_router
from src.presentation.http.api.routers.chat import create_chat_router
from src.presentation.http.api.routers.logs import create_logs_router
from src.presentation.http.api.routers.model_info import create_model_info_router


def create_api_router() -> APIRouter:
    api_router = APIRouter()
    api_router.include_router(create_agents_router(), tags=["agents"])
    api_router.include_router(create_chat_router(), tags=["chat"])
    api_router.include_router(create_logs_router(), tags=["logs"])
    api_router.include_router(create_model_info_router(), tags=["model-info"])
    return api_router
