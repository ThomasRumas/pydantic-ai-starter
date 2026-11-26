"""Tool availability rules of the orchestrator, derived from the conversation so far."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage, ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.tools import ToolDefinition

from src.domain.questions import MAX_QUESTION_ROUNDS

ASK_USER = "ask_user_questions"
SPECIALISTS = frozenset({"web_research", "shopping", "travel"})
# Two specialist calls per user message, whatever their arguments: a model may ask two different
# questions, and each call costs minutes of crawling. This cap is the only per-message guard.
MAX_SPECIALIST_CALLS = 2


def returned_tools(messages: Sequence[ModelMessage]) -> list[str]:
    """Names of the tools that returned since the user's last message, oldest first."""
    names: list[str] = []
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        names += [p.tool_name for p in reversed(message.parts) if isinstance(p, ToolReturnPart)]
        if any(isinstance(p, UserPromptPart) for p in message.parts):
            break
    return names[::-1]


def question_rounds(messages: Sequence[ModelMessage]) -> int:
    """Batches of questions asked in a row, without a specialist call in between."""
    rounds = 0
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if not isinstance(part, ToolReturnPart):
                continue
            if part.tool_name in SPECIALISTS:
                return rounds
            rounds += part.tool_name == ASK_USER
    return rounds


def select_tools(ctx: RunContext[Any], tool_defs: list[ToolDefinition]) -> list[ToolDefinition]:
    """Once questions were asked, or past the call limit, no tool is left: the model has to conclude."""
    done = returned_tools(ctx.messages)
    if ASK_USER in done:
        return []
    if sum(name in SPECIALISTS for name in done) >= MAX_SPECIALIST_CALLS:
        return []
    if question_rounds(ctx.messages) >= MAX_QUESTION_ROUNDS:
        return [tool for tool in tool_defs if tool.name != ASK_USER]
    return tool_defs
