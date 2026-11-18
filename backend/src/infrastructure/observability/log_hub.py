"""In-process log hub: a bounded history plus live fan-out to subscribers (the logs screen)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from src.application.log_context import agent_var, session_id_var
from src.domain.logs import LogEntry, LogLevel

DEFAULT_CAPACITY = 1000
DEFAULT_QUEUE_SIZE = 500


class ContextFilter(logging.Filter):
    """Stamp every record with the chat session and agent that were running when it was emitted."""

    def filter(self, record: logging.LogRecord) -> bool:
        session_id, agent = session_id_var.get(), agent_var.get()
        record.session_id = session_id
        record.agent = agent
        parts = [
            f"session={session_id[:8]}" if session_id else "",
            f"agent={agent}" if agent else "",
        ]
        context = " ".join(p for p in parts if p)
        record.context = f" [{context}]" if context else ""
        return True


class LogSubscription:
    """History snapshot, then the entries logged after it; slow readers lose the oldest entries."""

    def __init__(self, hub: LogHub, history: list[LogEntry], queue_size: int) -> None:
        self._hub = hub
        self.history = history
        self._last_seq = history[-1].seq if history else 0
        self._queue: asyncio.Queue[LogEntry] = asyncio.Queue(queue_size)

    def push(self, entry: LogEntry) -> None:
        if entry.seq <= self._last_seq:
            return  # already in the history snapshot
        if self._queue.full():
            self._queue.get_nowait()
        self._queue.put_nowait(entry)

    def __aiter__(self) -> AsyncIterator[LogEntry]:
        return self._entries()

    async def _entries(self) -> AsyncIterator[LogEntry]:
        while True:
            yield await self._queue.get()

    def close(self) -> None:
        self._hub.unsubscribe(self)


class LogHub(logging.Handler):
    """A logging handler that keeps the last records and streams the new ones to subscribers."""

    def __init__(
        self, capacity: int = DEFAULT_CAPACITY, queue_size: int = DEFAULT_QUEUE_SIZE
    ) -> None:
        super().__init__()
        self.addFilter(ContextFilter())
        self._buffer: deque[LogEntry] = deque(maxlen=capacity)
        self._queue_size = queue_size
        self._subscribers: set[LogSubscription] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._seq = 0

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Records may come from worker threads: they are handed to subscribers on this loop."""
        self._loop = loop

    def emit(self, record: logging.LogRecord) -> None:
        try:
            entry = self._entry(record)
        except Exception:
            self.handleError(record)
            return
        self._buffer.append(entry)
        loop = self._loop
        if loop is not None and not loop.is_closed():
            with contextlib.suppress(
                RuntimeError
            ):  # loop shutting down: the entry stays in the history
                loop.call_soon_threadsafe(self._dispatch, entry)

    def _entry(self, record: logging.LogRecord) -> LogEntry:
        self._seq += 1  # emit runs under the handler lock
        message = record.getMessage()
        if record.exc_info:
            message = f"{message}\n{logging.Formatter().formatException(record.exc_info)}"
        try:
            level = LogLevel(record.levelname.lower())
        except ValueError:
            level = LogLevel.INFO
        return LogEntry(
            seq=self._seq,
            timestamp=datetime.fromtimestamp(record.created, tz=UTC),
            level=level,
            logger=record.name,
            message=message,
            session_id=getattr(record, "session_id", None),
            agent=getattr(record, "agent", None),
        )

    def _dispatch(self, entry: LogEntry) -> None:
        for subscription in list(self._subscribers):
            subscription.push(entry)

    def subscribe(self, history: int) -> LogSubscription:
        self.acquire()
        try:
            snapshot = list(self._buffer)[-history:] if history > 0 else []
        finally:
            self.release()
        subscription = LogSubscription(self, snapshot, self._queue_size)
        self._subscribers.add(subscription)
        return subscription

    def unsubscribe(self, subscription: LogSubscription) -> None:
        self._subscribers.discard(subscription)
