"""Backend log entries as the administration surface sees them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class LogLevel(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class LogEntry:
    seq: int
    timestamp: datetime
    level: LogLevel
    logger: str
    message: str
    session_id: str | None = None
    agent: str | None = None
