from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from src.application.delegation import delegate_to_specialist
from src.domain.agents import AgentRole, AgentSettings
from src.domain.delegation import DelegationEventKind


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


def _run(specialist, parent: Parent, events: list):
    async def sink(event) -> None:
        events.append(event)

    return asyncio.run(
        delegate_to_specialist(
            parent,
            "prompt",
            specialist,
            AgentRole.WEB_SEARCH,
            SETTINGS,
            sink,
            usage_factory=Usage,
            invocation_id_factory=lambda: "invocation-1",
            is_cancelled=lambda error: isinstance(error, asyncio.CancelledError),
            map_event=lambda role, invocation_id, event: None,
        )
    )


def test_delegation_emits_lifecycle_and_merges_usage() -> None:
    class Specialist:
        async def run(self, prompt, *, usage, event_stream_handler=None):
            usage.incr(Usage(input_tokens=2, output_tokens=3))
            return SimpleNamespace(output="answer")

    parent = Parent()
    events: list = []
    assert _run(Specialist(), parent, events) == "answer"
    assert [event.kind for event in events] == [
        DelegationEventKind.START,
        DelegationEventKind.COMPLETE,
    ]
    assert events[-1].total_tokens == 5
    assert parent.usage.total_tokens == 15


def test_delegation_emits_failure_and_merges_partial_usage() -> None:
    class Specialist:
        async def run(self, prompt, *, usage, event_stream_handler=None):
            usage.incr(Usage(input_tokens=2, output_tokens=1))
            raise RuntimeError("failed")

    parent = Parent()
    events: list = []
    with pytest.raises(RuntimeError, match="failed"):
        _run(Specialist(), parent, events)
    assert [event.kind for event in events] == [
        DelegationEventKind.START,
        DelegationEventKind.FAILED,
    ]
    assert events[-1].detail == "failed"
    assert parent.usage.total_tokens == 13


def test_delegation_emits_cancelled_and_reraises_cancellation() -> None:
    class Specialist:
        async def run(self, prompt, *, usage, event_stream_handler=None):
            usage.incr(Usage(input_tokens=1))
            raise asyncio.CancelledError()

    parent = Parent()
    events: list = []
    with pytest.raises(asyncio.CancelledError):
        _run(Specialist(), parent, events)
    assert [event.kind for event in events] == [
        DelegationEventKind.START,
        DelegationEventKind.CANCELLED,
    ]
    assert parent.usage.total_tokens == 11
