from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from src.application.agent_configuration import AgentConfigurationView
from src.domain.agents import AGENT_ROLES, AgentRole
from src.domain.model_info import ModelMetadata
from src.presentation.http.api.schemas.agents import (
    AgentConfigurationItem,
    AgentConfigurationsResponse,
)

# shortcut: hypothesis build in this venv has no st.from_enum, sampled_from over the enum is equivalent.
ROLE_STRATEGY = st.lists(st.sampled_from(tuple(AgentRole)), unique=True)


def _view(role: AgentRole) -> AgentConfigurationView:
    return AgentConfigurationView(
        name=role.value,
        provider="https://provider.example/v1",
        default_model="default-model",
        models=[ModelMetadata("default-model", 4096)],
    )


@given(roles=ROLE_STRATEGY)
def test_from_domain_maps_every_view_field(roles: list[AgentRole]) -> None:
    response = AgentConfigurationsResponse.from_domain([_view(role) for role in roles])
    assert [agent.name for agent in response.agents] == [role.value for role in roles]
    for agent in response.agents:
        assert agent.provider == "https://provider.example/v1"
        assert agent.default_model == "default-model"
        assert [(model.id, model.context_size) for model in agent.models] == [
            ("default-model", 4096)
        ]


def test_wire_payload_is_named_by_agents() -> None:
    payload = AgentConfigurationsResponse.from_domain([_view(role) for role in AGENT_ROLES])
    assert list(payload.model_dump(mode="json")) == ["agents"]


def test_boundary_declares_the_expected_fields() -> None:
    assert list(AgentConfigurationsResponse.model_fields) == ["agents"]
    assert set(AgentConfigurationItem.model_fields) == {
        "name",
        "provider",
        "default_model",
        "models",
    }


def test_wire_payload_without_agents_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AgentConfigurationsResponse.model_validate({})
    with pytest.raises(ValidationError):
        AgentConfigurationsResponse.model_validate({"agentz": []})


def test_name_outside_the_wire_pattern_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AgentConfigurationsResponse.model_validate({"agents": [{"name": "Orchestrator"}]})


def test_credential_fields_are_not_on_the_wire() -> None:
    payload = AgentConfigurationsResponse.from_domain([_view(AgentRole.ORCHESTRATOR)])
    assert set(payload.model_dump(mode="json")["agents"][0]) == {
        "name",
        "provider",
        "default_model",
        "models",
    }
