"""Agent listing payload boundary model."""

from collections.abc import Iterable
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from src.domain.agents import AgentRole

AgentNameField = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]*$")]


class AgentNamesResponse(BaseModel):
    agents: list[AgentNameField]

    @classmethod
    def from_domain(cls, roles: Iterable[AgentRole]) -> AgentNamesResponse:
        return cls(agents=[role.value for role in roles])
