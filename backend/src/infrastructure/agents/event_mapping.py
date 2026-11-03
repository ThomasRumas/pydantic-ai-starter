"""Translate Pydantic AI stream events into domain delegation events."""

from __future__ import annotations

from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartDeltaEvent,
    PartStartEvent,
    RetryPromptPart,
    TextPart,
    TextPartDelta,
    ToolCallPart,
    ToolCallPartDelta,
    ToolReturnPart,
)

from src.domain.agents import AgentRole
from src.domain.delegation import DelegationEvent, DelegationEventKind, ToolState


def native_event_to_domain_event(
    specialist: AgentRole,
    invocation_id: str,
    event: object,
) -> DelegationEvent | None:
    if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
        return (
            DelegationEvent(
                specialist, invocation_id, DelegationEventKind.TEXT, text=event.part.content
            )
            if event.part.content
            else None
        )
    if isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
        return (
            DelegationEvent(
                specialist, invocation_id, DelegationEventKind.TEXT, text=event.delta.content_delta
            )
            if event.delta.content_delta
            else None
        )
    if isinstance(event, PartStartEvent) and isinstance(event.part, ToolCallPart):
        return DelegationEvent(
            specialist,
            invocation_id,
            DelegationEventKind.TOOL,
            tool_name=event.part.tool_name,
            tool_call_id=event.part.tool_call_id,
            tool_state=ToolState.INPUT_STREAMING,
        )
    if isinstance(event, PartDeltaEvent) and isinstance(event.delta, ToolCallPartDelta):
        if not event.delta.tool_call_id or not event.delta.tool_name_delta:
            return None
        return DelegationEvent(
            specialist,
            invocation_id,
            DelegationEventKind.TOOL,
            tool_name=event.delta.tool_name_delta,
            tool_call_id=event.delta.tool_call_id,
            tool_state=ToolState.INPUT_STREAMING,
            detail=event.delta.args_delta if isinstance(event.delta.args_delta, str) else None,
        )
    if isinstance(event, FunctionToolCallEvent):
        return DelegationEvent(
            specialist,
            invocation_id,
            DelegationEventKind.TOOL,
            tool_name=event.part.tool_name,
            tool_call_id=event.part.tool_call_id,
            tool_state=ToolState.INPUT_AVAILABLE,
        )
    if isinstance(event, FunctionToolResultEvent):
        part = event.part
        if not part.tool_name or not part.tool_call_id:
            return None
        failed = isinstance(part, RetryPromptPart) or (
            isinstance(part, ToolReturnPart) and part.outcome != "success"
        )
        detail = (
            part.model_response_str(wrap_if_error=False)
            if isinstance(part, ToolReturnPart) and failed
            else str(part.content)
            if isinstance(part, RetryPromptPart)
            else None
        )
        return DelegationEvent(
            specialist,
            invocation_id,
            DelegationEventKind.TOOL,
            tool_name=part.tool_name,
            tool_call_id=part.tool_call_id,
            tool_state=ToolState.OUTPUT_ERROR if failed else ToolState.OUTPUT_AVAILABLE,
            detail=detail,
        )
    return None
