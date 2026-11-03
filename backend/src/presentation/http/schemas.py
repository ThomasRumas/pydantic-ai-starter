"""HTTP response schemas."""

from pydantic import BaseModel, Field


class ModelInfoResponse(BaseModel):
    name: str = Field(min_length=1)
    context_size: int = Field(gt=0)
