"""The data-session-metrics frame is mapped from the framework-neutral run outcome."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable

from hypothesis import given
from hypothesis import strategies as st
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from src.domain.metrics import SessionMetrics
from src.domain.run import RunOutcome
from src.presentation.http.streaming.vercel import session_metrics_chunk


class Observer:
    """Framework-neutral double: reports whatever session it was handed."""

    def __init__(self, session: SessionMetrics) -> None:
        self._session = session

    def observe(self) -> RunOutcome:
        return RunOutcome(self._session)


def _emitted(callback: Callable[[object], AsyncIterator[DataChunk]]) -> list[DataChunk]:
    async def collect() -> list[DataChunk]:
        return [chunk async for chunk in callback(None)]

    return asyncio.run(collect())


@given(
    input_tokens=st.integers(min_value=0, max_value=1_000_000),
    output_tokens=st.integers(min_value=0, max_value=1_000_000),
    cache_read_tokens=st.integers(min_value=0, max_value=1_000_000),
)
def test_generated_session_metrics_map_onto_the_chunk_unchanged(
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int,
) -> None:
    session = SessionMetrics(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cache_read_tokens,
    )
    callback = session_metrics_chunk(Observer(session))
    assert callback is not None
    chunks = _emitted(callback)

    assert [chunk.type for chunk in chunks] == ["data-session-metrics"]
    assert chunks[0].data == {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_tokens": cache_read_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def test_no_observer_means_no_completion_callback() -> None:
    assert session_metrics_chunk(None) is None


def test_observer_is_read_lazily_at_completion() -> None:
    session = SessionMetrics()
    callback = session_metrics_chunk(Observer(session))
    assert callback is not None
    session.output_tokens += 3  # counters mutate while the run streams
    chunks = _emitted(callback)
    assert chunks[0].data["output_tokens"] == 3
