"""Pydantic AI adapter for the orchestrator agent and its four tools."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

from pydantic_ai import Agent, RunCancelled, RunContext
from pydantic_ai.capabilities import PrepareTools
from pydantic_ai.usage import RunUsage

from src.application.delegation import delegate_to_specialist
from src.application.ports import PageReader, QuestionWriter, TravelPlanner, WebSearch
from src.application.shopping import CompareProducts
from src.application.web_research import ResearchWeb
from src.domain.agents import AgentRole, AgentSettings
from src.domain.delegation import DelegationEvent
from src.domain.shopping import Merchant
from src.infrastructure.agents.capabilities import ASK_USER, select_tools
from src.infrastructure.agents.common import OnUsage, build_configured_agent
from src.infrastructure.agents.helpers import (
    PydanticAIExtractor,
    PydanticAIPlanner,
    PydanticAIQuestionWriter,
    PydanticAIRanker,
    PydanticAISynthesizer,
)
from src.infrastructure.agents.prompts import load_prompt, todays_date_instruction
from src.infrastructure.agents.tool_payloads import (
    questions_payload,
    research_payload,
    shopping_payload,
    travel_payload,
)
from src.infrastructure.agents.travel import PydanticAITravelPlanner

logger = logging.getLogger(__name__)

ORCHESTRATOR_PROMPT = "orchestrator.md"
ALREADY_DONE = "Already done for this message: use the result of the first call."
EventSink = Callable[[DelegationEvent], Awaitable[None]]


def _is_cancelled(error: BaseException) -> bool:
    return isinstance(error, RunCancelled | asyncio.CancelledError)


def build_orchestrator_agent(
    settings: AgentSettings,
    *,
    search: WebSearch,
    reader: PageReader,
    merchants: tuple[Merchant, ...],
    tracker=None,
    context_window: int | None = None,
    on_usage: OnUsage | None = None,
    web_research_settings: AgentSettings | None = None,
    shopping_settings: AgentSettings | None = None,
    travel_settings: AgentSettings | None = None,
    trvl_url: str = "http://127.0.0.1:10001/mcp",
    trvl_token: str = "",
    travel_planner: TravelPlanner | None = None,
    question_writer: QuestionWriter | None = None,
    specialist_event_sink: EventSink | None = None,
) -> Agent:
    research_settings = web_research_settings or settings
    shop_settings = shopping_settings or settings
    trip_settings = travel_settings or settings
    planner = travel_planner or PydanticAITravelPlanner(trip_settings, trvl_url, trvl_token)
    writer = question_writer or PydanticAIQuestionWriter(settings)
    research = ResearchWeb(search, reader, PydanticAISynthesizer(research_settings))
    compare = CompareProducts(
        research=ResearchWeb(search, reader, PydanticAISynthesizer(shop_settings)),
        reader=reader,
        planner=PydanticAIPlanner(shop_settings),
        extractor=PydanticAIExtractor(shop_settings),
        ranker=PydanticAIRanker(shop_settings),
        merchants=merchants,
    )

    # One call per specialist and user message: a small model may emit the same call twice in one
    # response, and each call costs minutes of crawling and LLM time. The agent is built per request.
    started: set[str] = set()

    def first_call(name: str) -> bool:
        if name in started:
            return False
        started.add(name)
        return True

    async def web_research(
        ctx: RunContext[Any],
        question: str,
        url: str | None = None,
        detailed: bool = False,
    ) -> dict[str, Any] | str:
        """Search the web and answer one complete, self-contained question, with sources.

        `url`: a page you already know (for example a link from a shopping result) that is read
        first, with the customer rating and reviews it declares, then completed by the search.
        Use it to get the reviews of a product whose page you have. If several products were
        listed and the user did not say which one, ask them first instead of calling this tool.
        `detailed`: false for a first search; true only to go deeper on a topic already answered.
        """
        if not first_call("web_research"):
            return ALREADY_DONE
        result = await delegate_to_specialist(
            ctx,
            AgentRole.WEB_RESEARCH,
            research_settings,
            specialist_event_sink,
            lambda reporter, usage: research.execute(
                question, url=url, detailed=detailed, reporter=reporter, usage=usage
            ),
            usage_factory=RunUsage,
            invocation_id_factory=lambda: str(uuid4()),
            is_cancelled=_is_cancelled,
        )
        return research_payload(result)

    async def shopping(
        ctx: RunContext[Any],
        product: str,
        budget: float | None = None,
        detailed: bool = False,
    ) -> dict[str, Any] | str:
        """Search online shops for a product type and compare prices and availability.

        `product`: product type with its attributes only (e.g. "ergonomic wireless mouse").
        `budget`: maximum price as a plain number.
        `detailed`: false for a first search; true only to go deeper on a search already shown.
        """
        if not first_call("shopping"):
            return ALREADY_DONE
        result = await delegate_to_specialist(
            ctx,
            AgentRole.SHOPPING,
            shop_settings,
            specialist_event_sink,
            lambda reporter, usage: compare.execute(
                product, budget=budget, detailed=detailed, reporter=reporter, usage=usage
            ),
            usage_factory=RunUsage,
            invocation_id_factory=lambda: str(uuid4()),
            is_cancelled=_is_cancelled,
        )
        return shopping_payload(result)

    async def travel(ctx: RunContext[Any], request: str) -> dict[str, Any] | str:
        """Plan a trip with live data: flights, stays, ground transport and weather.

        `request`: one complete brief in plain text with everything known: origin, destination,
        dates (YYYY-MM-DD), number of travelers, budget and preferences. The specialist has no
        memory of the conversation.
        """
        if not first_call("travel"):
            return ALREADY_DONE
        result = await delegate_to_specialist(
            ctx,
            AgentRole.TRAVEL,
            trip_settings,
            specialist_event_sink,
            lambda reporter, usage: planner.plan(request, reporter, usage),
            usage_factory=RunUsage,
            invocation_id_factory=lambda: str(uuid4()),
            is_cancelled=_is_cancelled,
        )
        return travel_payload(result)

    async def ask_user(ctx: RunContext[Any], known: str, missing: str) -> dict[str, Any] | str:
        """Ask the user for details you still need. They get a short form of choices.

        `known`: what the user already told you, in one sentence.
        `missing`: what you still need to find out, for example "departure time, budget, hotel
        area". Write both in the user's language. Never put questions in your own reply: call this
        tool instead, then stop. The answers arrive as the user's next message.
        """
        try:
            questionnaire = await writer.write(known, missing, ctx.usage)
        except Exception as exc:
            logger.warning("questions.failed error=%s", type(exc).__name__)
            return "The form could not be prepared. Ask what you need in one short message."
        logger.info("questions.asked count=%d", len(questionnaire.questions))
        return questions_payload(questionnaire)

    return build_configured_agent(
        settings,
        name="orchestrator_agent",
        instructions=[load_prompt(ORCHESTRATOR_PROMPT), todays_date_instruction],
        tools=[ask_user, web_research, shopping, travel],
        tracker=tracker,
        context_window=context_window,
        on_usage=on_usage,
        extra_capabilities=[PrepareTools(select_tools)],
    )


__all__ = ["ASK_USER", "build_orchestrator_agent"]
