"""Model information payload boundary model."""

from typing import Annotated

from pydantic import BaseModel, Field

from src.application.model_info import ModelInfoResult


class ModelInfoResponse(BaseModel):
    name: Annotated[str, Field(min_length=1)]
    context_size: Annotated[int, Field(gt=0)]

    @classmethod
    def from_domain(cls, result: ModelInfoResult) -> ModelInfoResponse:
        return cls(name=result.name, context_size=result.context_size)
