"""Agent listing endpoint."""

from fastapi import APIRouter

from src.domain.agents import AGENT_ROLES


def create_agents_router() -> APIRouter:
    router = APIRouter()

    @router.get("/agents")
    def list_agents() -> dict[str, list[str]]:
        return {"agents": [role.value for role in AGENT_ROLES]}

    return router
