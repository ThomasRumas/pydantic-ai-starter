from __future__ import annotations

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from src.domain.agents import AGENT_ROLES, AgentRole
from src.presentation.http.api.schemas.agents import AgentNamesResponse

# shortcut: hypothesis build in this venv has no st.from_enum, sampled_from over the enum is equivalent.
ROLE_STRATEGY = st.lists(st.sampled_from(tuple(AgentRole)), unique=True)


@given(roles=ROLE_STRATEGY)
def test_from_domain_round_trips_to_wire_names(roles: list[AgentRole]) -> None:
    response = AgentNamesResponse.from_domain(roles)
    assert response.agents == [role.value for role in roles]
    assert json.loads(response.model_dump_json()) == {"agents": [role.value for role in roles]}


def test_from_domain_maps_every_builtin_role() -> None:
    assert AgentNamesResponse.from_domain(AGENT_ROLES).model_dump(mode="json") == {
        "agents": ["orchestrator", "web_search", "custom_tools"]
    }


def test_wire_key_is_named_agents() -> None:
    payload = AgentNamesResponse.from_domain(AGENT_ROLES).model_dump(mode="json")
    assert list(payload) == ["agents"]
    assert payload["agents"] == [role.value for role in AgentRole]


def test_boundary_declares_only_the_agents_field() -> None:
    assert list(AgentNamesResponse.model_fields) == ["agents"]


def test_wire_payload_without_agents_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AgentNamesResponse.model_validate({})
    with pytest.raises(ValidationError):
        AgentNamesResponse.model_validate({"agentz": ["orchestrator"]})


def test_name_outside_the_wire_pattern_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AgentNamesResponse(agents=["Orchestrator"])
    with pytest.raises(ValidationError):
        AgentNamesResponse(agents=["not-an-agent"])
