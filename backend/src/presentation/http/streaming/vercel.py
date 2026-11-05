"""Vercel AI stream adapter for delegated specialist data."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any, cast

from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk
from starlette.requests import Request

from src.application.ports import RunObserver
from src.domain.delegation import DelegationEvent, DelegationEventKind
from src.presentation.http.streaming.schemas import DelegatedSpecialistEvent


class DelegationBroker:
    def __init__(self) -> None:
        self._queue: asyncio.Queue[DelegationEvent | None] = asyncio.Queue()
        self._active: dict[str, DelegationEvent] = {}
        self._closed = False

    async def publish(self, event: DelegationEvent) -> None:
        if self._closed:
            return
        await self._queue.put(event)
        if event.kind is DelegationEventKind.START:
            self._active[event.invocation_id] = event
        elif event.kind in {
            DelegationEventKind.COMPLETE,
            DelegationEventKind.FAILED,
            DelegationEventKind.CANCELLED,
        }:
            self._active.pop(event.invocation_id, None)

    async def next(self) -> DelegationEvent | None:
        return await self._queue.get()

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for start in self._active.values():
            await self._queue.put(
                DelegationEvent(
                    start.specialist,
                    start.invocation_id,
                    DelegationEventKind.CANCELLED,
                    input_tokens=0,
                    output_tokens=0,
                    cache_read_tokens=0,
                    total_tokens=0,
                )
            )
        self._active.clear()
        await self._queue.put(None)


class DelegationVercelAIAdapter(VercelAIAdapter):
    broker: DelegationBroker | None = None

    @classmethod
    async def from_request(
        cls,
        request: Request,
        **kwargs: Any,  # noqa: ANN401
    ) -> DelegationVercelAIAdapter:
        adapter = cast(DelegationVercelAIAdapter, await super().from_request(request, **kwargs))
        adapter.broker = getattr(request.state, "delegation_broker", None)
        return adapter

    def run_stream(self, **kwargs: Any) -> AsyncIterator[BaseChunk]:  # noqa: ANN401
        stream = super().run_stream(**kwargs)
        return _merge_stream(stream, self.broker) if self.broker is not None else stream


def session_metrics_chunk(
    observer: RunObserver | None,
) -> Callable[[object], AsyncIterator[DataChunk]] | None:
    """Map a run observer onto the SDK completion callback the adapter needs."""
    if observer is None:
        return None

    async def emit(_result: object) -> AsyncIterator[DataChunk]:
        session = observer.observe().session
        yield DataChunk(
            type="data-session-metrics",
            data={
                "input_tokens": session.input_tokens,
                "output_tokens": session.output_tokens,
                "cache_read_tokens": session.cached_tokens,
                "total_tokens": session.total_tokens,
            },
        )

    return emit


async def _merge_stream(
    stream: AsyncIterator[BaseChunk], broker: DelegationBroker
) -> AsyncIterator[BaseChunk]:
    base_task = asyncio.ensure_future(stream.__anext__())
    broker_task = asyncio.create_task(broker.next())
    try:
        while True:
            done, _ = await asyncio.wait(
                (base_task, broker_task), return_when=asyncio.FIRST_COMPLETED
            )
            if broker_task in done:
                event = broker_task.result()
                broker_task = asyncio.create_task(broker.next())
                if event is not None:
                    yield _specialist_chunk(event)
            if base_task not in done:
                continue
            try:
                yield base_task.result()
            except StopAsyncIteration:
                break
            base_task = asyncio.ensure_future(stream.__anext__())
        await _settle_task(broker_task)
        await broker.close()
        async for chunk in _drain_broker(broker):
            yield chunk
    except Exception, asyncio.CancelledError:
        await _settle_task(broker_task)
        await broker.close()
        async for chunk in _drain_broker(broker):
            yield chunk
        raise
    finally:
        await asyncio.gather(
            _settle_task(base_task), _settle_task(broker_task), return_exceptions=True
        )
        await _close_stream(stream)


async def _settle_task(task: asyncio.Task[object]) -> None:
    if not task.done():
        task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def _close_stream(stream: AsyncIterator[BaseChunk]) -> None:
    close = getattr(stream, "aclose", None)
    if close is not None:
        await close()


def _specialist_chunk(event: DelegationEvent) -> DataChunk:
    return DataChunk(
        type="data-delegated-specialist",
        data=DelegatedSpecialistEvent.from_domain(event).model_dump(exclude_none=True),
        transient=True,
    )


async def _drain_broker(broker: DelegationBroker) -> AsyncIterator[DataChunk]:
    while True:
        event = await broker.next()
        if event is None:
            return
        yield _specialist_chunk(event)
