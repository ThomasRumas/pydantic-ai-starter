"""Delegation lifecycle values and invariants."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.domain.agents import AgentRole


class DelegationEventKind(StrEnum):
    START = "start"
    TEXT = "text"
    TOOL = "tool"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ToolState(StrEnum):
    INPUT_STREAMING = "input-streaming"
    INPUT_AVAILABLE = "input-available"
    OUTPUT_AVAILABLE = "output-available"
    OUTPUT_ERROR = "output-error"


@dataclass(frozen=True, slots=True)
class DelegationEvent:
    specialist: AgentRole
    invocation_id: str
    kind: DelegationEventKind
    text: str | None = None
    tool_name: str | None = None
    tool_call_id: str | None = None
    tool_state: ToolState | None = None
    detail: str | None = None
    model: str | None = None
    context_size: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    total_tokens: int | None = None

    def __post_init__(self) -> None:
        if self.specialist is AgentRole.ORCHESTRATOR:
            raise ValueError("orchestrator cannot be delegated to")
        if not self.invocation_id:
            raise ValueError("invocation_id must not be empty")
        self._validate_metadata()
        self._validate_usage()
        self._validate_content()
        if self.detail is not None and self.kind not in {
            DelegationEventKind.TOOL,
            DelegationEventKind.FAILED,
        }:
            raise ValueError("detail is only valid for tool and failed events")

    def _validate_metadata(self) -> None:
        values = (self.model, self.context_size)
        if self.kind is DelegationEventKind.START and any(value is None for value in values):
            raise ValueError("start event requires model and context_size")
        if self.kind is not DelegationEventKind.START and any(
            value is not None for value in values
        ):
            raise ValueError("model and context_size are only valid for start events")

    def _validate_usage(self) -> None:
        usage = (self.input_tokens, self.output_tokens, self.cache_read_tokens, self.total_tokens)
        terminal = {
            DelegationEventKind.COMPLETE,
            DelegationEventKind.FAILED,
            DelegationEventKind.CANCELLED,
        }
        if self.kind not in terminal:
            if any(value is not None for value in usage):
                raise ValueError("token usage is only valid for terminal events")
            return
        if any(value is None for value in usage):
            raise ValueError("terminal event requires token usage")
        input_tokens = self.input_tokens
        output_tokens = self.output_tokens
        if input_tokens is None or output_tokens is None:
            raise ValueError("terminal event requires token usage")
        if self.total_tokens != input_tokens + output_tokens:
            raise ValueError("total_tokens must equal input_tokens plus output_tokens")

    def _validate_content(self) -> None:
        tool = (self.tool_name, self.tool_call_id, self.tool_state)
        if self.kind is DelegationEventKind.TEXT:
            if not self.text:
                raise ValueError("text event requires text")
            if any(value is not None for value in tool):
                raise ValueError("tool fields are only valid for tool events")
            return
        if self.text is not None:
            raise ValueError("text is only valid for text events")
        if self.kind is DelegationEventKind.TOOL:
            if any(value is None for value in tool):
                raise ValueError("tool event requires tool_name, tool_call_id, and tool_state")
            return
        if any(value is not None for value in tool):
            raise ValueError("tool fields are only valid for tool events")


@dataclass(frozen=True, slots=True)
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens
