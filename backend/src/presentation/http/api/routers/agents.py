"""Agent listing endpoint."""

from fastapi import APIRouter

from src.domain.agents import AGENT_ROLES
from src.presentation.http.api.schemas.agents import AgentNamesResponse


def create_agents_router() -> APIRouter:
    router = APIRouter()

    @router.get("/agents")
    def list_agents() -> AgentNamesResponse:
        return AgentNamesResponse.from_domain(AGENT_ROLES)

    return router
