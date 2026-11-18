"""LLM helpers of the specialist pipelines: one-shot structured calls over Markdown prompts."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import cast

from pydantic import BaseModel, Field
from pydantic_ai import Agent, PromptedOutput
from pydantic_ai.usage import RunUsage

from src.domain.agents import AgentSettings
from src.domain.questions import Question, Questionnaire, build_questionnaire
from src.domain.research import Source, build_context
from src.domain.schema_org import parse_availability, parse_price
from src.domain.shopping import Offer, ProductPlan, Ranking, price_in_text
from src.infrastructure.agents.common import build_helper_agent

SYNTHESIS_PROMPT = "web_research.md"
PLANNER_PROMPT = "shopping_planner.md"
RANKER_PROMPT = "shopping_ranker.md"
EXTRACTOR_PROMPT = "offer_extractor.md"
QUESTIONS_PROMPT = "questions.md"


class PlanOutput(BaseModel):
    store_query: str
    models: list[str] = Field(default_factory=list)


class RankedProduct(BaseModel):
    number: int
    highlights: list[str] = Field(default_factory=list)


class RankingOutput(BaseModel):
    products: list[RankedProduct] = Field(default_factory=list)
    best_value: int | None = None


class QuestionDraft(BaseModel):
    question: str
    options: list[str] = Field(default_factory=list)


class QuestionnaireOutput(BaseModel):
    title: str
    intro: str = ""
    submit_label: str = ""
    questions: list[QuestionDraft] = Field(default_factory=list)


class ExtractedOffer(BaseModel):
    product_name: str = ""
    price: str | None = None
    currency: str = "EUR"
    availability: str = "unknown"


def _usage(usage: object) -> RunUsage:
    return cast(RunUsage, usage)


class PydanticAISynthesizer:
    def __init__(self, settings: AgentSettings, agent: Agent[None, str] | None = None) -> None:
        self._agent = agent or build_helper_agent(
            settings, name="synthesizer", prompt_file=SYNTHESIS_PROMPT
        )

    async def synthesize(self, question: str, sources: Sequence[Source], usage: object) -> str:
        prompt = f"Question: {question}\n\nSources:\n{build_context(sources)}"
        return (await self._agent.run(prompt, usage=_usage(usage))).output


class PydanticAIPlanner:
    def __init__(
        self, settings: AgentSettings, agent: Agent[None, PlanOutput] | None = None
    ) -> None:
        self._agent = agent or build_helper_agent(
            settings,
            name="product_planner",
            prompt_file=PLANNER_PROMPT,
            output_type=PromptedOutput(PlanOutput),
        )

    async def plan(
        self, need: str, budget: float | None, context: str, usage: object
    ) -> ProductPlan:
        prompt = f"User need: {need}\nBudget: {budget or 'not given'}\n\nSources:\n{context}"
        output = (await self._agent.run(prompt, usage=_usage(usage))).output
        return ProductPlan(output.store_query, tuple(output.models))


class PydanticAIRanker:
    def __init__(
        self, settings: AgentSettings, agent: Agent[None, RankingOutput] | None = None
    ) -> None:
        self._agent = agent or build_helper_agent(
            settings,
            name="offer_ranker",
            prompt_file=RANKER_PROMPT,
            output_type=PromptedOutput(RankingOutput),
        )

    async def rank(self, need: str, offers: Sequence[Offer], usage: object) -> Ranking:
        lines = "\n".join(
            f"{i}. {o.product_name} | {o.price} {o.currency} | {o.description or 'no description'}"
            for i, o in enumerate(offers, 1)
        )
        output = (
            await self._agent.run(f"User need: {need}\n\nProducts:\n{lines}", usage=_usage(usage))
        ).output
        return Ranking(
            relevant=tuple(p.number for p in output.products),
            best_value=output.best_value,
            highlights={p.number: tuple(p.highlights) for p in output.products},
        )


class PydanticAIExtractor:
    def __init__(
        self, settings: AgentSettings, agent: Agent[None, ExtractedOffer] | None = None
    ) -> None:
        self._agent = agent or build_helper_agent(
            settings,
            name="offer_extractor",
            prompt_file=EXTRACTOR_PROMPT,
            output_type=PromptedOutput(ExtractedOffer),
        )

    async def extract(self, markdown: str, url: str, merchant: str, usage: object) -> Offer | None:
        output = (
            await self._agent.run(f"Page URL: {url}\n\n{markdown}", usage=_usage(usage))
        ).output
        return to_offer(output, markdown, url, merchant)


class PydanticAIQuestionWriter:
    """Writes the form: a focused structured call, so the orchestrator's tool stays a flat one."""

    def __init__(
        self, settings: AgentSettings, agent: Agent[None, QuestionnaireOutput] | None = None
    ) -> None:
        self._agent = agent or build_helper_agent(
            settings,
            name="question_writer",
            prompt_file=QUESTIONS_PROMPT,
            output_type=PromptedOutput(QuestionnaireOutput),
        )

    async def write(self, known: str, missing: str, usage: object) -> Questionnaire:
        prompt = f"Already known: {known}\nStill to find out: {missing}"
        output = (await self._agent.run(prompt, usage=_usage(usage))).output
        return build_questionnaire(
            output.title,
            output.intro,
            output.submit_label,
            [Question(q.question, tuple(q.options)) for q in output.questions],
        )


def to_offer(extracted: ExtractedOffer, markdown: str, url: str, merchant: str) -> Offer | None:
    """The price is kept only when it is written on the page: guards against invented prices."""
    price: Decimal | None = parse_price(extracted.price)
    if price is None or not price_in_text(price, markdown):
        return None
    return Offer(
        product_name=extracted.product_name or url,
        url=url,
        price=price,
        merchant=merchant,
        currency=extracted.currency or "EUR",
        availability=parse_availability(extracted.availability.replace("_", "")),
        source="markdown",
    )


__all__ = [
    "ExtractedOffer",
    "PlanOutput",
    "PydanticAIExtractor",
    "PydanticAIPlanner",
    "PydanticAIQuestionWriter",
    "PydanticAIRanker",
    "PydanticAISynthesizer",
    "QuestionnaireOutput",
    "RankingOutput",
    "to_offer",
]
