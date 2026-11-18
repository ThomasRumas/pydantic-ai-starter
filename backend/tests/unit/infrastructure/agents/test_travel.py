from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.toolsets import FunctionToolset
from pydantic_ai.usage import RunUsage
from src.application.progress import StepReporter
from src.domain.agents import AgentRole
from src.domain.delegation import DelegationEvent, ToolState
from src.infrastructure.agents import travel
from src.infrastructure.agents.travel import (
    MAX_LIST_ITEMS,
    MAX_RESULT_CHARS,
    MAX_TOOL_CALLS,
    PydanticAITravelPlanner,
    is_travel_tool,
    shrink_result,
    tool_call_hook,
)

URL = "http://trvl.test:8080/mcp"
json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=20),
    lambda children: (
        st.lists(children, max_size=12)
        | st.dictionaries(st.text(min_size=1, max_size=6), children, max_size=6)
    ),
    max_leaves=40,
)


def reporter_with(events: list[DelegationEvent]) -> StepReporter:
    async def sink(event: DelegationEvent) -> None:
        events.append(event)

    return StepReporter(AgentRole.TRAVEL, "invocation-1", sink)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def context() -> RunContext[Any]:
    return RunContext(deps=None, model=TestModel(), usage=RunUsage())


@given(st.text(max_size=30))
def test_only_the_listed_tools_are_exposed(name: str) -> None:
    assert is_travel_tool(name) == (name in travel.TRAVEL_TOOLS)


def test_the_planning_tools_are_exposed_and_the_state_writing_ones_are_not() -> None:
    assert {"search_flights", "search_accommodations", "get_weather"} <= travel.TRAVEL_TOOLS
    assert not travel.TRAVEL_TOOLS & {"update_preferences", "watch_price", "add_booking"}


@given(json_values)
def test_a_shrunk_result_is_always_bounded_text(value: Any) -> None:
    text = shrink_result(value)
    assert isinstance(text, str)
    assert len(text) <= MAX_RESULT_CHARS + len("... [truncated]")


@given(st.lists(st.integers(), min_size=MAX_LIST_ITEMS + 1, max_size=40))
def test_only_the_best_rows_of_a_list_are_kept_and_the_rest_is_counted(rows: list[int]) -> None:
    kept = json.loads(shrink_result({"flights": rows, "count": len(rows)}))
    assert kept["flights"] == rows[:MAX_LIST_ITEMS]
    assert kept["flights_omitted"] == len(rows) - MAX_LIST_ITEMS
    assert kept["count"] == len(rows)


@given(st.lists(st.integers(), max_size=MAX_LIST_ITEMS))
def test_a_short_result_is_left_as_it_is(rows: list[int]) -> None:
    assert json.loads(shrink_result({"flights": rows})) == {"flights": rows}


def test_an_oversized_result_is_cut_and_says_so() -> None:
    text = shrink_result({"summary": "x" * (MAX_RESULT_CHARS * 2)})
    assert text.endswith("[truncated]")


def test_a_tool_call_is_a_step_and_returns_the_shrunk_result() -> None:
    events: list[DelegationEvent] = []
    seen: list[tuple[str, dict[str, Any]]] = []

    async def call_tool(name: str, args: dict[str, Any], **_: Any) -> Any:
        seen.append((name, args))
        return {"flights": list(range(20))}

    hook = tool_call_hook(reporter_with(events))
    result = run(hook(context(), call_tool, "search_flights", {"origin": "CDG", "date": None}))

    assert seen == [("search_flights", {"origin": "CDG", "date": None})]
    assert json.loads(result)["flights_omitted"] == 20 - MAX_LIST_ITEMS
    assert [(e.tool_name, e.tool_state, e.detail) for e in events] == [
        ("search_flights", ToolState.INPUT_AVAILABLE, "origin=CDG"),
        ("search_flights", ToolState.OUTPUT_AVAILABLE, None),
    ]


def test_a_failing_tool_is_reported_to_the_model_instead_of_ending_the_run() -> None:
    events: list[DelegationEvent] = []

    async def call_tool(name: str, args: dict[str, Any], **_: Any) -> Any:
        raise RuntimeError("Invalid structured content: None is not of type 'array'")

    hook = tool_call_hook(reporter_with(events))
    result = run(hook(context(), call_tool, "search_dates", {}))

    assert "search_dates failed" in result
    assert "RuntimeError" in result
    assert events[-1].tool_state is ToolState.OUTPUT_ERROR


def test_a_cancelled_tool_call_stays_cancelled() -> None:
    async def call_tool(name: str, args: dict[str, Any], **_: Any) -> Any:
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        run(tool_call_hook(reporter_with([]))(context(), call_tool, "search_flights", {}))


def planner_for(agent: Agent[None, Any]) -> PydanticAITravelPlanner:
    return PydanticAITravelPlanner(
        None,  # ty: ignore[invalid-argument-type]
        URL,
        "token",
        agent_factory=lambda reporter: agent,
    )


def test_the_proposal_is_the_agents_answer() -> None:
    planner = planner_for(Agent(TestModel(custom_output_text="  ## Flights\n| a |  ")))
    result = run(planner.plan("Paris to Barcelona", reporter_with([]), RunUsage()))
    assert (result.status, result.answer, result.detail) == ("ok", "## Flights\n| a |", None)


def test_the_specialist_usage_is_the_one_it_was_given() -> None:
    usage = RunUsage()
    run(planner_for(Agent(TestModel())).plan("trip", reporter_with([]), usage))
    assert usage.requests == 1


def test_a_failing_run_is_reported_with_the_server_address_and_does_not_raise() -> None:
    def broken(messages: Any, info: Any) -> ModelResponse:
        raise ConnectionError("refused")

    planner = planner_for(Agent(FunctionModel(broken)))
    result = run(planner.plan("trip", reporter_with([]), RunUsage()))
    assert result.status == "unavailable"
    assert result.detail is not None
    assert URL in result.detail
    assert "ConnectionError" in result.detail


def test_a_model_that_keeps_calling_tools_is_stopped() -> None:
    calls = 0

    def endless(messages: Any, info: Any) -> ModelResponse:
        return ModelResponse(parts=[ToolCallPart("search_flights", {})])

    def search_flights() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    toolset = FunctionToolset([search_flights])
    planner = planner_for(Agent(FunctionModel(endless), toolsets=[toolset]))
    result = run(planner.plan("trip", reporter_with([]), RunUsage()))

    assert result.status == "unavailable"
    assert result.detail == "The travel search used too many tool calls."
    assert calls <= MAX_TOOL_CALLS


def test_a_final_text_answer_is_kept_verbatim_when_the_model_calls_a_tool_first() -> None:
    state = {"turn": 0}

    def scripted(messages: Any, info: Any) -> ModelResponse:
        state["turn"] += 1
        if state["turn"] == 1:
            return ModelResponse(parts=[ToolCallPart("get_weather", {})])
        return ModelResponse(parts=[TextPart("Sunny, 22°C")])

    def get_weather() -> str:
        return "sunny"

    toolset = FunctionToolset([get_weather])
    result = run(
        planner_for(Agent(FunctionModel(scripted), toolsets=[toolset])).plan(
            "weather", reporter_with([]), RunUsage()
        )
    )
    assert (result.status, result.answer) == ("ok", "Sunny, 22°C")
