"""Tool parts saved by the browser come back as valid tool calls and returns for the model."""

from __future__ import annotations

import json
from decimal import Decimal

from pydantic_ai.messages import ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.request_types import SubmitMessage
from src.domain.questions import Question, build_questionnaire
from src.domain.shopping import Badge, Offer, Rating, ShoppingResult
from src.domain.travel import TravelResult
from src.infrastructure.agents.tool_payloads import (
    questions_payload,
    shopping_payload,
    travel_payload,
)


def test_saved_shopping_result_and_questions_reload_as_tool_exchanges() -> None:
    offer = Offer(
        "Mouse",
        "https://shop/p/1",
        Decimal("26.99"),
        "Shop",
        rating=Rating(4.6, 5, 51),
        highlights=("Silent clicks",),
        badge=Badge.BEST_VALUE,
    )
    payload = json.loads(json.dumps(shopping_payload(ShoppingResult("souris", (offer,)))))
    messages = [
        {"id": "u1", "role": "user", "parts": [{"type": "text", "text": "mouse"}]},
        {
            "id": "a1",
            "role": "assistant",
            "parts": [
                {
                    "type": "tool-ask_user_questions",
                    "toolCallId": "c1",
                    "state": "output-available",
                    "input": {"known": "a mouse", "missing": "hand"},
                    "output": questions_payload(
                        build_questionnaire("T", "", "Go", [Question("Hand?", ("L", "R"))])
                    ),
                },
                {
                    "type": "tool-shopping",
                    "toolCallId": "c2",
                    "state": "output-available",
                    "input": {"product": "mouse"},
                    "output": payload,
                },
                {"type": "text", "text": "Here you go"},
            ],
        },
        {"id": "u2", "role": "user", "parts": [{"type": "text", "text": "Left"}]},
    ]
    run = SubmitMessage.model_validate(
        {"trigger": "submit-message", "id": "x", "messages": messages}
    )
    history = VercelAIAdapter.load_messages(run.messages)
    calls = [
        p.tool_name
        for m in history
        if isinstance(m, ModelResponse)
        for p in m.parts
        if isinstance(p, ToolCallPart)
    ]
    returns = [
        p
        for m in history
        if isinstance(m, ModelRequest)
        for p in m.parts
        if isinstance(p, ToolReturnPart)
    ]
    assert calls == ["ask_user_questions", "shopping"]
    assert [r.tool_name for r in returns] == ["ask_user_questions", "shopping"]
    assert "Hand?" in str(returns[0].content)
    assert "26.99" in str(returns[1].content)


def test_shopping_payload_shape_is_stable() -> None:
    offer = Offer("Mouse", "https://shop/p/1", Decimal("26.99"), "Shop")
    payload = shopping_payload(ShoppingResult("souris", (offer,), budget=50.0))
    assert set(payload) == {
        "kind",
        "query",
        "budget",
        "recommendations",
        "cheapest_over_budget",
        "issues",
    }
    assert set(payload["recommendations"][0]) == {
        "rank",
        "name",
        "merchant",
        "price",
        "currency",
        "availability",
        "url",
        "image",
        "badge",
        "highlights",
        "rating",
    }


def test_travel_payload_shape_is_stable() -> None:
    assert travel_payload(TravelResult("ok", answer="## Flights")) == {
        "kind": "travel",
        "status": "ok",
        "answer": "## Flights",
        "detail": None,
    }
    unavailable = travel_payload(TravelResult("unavailable", detail="trvl is down"))
    assert (unavailable["status"], unavailable["detail"]) == ("unavailable", "trvl is down")


def test_questions_payload_shape_is_stable() -> None:
    form = build_questionnaire("T", "why", "Go", [Question("Hand?", ("L", "R"))])
    payload = questions_payload(form)
    assert payload["kind"] == "ask_user_questions"
    assert set(payload) == {"kind", "title", "intro", "submit_label", "questions", "note"}
    assert payload["questions"] == [{"question": "Hand?", "options": ["L", "R"]}]
