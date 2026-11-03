"""Agent listing endpoint."""

from fastapi import APIRouter

from src.domain.agents import AGENT_ROLES

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("")
def agents() -> dict[str, list[str]]:
    return {"agents": [role.value for role in AGENT_ROLES]}
