"""System prompts kept as Markdown in `backend/system_prompts/`, loaded by file name."""

from __future__ import annotations

from datetime import date, datetime
from functools import cache
from pathlib import Path

from src.domain.errors import ConfigError

PROMPTS_DIR = Path(__file__).resolve().parents[3] / "system_prompts"


@cache
def load_prompt(filename: str) -> str:
    """The prompt text of one agent; called when the agent is built, never at import time."""
    path = PROMPTS_DIR / filename
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ConfigError(f"system prompt unavailable: {path}") from exc


def current_date_instruction(today: date | None = None) -> str:
    """The date a model cannot know, so that "this Saturday" or "next month" means something."""
    day = today or datetime.now().astimezone().date()  # the server's local day
    return f"Today is {day:%A} {day.isoformat()}. Resolve relative dates from it; dates are YYYY-MM-DD."


def todays_date_instruction() -> str:
    """The instruction as an agent runs it: without parameters, which the SDK would take for a context."""
    return current_date_instruction()
