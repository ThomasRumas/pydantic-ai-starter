"""Pydantic schema for frontend specialist events."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.delegation import DelegationEvent

EventName = Literal["start", "text", "tool", "complete", "failed", "cancelled"]


class DelegatedSpecialistEvent(BaseModel):
    """Strict browser-facing representation of a delegation event."""

    model_config = ConfigDict(extra="forbid", strict=True)

    specialist: Literal["web_research", "shopping", "travel"]
    invocation_id: str = Field(min_length=1)
    event: EventName
    text: str | None = None
    tool_name: str | None = Field(default=None, min_length=1)
    tool_call_id: str | None = Field(default=None, min_length=1)
    tool_state: (
        Literal["input-streaming", "input-available", "output-available", "output-error"] | None
    ) = None
    detail: str | None = None
    model: str | None = Field(default=None, min_length=1)
    context_size: int | None = Field(default=None, gt=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cache_read_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_event_fields(self) -> DelegatedSpecialistEvent:
        metadata = (self.model, self.context_size)
        if self.event == "start" and any(value is None for value in metadata):
            raise ValueError("start event requires model and context_size")
        if self.event != "start" and any(value is not None for value in metadata):
            raise ValueError("model and context_size are only valid for start events")
        usage = (self.input_tokens, self.output_tokens, self.cache_read_tokens, self.total_tokens)
        if self.event not in {"complete", "failed", "cancelled"}:
            if any(value is not None for value in usage):
                raise ValueError("token usage is only valid for terminal events")
        elif any(value is None for value in usage):
            raise ValueError("terminal event requires token usage")
        else:
            input_tokens = self.input_tokens
            output_tokens = self.output_tokens
            if input_tokens is None or output_tokens is None:
                raise ValueError("terminal event requires token usage")
            if self.total_tokens != input_tokens + output_tokens:
                raise ValueError("total_tokens must equal input_tokens plus output_tokens")
        tool = (self.tool_name, self.tool_call_id, self.tool_state)
        if self.event == "text":
            if not self.text:
                raise ValueError("text event requires text")
            if any(value is not None for value in tool):
                raise ValueError("tool fields are only valid for tool events")
        elif self.text is not None:
            raise ValueError("text is only valid for text events")
        elif self.event == "tool":
            if any(value is None for value in tool):
                raise ValueError("tool event requires tool_name, tool_call_id, and tool_state")
        elif any(value is not None for value in tool):
            raise ValueError("tool fields are only valid for tool events")
        if self.detail is not None and self.event not in {"tool", "failed"}:
            raise ValueError("detail is only valid for tool and failed events")
        return self

    @classmethod
    def from_domain(cls, event: DelegationEvent) -> DelegatedSpecialistEvent:
        if event.specialist.value not in {"web_research", "shopping", "travel"}:
            raise ValueError("orchestrator cannot be serialized as a specialist event")
        return cls(
            specialist=event.specialist.value,
            invocation_id=event.invocation_id,
            event=event.kind.value,
            text=event.text,
            tool_name=event.tool_name,
            tool_call_id=event.tool_call_id,
            tool_state=event.tool_state.value if event.tool_state else None,
            detail=event.detail,
            model=event.model,
            context_size=event.context_size,
            input_tokens=event.input_tokens,
            output_tokens=event.output_tokens,
            cache_read_tokens=event.cache_read_tokens,
            total_tokens=event.total_tokens,
        )
