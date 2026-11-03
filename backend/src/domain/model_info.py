"""Model metadata independent of provider and transport libraries."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelMetadata:
    name: str
    context_window: int | None = None
