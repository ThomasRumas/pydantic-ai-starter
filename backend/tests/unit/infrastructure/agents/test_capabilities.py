from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from pydantic_ai import RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.test import TestModel
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import RunUsage
from src.domain.questions import MAX_QUESTION_ROUNDS
from src.infrastructure.agents.capabilities import (
    ASK_USER,
    MAX_SPECIALIST_CALLS,
    question_rounds,
    returned_tools,
    select_tools,
)

TOOLS = [ToolDefinition(name=n) for n in (ASK_USER, "web_research", "shopping", "travel")]


def user() -> ModelMessage:
    return ModelRequest(parts=[UserPromptPart("hi")])


def returned(*names: str) -> ModelMessage:
    return ModelRequest(parts=[ToolReturnPart(n, "ok", f"id-{i}") for i, n in enumerate(names)])


def names(messages: list[ModelMessage]) -> list[str]:
    ctx = RunContext(deps=None, model=TestModel(), usage=RunUsage(), messages=messages)
    return [t.name for t in select_tools(ctx, TOOLS)]


def test_every_tool_is_available_at_the_start() -> None:
    assert names([user()]) == [ASK_USER, "web_research", "shopping", "travel"]


def test_the_questions_tool_name_is_the_one_the_browser_part_type_carries() -> None:
    assert ASK_USER == "ask_user_questions"


def test_no_tool_is_left_once_two_specialists_answered_in_one_message() -> None:
    assert names([user(), returned("web_research", "shopping")]) == []


def test_no_tool_is_left_once_questions_were_asked_in_this_run() -> None:
    assert names([user(), ModelResponse(parts=[]), returned(ASK_USER)]) == []


def test_no_tool_is_left_past_the_specialist_call_limit() -> None:
    history = [user(), returned(*["shopping"] * MAX_SPECIALIST_CALLS)]
    assert names(history) == []
    assert names([user(), returned("shopping")]) != []


def test_questions_are_capped_after_two_rounds_without_a_specialist() -> None:
    rounds = [returned(ASK_USER), user()] * MAX_QUESTION_ROUNDS
    assert names([*rounds, user()]) == ["web_research", "shopping", "travel"]


def test_a_specialist_call_resets_the_question_rounds() -> None:
    history = [returned(ASK_USER), user(), returned("shopping"), user(), returned(ASK_USER), user()]
    assert question_rounds(history) == 1


@given(st.lists(st.sampled_from([ASK_USER, "shopping", "web_research", "travel"]), max_size=8))
def test_question_rounds_never_exceed_the_asks_since_the_last_specialist(calls: list[str]) -> None:
    history = [returned(c) for c in calls]
    expected = 0
    for call in reversed(calls):
        if call == ASK_USER:
            expected += 1
        else:
            break
    assert question_rounds(history) == expected


def test_returned_tools_only_look_since_the_last_user_message() -> None:
    history = [user(), returned("shopping"), user(), returned("web_research")]
    assert returned_tools(history) == ["web_research"]
