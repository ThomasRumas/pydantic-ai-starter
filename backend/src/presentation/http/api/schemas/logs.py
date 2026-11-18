"""HTTP schema of the logs feed."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from src.domain.logs import LogEntry


class LogEntryMessage(BaseModel):
    """One backend log record as sent over the logs WebSocket."""

    seq: int
    timestamp: datetime
    level: Literal["debug", "info", "warning", "error", "critical"]
    logger: str
    message: str
    session_id: str | None = None
    agent: str | None = None

    @classmethod
    def from_domain(cls, entry: LogEntry) -> LogEntryMessage:
        return cls(
            seq=entry.seq,
            timestamp=entry.timestamp,
            level=entry.level.value,
            logger=entry.logger,
            message=entry.message,
            session_id=entry.session_id,
            agent=entry.agent,
        )
