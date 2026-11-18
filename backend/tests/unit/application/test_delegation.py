from __future__ import annotations

import asyncio

import pytest
from src.application.delegation import delegate_to_specialist
from src.application.log_context import agent_var
from src.domain.agents import AgentRole, AgentSettings
from src.domain.delegation import DelegationEventKind, ToolState


class Usage:
    def __init__(self, input_tokens: int = 0, output_tokens: int = 0) -> None:
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.cache_read_tokens = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def incr(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens


class Parent:
    def __init__(self) -> None:
        self.usage = Usage(input_tokens=10)


SETTINGS = AgentSettings("key", "https://provider.example/v1", "model", 8192)


def _run(pipeline, parent: Parent, events: list):
    async def sink(event) -> None:
        events.append(event)

    return asyncio.run(
        delegate_to_specialist(
            parent,
            AgentRole.WEB_RESEARCH,
            SETTINGS,
            sink,
            pipeline,
            usage_factory=Usage,
            invocation_id_factory=lambda: "invocation-1",
            is_cancelled=lambda error: isinstance(error, asyncio.CancelledError),
        )
    )


def test_delegation_emits_lifecycle_steps_and_merges_usage() -> None:
    async def pipeline(reporter, usage):
        async with reporter.step("search", "query"):
            usage.incr(Usage(input_tokens=2, output_tokens=3))
        return "answer"

    parent = Parent()
    events: list = []
    assert _run(pipeline, parent, events) == "answer"
    assert [event.kind for event in events] == [
        DelegationEventKind.START,
        DelegationEventKind.TOOL,
        DelegationEventKind.TOOL,
        DelegationEventKind.COMPLETE,
    ]
    assert [e.tool_state for e in events[1:3]] == [
        ToolState.INPUT_AVAILABLE,
        ToolState.OUTPUT_AVAILABLE,
    ]
    assert events[1].tool_call_id == events[2].tool_call_id
    assert events[1].detail == "query"
    assert events[-1].total_tokens == 5
    assert parent.usage.total_tokens == 15


def test_failed_step_is_reported_and_delegation_fails() -> None:
    async def pipeline(reporter, usage):
        usage.incr(Usage(input_tokens=2, output_tokens=1))
        async with reporter.step("synthesize"):
            raise RuntimeError("failed")

    parent = Parent()
    events: list = []
    with pytest.raises(RuntimeError, match="failed"):
        _run(pipeline, parent, events)
    assert [event.kind for event in events] == [
        DelegationEventKind.START,
        DelegationEventKind.TOOL,
        DelegationEventKind.TOOL,
        DelegationEventKind.FAILED,
    ]
    assert events[2].tool_state is ToolState.OUTPUT_ERROR
    assert events[-1].detail == "failed"
    assert parent.usage.total_tokens == 13


def test_delegation_emits_cancelled_and_reraises_cancellation() -> None:
    async def pipeline(reporter, usage):
        usage.incr(Usage(input_tokens=1))
        raise asyncio.CancelledError

    parent = Parent()
    events: list = []
    with pytest.raises(asyncio.CancelledError):
        _run(pipeline, parent, events)
    assert [event.kind for event in events] == [
        DelegationEventKind.START,
        DelegationEventKind.CANCELLED,
    ]
    assert parent.usage.total_tokens == 11


def test_agent_is_known_to_logs_during_the_run_only() -> None:
    seen: list[str | None] = []

    async def pipeline(reporter, usage):
        seen.append(agent_var.get())
        return

    _run(pipeline, Parent(), [])
    assert seen == ["web_research"]
    assert agent_var.get() is None
