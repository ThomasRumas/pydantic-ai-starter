from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage
from src.domain.agents import AgentRole, AgentSettings
from src.domain.delegation import DelegationEvent, DelegationEventKind
from src.domain.errors import InvalidQuestionnaireError
from src.domain.questions import Question, Questionnaire, build_questionnaire
from src.domain.travel import TravelResult
from src.infrastructure.agents.orchestrator import build_orchestrator_agent
from src.infrastructure.crawling.merchants import MERCHANTS

from tests.support.pipeline_fakes import FakeReader, FakeSearch

SAMPLE_SETTINGS = AgentSettings(
    api_key="sk-test-key",
    base_url="https://api.openai.com/v1",
    model="gpt-4o-mini",
)


def build(**kwargs: Any):
    return build_orchestrator_agent(
        SAMPLE_SETTINGS,
        search=kwargs.pop("search", FakeSearch(down=True)),
        reader=FakeReader(),
        merchants=MERCHANTS,
        **kwargs,
    )


def context(usage: RunUsage | None = None) -> RunContext[Any]:
    return RunContext(deps=None, model=TestModel(), usage=usage or RunUsage())


def test_builders_wire_provider_settings() -> None:
    model = build().model
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == SAMPLE_SETTINGS.model
    assert str(model.base_url).rstrip("/") == SAMPLE_SETTINGS.base_url.rstrip("/")
    assert model.client.api_key == SAMPLE_SETTINGS.api_key


def test_orchestrator_exposes_the_questions_and_every_specialist() -> None:
    assert set(build()._function_toolset.tools) == {
        "ask_user",
        "web_research",
        "shopping",
        "travel",
    }


def test_ask_user_has_a_flat_schema_a_small_model_can_fill() -> None:
    schema = build()._function_toolset.tools["ask_user"].function_schema.json_schema
    assert set(schema["properties"]) == {"known", "missing"}
    assert all(prop["type"] == "string" for prop in schema["properties"].values())
    assert set(schema["required"]) == {"known", "missing"}


class FakeQuestionWriter:
    def __init__(self, failure: Exception | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.failure = failure

    async def write(self, known: str, missing: str, usage: Any) -> Questionnaire:
        self.calls.append((known, missing))
        if self.failure:
            raise self.failure
        return build_questionnaire("Trip", "A few details", "Go", [Question("When?", ("AM", "PM"))])


def test_ask_user_returns_the_form_the_browser_renders() -> None:
    writer = FakeQuestionWriter()
    tool = build(question_writer=writer)._function_toolset.tools["ask_user"]
    payload = asyncio.run(tool.function(context(), "Lille to Brussels, 2 people", "time, budget"))

    assert writer.calls == [("Lille to Brussels, 2 people", "time, budget")]
    assert payload["kind"] == "ask_user"
    assert (payload["title"], payload["intro"], payload["submit_label"]) == (
        "Trip",
        "A few details",
        "Go",
    )
    assert payload["questions"] == [{"question": "When?", "options": ["AM", "PM"]}]


def test_a_form_that_cannot_be_written_does_not_end_the_conversation() -> None:
    failing = FakeQuestionWriter(InvalidQuestionnaireError("nothing usable"))
    tool = build(question_writer=failing)._function_toolset.tools["ask_user"]
    result = asyncio.run(tool.function(context(), "known", "missing"))
    assert isinstance(result, str)
    assert "short message" in result


def test_the_orchestrator_knows_the_date() -> None:
    agent = build()
    with agent.override(model=TestModel(call_tools=[])):
        result = asyncio.run(agent.run("hi"))
    instructions = result.all_messages()[0].instructions or ""
    assert f"{datetime.now().astimezone().date():%A %Y-%m-%d}" in instructions


def test_specialist_tool_delegates_reports_and_merges_usage() -> None:
    events: list[DelegationEvent] = []

    async def sink(event: DelegationEvent) -> None:
        events.append(event)

    tool = build(specialist_event_sink=sink)._function_toolset.tools["web_research"]
    parent = RunUsage(input_tokens=4)
    payload = asyncio.run(tool.function(context(parent), "why is the sky blue?"))
    assert payload["kind"] == "web_research"
    assert payload["status"] == "search_unavailable"
    kinds = [e.kind for e in events]
    assert kinds[0] is DelegationEventKind.START
    assert kinds[-1] is DelegationEventKind.COMPLETE
    assert {e.tool_name for e in events if e.kind is DelegationEventKind.TOOL} == {"search"}
    assert parent.total_tokens == 4


def test_a_specialist_runs_once_per_message_even_when_called_twice() -> None:
    search = FakeSearch(down=True)
    tool = build(search=search)._function_toolset.tools["web_research"]

    async def both() -> tuple[Any, Any]:
        results = await asyncio.gather(
            tool.function(context(), "first question"), tool.function(context(), "same again")
        )
        return results[0], results[1]

    first, second = asyncio.run(both())
    assert first["kind"] == "web_research"
    assert isinstance(second, str)
    assert search.queries == ["first question"]


class FakeTravelPlanner:
    def __init__(self) -> None:
        self.requests: list[str] = []

    async def plan(self, request: str, reporter: Any, usage: Any) -> TravelResult:
        self.requests.append(request)
        async with reporter.step("search_flights", "origin=CDG"):
            pass
        return TravelResult("ok", answer="## Flights")


def test_travel_delegates_with_one_brief_reports_steps_and_runs_once_per_message() -> None:
    events: list[DelegationEvent] = []

    async def sink(event: DelegationEvent) -> None:
        events.append(event)

    planner = FakeTravelPlanner()
    tool = build(specialist_event_sink=sink, travel_planner=planner)._function_toolset.tools[
        "travel"
    ]

    async def twice() -> tuple[Any, Any]:
        results = await asyncio.gather(
            tool.function(context(), "CDG to BCN, 2027-03-12"), tool.function(context(), "again")
        )
        return results[0], results[1]

    first, second = asyncio.run(twice())

    assert first == {"kind": "travel", "status": "ok", "answer": "## Flights", "detail": None}
    assert isinstance(second, str)
    assert planner.requests == ["CDG to BCN, 2027-03-12"]
    assert {e.specialist for e in events} == {AgentRole.TRAVEL}
    assert next(e.kind for e in events) is DelegationEventKind.START
    assert any(e.tool_name == "search_flights" for e in events)
