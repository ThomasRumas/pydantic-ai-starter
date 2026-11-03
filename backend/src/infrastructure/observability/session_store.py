"""Process-local session metrics storage."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.domain.metrics import SessionMetrics


@dataclass(slots=True)
class InMemorySessionMetricsStore:
    _sessions: dict[str, SessionMetrics] = field(default_factory=dict)

    def get_or_create(self, session_id: str) -> SessionMetrics:
        return self._sessions.setdefault(session_id, SessionMetrics())

    def reset(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
