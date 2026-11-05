"""Framework-neutral observation of a completed agent run."""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.metrics import SessionMetrics


@dataclass(frozen=True, slots=True)
class RunOutcome:
    """What a finished run means to the business: the session it observed."""

    session: SessionMetrics
