"""Model metadata independent of provider and transport libraries."""

from dataclasses import dataclass

TEXT_MODALITIES: tuple[str, ...] = ("text",)


@dataclass(frozen=True, slots=True)
class ModelMetadata:
    name: str
    context_window: int | None = None
    input_modalities: tuple[str, ...] = TEXT_MODALITIES
    output_modalities: tuple[str, ...] = TEXT_MODALITIES
