"""Backend log streaming use case."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass

from src.application.ports import LogStream
from src.domain.logs import LogEntry


@dataclass(frozen=True, slots=True)
class StreamLogs:
    """Recent entries first, then every new one, until the caller stops iterating."""

    stream: LogStream
    history: int = 500

    async def execute(self) -> AsyncIterator[LogEntry]:
        subscription = self.stream.subscribe(self.history)
        try:
            for entry in subscription.history:
                yield entry
            async for entry in subscription:
                yield entry
        finally:
            subscription.close()
