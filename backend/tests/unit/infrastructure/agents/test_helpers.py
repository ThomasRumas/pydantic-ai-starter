from __future__ import annotations

import asyncio
import json
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic_ai import Agent, ModelResponse, PromptedOutput, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RunUsage
from src.domain.errors import InvalidQuestionnaireError
from src.domain.shopping import Availability, Offer
from src.infrastructure.agents.helpers import (
    ExtractedOffer,
    PlanOutput,
    PydanticAIPlanner,
    PydanticAIQuestionWriter,
    PydanticAIRanker,
    QuestionnaireOutput,
    RankingOutput,
    to_offer,
)


def agent_for(payload: object, output_type) -> Agent:
    model = FunctionModel(
        lambda messages, info: ModelResponse(parts=[TextPart(json.dumps(payload))])
    )
    return Agent(model, output_type=PromptedOutput(output_type))


def test_planner_maps_the_structured_answer_to_a_plan() -> None:
    agent = agent_for({"store_query": "souris ergonomique", "models": ["A B"]}, PlanOutput)
    planner = PydanticAIPlanner(None, agent)  # ty: ignore[invalid-argument-type]
    plan = asyncio.run(planner.plan("mouse", 50, "(none)", RunUsage()))
    assert (plan.store_query, plan.models) == ("souris ergonomique", ("A B",))


def test_ranker_maps_numbers_highlights_and_best_value() -> None:
    payload = {
        "products": [{"number": 2, "highlights": ["Silent"]}, {"number": 1}],
        "best_value": 2,
    }
    ranker = PydanticAIRanker(None, agent_for(payload, RankingOutput))  # ty: ignore[invalid-argument-type]
    offers = [Offer("a", "https://a", Decimal(1)), Offer("b", "https://b", Decimal(2))]
    ranking = asyncio.run(ranker.rank("mouse", offers, RunUsage()))
    assert ranking.relevant == (2, 1)
    assert ranking.best_value == 2
    assert ranking.highlights == {2: ("Silent",), 1: ()}


@given(st.decimals(min_value="0.01", max_value="9999.99", places=2))
def test_to_offer_keeps_a_price_only_when_the_page_writes_it(price: Decimal) -> None:
    extracted = ExtractedOffer(product_name="Mouse", price=str(price), availability="in_stock")
    offer = to_offer(extracted, f"Mouse now {price} EUR", "https://u", "Shop")
    assert offer is not None
    assert (offer.price, offer.availability, offer.source) == (
        price,
        Availability.IN_STOCK,
        "markdown",
    )
    assert to_offer(extracted, "no price on this page", "https://u", "Shop") is None


def test_to_offer_rejects_a_missing_price() -> None:
    assert to_offer(ExtractedOffer(price=None), "text", "https://u", "Shop") is None


def test_the_question_writer_turns_the_model_answer_into_a_bounded_form() -> None:
    payload = {
        "title": "Your trip",
        "intro": "A few details",
        "submit_label": "",
        "questions": [
            {
                "question": "When?",
                "options": ["07:00", "08:00", "09:00", "10:00", "11:00", "07:00"],
            },
            {"question": "Budget?", "options": ["Low"]},
        ],
    }
    writer = PydanticAIQuestionWriter(None, agent_for(payload, QuestionnaireOutput))  # ty: ignore[invalid-argument-type]
    form = asyncio.run(writer.write("Lille to Brussels", "time, budget", RunUsage()))
    assert [q.question for q in form.questions] == ["When?"]
    assert form.questions[0].options == ("07:00", "08:00", "09:00", "10:00")
    assert form.submit_label == "Submit"


def test_the_question_writer_refuses_an_answer_without_a_usable_question() -> None:
    payload = {"title": "T", "questions": [{"question": "q", "options": []}]}
    writer = PydanticAIQuestionWriter(None, agent_for(payload, QuestionnaireOutput))  # ty: ignore[invalid-argument-type]
    with pytest.raises(InvalidQuestionnaireError):
        asyncio.run(writer.write("known", "missing", RunUsage()))
