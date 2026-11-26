"""JSON shape of the specialist tool results: read by the model and rendered by the browser."""

from __future__ import annotations

from typing import Any

from src.domain.questions import Questionnaire
from src.domain.research import ResearchResult
from src.domain.shopping import Offer, ShoppingResult
from src.domain.travel import TravelResult


def research_payload(result: ResearchResult) -> dict[str, Any]:
    return {
        "kind": "web_research",
        "status": result.status,
        "answer": result.answer,
        "sources": [{"number": n, "title": s.title, "url": s.url} for n, s in result.sources],
        "detail": result.detail,
    }


def offer_payload(offer: Offer, rank: int) -> dict[str, Any]:
    rating = offer.rating
    return {
        "rank": rank,
        "name": offer.product_name,
        "merchant": offer.merchant,
        "price": float(offer.price),
        "currency": offer.currency,
        "availability": offer.availability.value,
        "url": offer.url,
        "image": offer.image,
        "badge": offer.badge.value if offer.badge else None,
        "highlights": list(offer.highlights),
        "rating": (
            {"value": rating.value, "best": rating.best, "count": rating.count} if rating else None
        ),
    }


def shopping_payload(result: ShoppingResult) -> dict[str, Any]:
    cheapest = result.cheapest_over_budget
    return {
        "kind": "shopping",
        "query": result.query,
        "budget": result.budget,
        "recommendations": [offer_payload(o, n) for n, o in enumerate(result.recommendations, 1)],
        "cheapest_over_budget": offer_payload(cheapest, 1) if cheapest else None,
        "issues": [{"merchant": i.merchant, "reason": i.reason} for i in result.issues],
    }


def travel_payload(result: TravelResult) -> dict[str, Any]:
    return {
        "kind": "travel",
        "status": result.status,
        "answer": result.answer,
        "detail": result.detail,
    }


def questions_payload(questionnaire: Questionnaire) -> dict[str, Any]:
    return {
        "kind": "ask_user_questions",
        "title": questionnaire.title,
        "intro": questionnaire.intro,
        "submit_label": questionnaire.submit_label,
        "questions": [
            {"question": q.question, "options": list(q.options)} for q in questionnaire.questions
        ],
        "note": "Shown to the user as a form of choices. Do not repeat the questions.",
    }
