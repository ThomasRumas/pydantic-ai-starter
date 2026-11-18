"""Correlation values attached to every log record emitted while a chat request runs."""

from __future__ import annotations

from contextvars import ContextVar

session_id_var: ContextVar[str | None] = ContextVar("session_id", default=None)
agent_var: ContextVar[str | None] = ContextVar("agent", default=None)
