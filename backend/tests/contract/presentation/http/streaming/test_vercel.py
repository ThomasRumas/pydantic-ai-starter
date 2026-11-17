from __future__ import annotations

import asyncio

import anyio
import pytest
from pydantic import ValidationError
from pydantic_ai.messages import PartDeltaEvent, TextPartDelta
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk
from src.domain.agents import AgentRole
from src.domain.delegation import DelegationEvent, DelegationEventKind
from src.infrastructure.agents.event_mapping import native_event_to_domain_event
from src.presentation.http.streaming.schemas import DelegatedSpecialistEvent
from src.presentation.http.streaming.vercel import (
    DelegationBroker,
    DelegationVercelAIAdapter,
)

_STOP = object()


def start_event(
    invocation_id: str = "invocation-1", *, specialist: AgentRole | str = AgentRole.WEB_SEARCH
) -> DelegationEvent:
    specialist = AgentRole(specialist)
    return DelegationEvent(
        specialist=specialist,
        invocation_id=invocation_id,
        kind=DelegationEventKind.START,
        model="specialist-model",
        context_size=8192,
    )


class CleanupProbeBroker(DelegationBroker):
    def __init__(self) -> None:
        super().__init__()
        self.active_reads = 0
        self.read_started = asyncio.Event()

    async def next(self) -> DelegationEvent | None:
        self.active_reads += 1
        self.read_started.set()
        try:
            return await super().next()
        finally:
            await asyncio.sleep(0)
            self.active_reads -= 1


class CleanupProbeStream:
    def __init__(
        self,
        outcomes: list[BaseChunk | BaseException | object],
        broker: CleanupProbeBroker,
    ) -> None:
        self._outcomes = outcomes
        self._broker = broker
        self._blocked = asyncio.Event()
        self.read_started = asyncio.Event()
        self.active_reads = 0
        self.closed = False
        self.close_active_reads: tuple[int, int] | None = None

    def __aiter__(self) -> CleanupProbeStream:
        return self

    async def __anext__(self) -> BaseChunk:
        self.active_reads += 1
        self.read_started.set()
        try:
            if not self._outcomes:
                await self._blocked.wait()
                raise AssertionError("blocked stream unexpectedly resumed")
            outcome = self._outcomes.pop(0)
            if outcome is _STOP:
                raise StopAsyncIteration
            if isinstance(outcome, BaseException):
                raise outcome
            assert isinstance(outcome, DataChunk)
            return outcome
        finally:
            await asyncio.sleep(0)
            self.active_reads -= 1

    async def aclose(self) -> None:
        self.close_active_reads = (self.active_reads, self._broker.active_reads)
        if any(self.close_active_reads):
            raise RuntimeError("aclose(): asynchronous generator is already running")
        self.closed = True


def install_probe_stream(
    monkeypatch: pytest.MonkeyPatch,
    broker: CleanupProbeBroker,
    outcomes: list[BaseChunk | BaseException | object],
) -> CleanupProbeStream:
    stream = CleanupProbeStream(outcomes, broker)

    def run_stream(_adapter: object, **_kwargs: object) -> CleanupProbeStream:
        return stream

    monkeypatch.setattr(VercelAIAdapter, "run_stream", run_stream)
    return stream


def test_event_payload_is_strictly_validated() -> None:
    assert start_event()
    with pytest.raises(ValidationError):
        DelegatedSpecialistEvent(
            specialist="web_search", invocation_id="invocation-1", event="text"
        )
    with pytest.raises(ValidationError):
        DelegatedSpecialistEvent.model_validate(
            {
                "specialist": "web_search",
                "invocation_id": "invocation-1",
                "event": "start",
                "model": "model",
                "context_size": 1,
                "unknown": True,
            }
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"event": "start", "model": "model"},
        {"event": "start", "model": "model", "context_size": 0},
        {"event": "text", "text": "x", "model": "model"},
        {"event": "text", "text": "x", "tool_name": "search"},
        {
            "event": "tool",
            "text": "x",
            "tool_name": "search",
            "tool_call_id": "call-1",
            "tool_state": "output-available",
        },
        {
            "event": "complete",
            "input_tokens": 1,
            "output_tokens": 2,
            "cache_read_tokens": 0,
        },
        {
            "event": "complete",
            "input_tokens": -1,
            "output_tokens": 2,
            "cache_read_tokens": 0,
            "total_tokens": 1,
        },
        {
            "event": "complete",
            "input_tokens": 1,
            "output_tokens": 2,
            "cache_read_tokens": 0,
            "total_tokens": 4,
        },
    ],
)
def test_event_payload_rejects_invalid_metadata_and_usage(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        DelegatedSpecialistEvent.model_validate(
            {"specialist": "web_search", "invocation_id": "invocation-1", **payload}
        )


def test_native_text_delta_maps_without_fabricating_events() -> None:
    event = PartDeltaEvent(index=0, delta=TextPartDelta(content_delta="hello"))
    payload = native_event_to_domain_event(AgentRole.WEB_SEARCH, "invocation-1", event)
    assert payload is not None
    assert DelegatedSpecialistEvent.from_domain(payload).model_dump(exclude_none=True) == {
        "specialist": "web_search",
        "invocation_id": "invocation-1",
        "event": "text",
        "text": "hello",
    }
    assert native_event_to_domain_event(AgentRole.WEB_SEARCH, "invocation-1", object()) is None


@pytest.mark.anyio
async def test_broker_preserves_order_and_closes_active_specialists() -> None:
    broker = DelegationBroker()
    await broker.publish(start_event())
    await broker.publish(
        DelegationEvent(AgentRole.WEB_SEARCH, "invocation-1", DelegationEventKind.TEXT, text="x")
    )
    await broker.close()

    first = await broker.next()
    second = await broker.next()
    third = await broker.next()
    assert first is not None and first.kind is DelegationEventKind.START
    assert second is not None and second.kind is DelegationEventKind.TEXT
    assert third is not None and third.kind is DelegationEventKind.CANCELLED
    assert third.invocation_id == "invocation-1"
    assert DelegatedSpecialistEvent.from_domain(third).model_dump(
        include={"input_tokens", "output_tokens", "cache_read_tokens", "total_tokens"}
    ) == {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "total_tokens": 0,
    }
    assert broker._closed


@pytest.mark.anyio
async def test_broker_tracks_repeated_specialist_invocations_independently() -> None:
    broker = DelegationBroker()
    await broker.publish(start_event("first"))
    await broker.publish(start_event("second"))
    await broker.publish(
        DelegationEvent(
            specialist=AgentRole.WEB_SEARCH,
            invocation_id="first",
            kind=DelegationEventKind.COMPLETE,
            input_tokens=3,
            output_tokens=2,
            cache_read_tokens=1,
            total_tokens=5,
        )
    )
    await broker.close()

    events = [
        await broker.next(),
        await broker.next(),
        await broker.next(),
        await broker.next(),
    ]
    assert [(event.invocation_id, event.kind.value) for event in events if event is not None] == [
        ("first", "start"),
        ("second", "start"),
        ("first", "complete"),
        ("second", "cancelled"),
    ]


@pytest.mark.anyio
async def test_adapter_merges_standard_chunks_and_terminal_specialist_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = object.__new__(DelegationVercelAIAdapter)
    broker = CleanupProbeBroker()
    adapter.broker = broker
    stream = install_probe_stream(
        monkeypatch,
        broker,
        [DataChunk(type="data-standard", data={"answer": True}), _STOP],
    )
    await broker.publish(start_event())

    chunks = [chunk async for chunk in adapter.run_stream()]

    assert any(isinstance(chunk, DataChunk) and chunk.type == "data-standard" for chunk in chunks)
    specialist_chunks = [
        chunk
        for chunk in chunks
        if isinstance(chunk, DataChunk) and chunk.type == "data-delegated-specialist"
    ]
    assert [chunk.data["event"] for chunk in specialist_chunks] == [
        "start",
        "cancelled",
    ]
    assert all(chunk.transient is True for chunk in specialist_chunks)
    assert stream.closed
    assert stream.close_active_reads == (0, 0)


@pytest.mark.anyio
async def test_adapter_closes_active_specialist_on_primary_stream_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = object.__new__(DelegationVercelAIAdapter)
    broker = CleanupProbeBroker()
    adapter.broker = broker
    stream = install_probe_stream(monkeypatch, broker, [RuntimeError("stream failed")])
    await broker.publish(start_event(specialist="custom_tools"))

    chunks: list[BaseChunk] = []
    with pytest.raises(RuntimeError, match="stream failed"):
        async for chunk in adapter.run_stream():
            chunks.append(chunk)

    assert broker._closed
    specialist_chunks = [
        chunk
        for chunk in chunks
        if isinstance(chunk, DataChunk) and chunk.type == "data-delegated-specialist"
    ]
    assert [chunk.data["event"] for chunk in specialist_chunks] == [
        "start",
        "cancelled",
    ]
    assert all(chunk.transient is True for chunk in specialist_chunks)
    assert stream.closed
    assert stream.close_active_reads == (0, 0)


@pytest.mark.anyio
async def test_adapter_settles_in_flight_reads_when_response_task_is_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = object.__new__(DelegationVercelAIAdapter)
    broker = CleanupProbeBroker()
    adapter.broker = broker
    stream = install_probe_stream(monkeypatch, broker, [])
    await broker.publish(start_event())
    merged = adapter.run_stream()

    start_chunk = await anext(merged)
    assert isinstance(start_chunk, DataChunk)
    assert start_chunk.type == "data-delegated-specialist"
    assert start_chunk.data["event"] == "start"

    broker.read_started.clear()
    response_task = asyncio.ensure_future(anext(merged))
    await broker.read_started.wait()
    await stream.read_started.wait()
    response_task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await response_task
    await asyncio.sleep(0.05)  # the detached settle-close unwinds outside the cancelled task

    assert broker._closed
    assert stream.closed
    assert stream.close_active_reads == (0, 0)


@pytest.mark.anyio
async def test_adapter_aborts_the_upstream_run_when_the_scope_recancels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Emulates Starlette's collapsing task group on client disconnect: the scope re-injects
    # cancellation into the response task until it unwinds, and asyncio tasks spawned inside
    # it are not tracked. The SDK run must still be aborted, not orphaned to completion.
    adapter = object.__new__(DelegationVercelAIAdapter)
    broker = CleanupProbeBroker()
    adapter.broker = broker
    stream = install_probe_stream(monkeypatch, broker, [])
    await broker.publish(start_event())

    async def respond() -> None:
        async for _ in adapter.run_stream():
            pass

    async with anyio.create_task_group() as task_group:
        task_group.start_soon(respond)
        await anyio.sleep(0.05)
        task_group.cancel_scope.cancel()
    await asyncio.sleep(0.05)

    assert stream.closed  # aclose ran: the provider-backed read was aborted, not left running
    assert stream.close_active_reads == (0, 0)
    assert broker._closed
