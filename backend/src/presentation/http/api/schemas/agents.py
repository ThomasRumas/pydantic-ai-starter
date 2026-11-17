"""Agent administration payload boundary models."""

from collections.abc import Sequence
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from src.application.agent_configuration import AgentConfigurationView
from src.presentation.http.api.schemas.model_info import ModelInfoResponse

AgentNameField = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]*$")]


class AgentConfigurationItem(BaseModel):
    name: AgentNameField
    provider: Annotated[str, Field(min_length=1)]
    default_model: Annotated[str, Field(min_length=1)]
    models: list[ModelInfoResponse]


class AgentConfigurationsResponse(BaseModel):
    agents: list[AgentConfigurationItem]

    @classmethod
    def from_domain(cls, views: Sequence[AgentConfigurationView]) -> AgentConfigurationsResponse:
        return cls(
            agents=[
                AgentConfigurationItem(
                    name=view.name,
                    provider=view.provider,
                    default_model=view.default_model,
                    models=[
                        ModelInfoResponse(
                            id=model.name,
                            context_size=model.context_window,
                            input_modalities=list(model.input_modalities),
                            output_modalities=list(model.output_modalities),
                        )
                        for model in view.models
                    ],
                )
                for view in views
            ]
        )
