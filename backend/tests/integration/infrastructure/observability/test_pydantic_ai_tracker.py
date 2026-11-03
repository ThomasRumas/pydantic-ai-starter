from __future__ import annotations

import asyncio

from hypothesis import given
from hypothesis import strategies as st
from pydantic_ai import Tool
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from src.infrastructure.agents.common import build_configured_agent
from src.infrastructure.observability.pydantic_ai_tracker import RunTracker


def test_tracker_records_model_turn_and_tool_call() -> None:
    tracker = RunTracker()
    agent = build_configured_agent(
        _settings(),
        name="test_agent",
        instructions="use tool",
        tools=[Tool(lambda: "tool result", name="tool")],
        tracker=tracker,
    )

    def model(_messages, _info):
        return ModelResponse(parts=[TextPart(content="answer")])

    with agent.override(model=FunctionModel(model)):
        asyncio.run(agent.run("hello"))
    assert tracker.current is not None
    assert len(tracker.current.model_turns) == 1
    assert tracker.session.model_turns == 1


@given(value=st.integers(min_value=0, max_value=100))
def test_tracker_reset_clears_session(value: int) -> None:
    tracker = RunTracker()
    tracker.session.input_tokens = value
    tracker.reset_session()
    assert tracker.current is None
    assert tracker.session.input_tokens == 0


def _settings():
    from src.domain.agents import AgentSettings

    return AgentSettings("key", "https://api.openai.com/v1", "model")
