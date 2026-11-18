"""Travel planning values: what the travel specialist hands back to the orchestrator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class TravelResult:
    """A written trip proposal, or why there is none (the travel service did not answer)."""

    status: Literal["ok", "unavailable"]
    answer: str = ""
    detail: str | None = None
