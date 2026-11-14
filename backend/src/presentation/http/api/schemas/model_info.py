"""Model catalog payload boundary models."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated

from pydantic import BaseModel, Field

from src.domain.model_info import ModelMetadata


class ModelInfoResponse(BaseModel):
    id: Annotated[str, Field(min_length=1)]
    context_size: Annotated[int | None, Field(gt=0)]
    input_modalities: list[str]
    output_modalities: list[str]


class ModelsInfoResponse(BaseModel):
    models: list[ModelInfoResponse]
    active_model: Annotated[str, Field(min_length=1)]
    max_upload_bytes: Annotated[int, Field(gt=0)]

    @classmethod
    def from_domain(
        cls, models: Sequence[ModelMetadata], active_model: str, max_upload_bytes: int
    ) -> ModelsInfoResponse:
        return cls(
            models=[
                ModelInfoResponse(
                    id=model.name,
                    context_size=model.context_window,
                    input_modalities=list(model.input_modalities),
                    output_modalities=list(model.output_modalities),
                )
                for model in models
            ],
            active_model=active_model,
            max_upload_bytes=max_upload_bytes,
        )
