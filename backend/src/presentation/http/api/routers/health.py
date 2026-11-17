"""Liveness probe endpoint."""

from fastapi import APIRouter

from src.presentation.http.api.schemas.health import HEALTHY, HealthResponse


def create_health_router() -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    def health() -> HealthResponse:
        return HEALTHY

    return router
