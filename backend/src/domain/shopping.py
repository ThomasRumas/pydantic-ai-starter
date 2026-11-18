"""Shopping values and deterministic rules: offers, budget, link scoring, LLM output guards."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import Literal
from urllib.parse import quote

from src.domain.pages import Link

MAX_RECOMMENDATIONS = 5
MAX_RANKED_OFFERS = 8  # offers shown to the ranking LLM call
MAX_HIGHLIGHTS = 3
HIGHLIGHT_CHARS = 80
# Share of the product's words a link must contain (rejects other products of the brand).
MIN_MATCH = 0.75


class Availability(StrEnum):
    IN_STOCK = "in_stock"
    OUT_OF_STOCK = "out_of_stock"
    PREORDER = "preorder"
    UNKNOWN = "unknown"


class Badge(StrEnum):
    BEST_VALUE = "best_value"
    LOWEST_PRICE = "lowest_price"


@dataclass(frozen=True, slots=True)
class Rating:
    """Customer rating a page declares in Schema.org (`aggregateRating`, `review`)."""

    value: float
    best: float = 5
    count: int | None = None
    reviews: tuple[str, ...] = ()  # short review excerpts

    def label(self) -> str:
        count = f" ({self.count})" if self.count else ""
        return f"{self.value:g}/{self.best:g}{count}"


@dataclass(frozen=True, slots=True)
class Offer:
    product_name: str
    url: str
    price: Decimal
    merchant: str = ""
    currency: str = "EUR"
    availability: Availability = Availability.UNKNOWN
    source: Literal["schema.org", "markdown"] = "schema.org"
    rating: Rating | None = None
    image: str = ""  # absolute http(s) URL
    description: str = ""
    highlights: tuple[str, ...] = ()
    badge: Badge | None = None

    def __post_init__(self) -> None:
        if not self.price > 0:
            raise ValueError("price must be positive")


@dataclass(frozen=True, slots=True)
class MerchantIssue:
    merchant: str
    reason: str


@dataclass(frozen=True, slots=True)
class Comparison:
    offers: tuple[Offer, ...]  # sorted by price
    issues: tuple[MerchantIssue, ...] = ()


@dataclass(frozen=True, slots=True)
class ShoppingResult:
    """What the shopping specialist hands back: the picks, the problems, the budget outcome."""

    query: str
    recommendations: tuple[Offer, ...]
    issues: tuple[MerchantIssue, ...] = ()
    budget: float | None = None
    cheapest_over_budget: Offer | None = None


@dataclass(frozen=True, slots=True)
class Ranking:
    """The relevance filter's verdict. Indexes are 1-based positions in the offers it was shown."""

    relevant: tuple[int, ...] = ()  # best recommendation first
    best_value: int | None = None
    highlights: dict[int, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ProductPlan:
    store_query: str
    models: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Merchant:
    name: str
    search_url: str  # `{query}` is URL-encoded
    product_link: re.Pattern[str]
    reliable: bool = True

    def search_for(self, query: str) -> str:
        return self.search_url.format(query=quote(query))


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def find_product_links(merchant: Merchant, links: Sequence[Link]) -> list[str]:
    """Product page URLs from a results page, deduplicated, in page order."""
    urls = (link.href.split("#")[0] for link in links)
    return list(dict.fromkeys(u for u in urls if merchant.product_link.search(u)))


def best_links(merchant: Merchant, links: Sequence[Link], product: str, k: int = 1) -> list[str]:
    """Top-k product links whose url or anchor text contain most words of `product`."""
    wanted = tokens(product)
    text = {link.href.split("#")[0]: link.text for link in links}

    def score(url: str) -> float:
        return len(wanted & tokens(f"{url} {text.get(url, '')}")) / max(len(wanted), 1)

    scored = [(score(u), u) for u in find_product_links(merchant, links)]
    # sorted is stable: ties keep page order
    ranked = sorted((su for su in scored if su[0] >= MIN_MATCH), key=lambda su: -su[0])
    return [u for _, u in ranked[:k]]


def validated_models(models: Sequence[str], context: str, limit: int) -> list[str]:
    """Keep models whose every word appears in the sources: guards against invented products."""
    known = tokens(context)
    unique = {m.strip().lower(): m.strip() for m in models if m.strip()}
    return [m for m in unique.values() if tokens(m) <= known][:limit]


def within_budget(offers: Sequence[Offer], budget: float) -> list[Offer]:
    limit = Decimal(str(budget))
    return [o for o in offers if o.price <= limit]


def price_in_text(price: Decimal, text: str) -> bool:
    """True when the price is written in the text: guards against invented prices."""
    amount = f"{price:.2f}"
    forms = {amount, amount.replace(".", ","), amount.removesuffix(".00")}
    return any(re.search(rf"(?<![\d.,]){re.escape(f)}(?!\d|[.,]\d)", text) for f in forms)


def grounded_highlights(highlights: Sequence[str], source_text: str) -> tuple[str, ...]:
    """Short highlights whose every word appears in the product's own text: guards against invented claims."""
    known = tokens(source_text)
    kept = [
        h.strip()
        for h in highlights
        if h.strip() and len(h.strip()) <= HIGHLIGHT_CHARS and tokens(h) <= known
    ]
    return tuple(dict.fromkeys(kept))[:MAX_HIGHLIGHTS]


def apply_ranking(offers: Sequence[Offer], ranking: Ranking) -> list[Offer]:
    """Order and annotate offers by the ranking; an unusable ranking keeps every offer as is."""
    order = [i for i in dict.fromkeys(ranking.relevant) if 1 <= i <= len(offers)]
    if not order:
        order = list(range(1, len(offers) + 1))
    ranked = []
    for i in order:
        offer = offers[i - 1]
        ranked.append(
            replace(
                offer,
                highlights=grounded_highlights(
                    ranking.highlights.get(i, ()), f"{offer.product_name} {offer.description}"
                ),
                badge=Badge.BEST_VALUE if ranking.best_value == i else None,
            )
        )
    return ranked


def cheapest_in_stock(offers: Sequence[Offer]) -> Offer | None:
    """Cheapest in-stock offer; prices read by the LLM from markdown count only as a last resort."""
    in_stock = [o for o in offers if o.availability == Availability.IN_STOCK]
    return min(in_stock, key=lambda o: (o.source != "schema.org", o.price), default=None)


def with_lowest_price_badge(offers: Sequence[Offer]) -> list[Offer]:
    """Flag the cheapest in-stock offer unless the ranking already gave it a badge."""
    cheapest = cheapest_in_stock(offers)
    return [
        replace(o, badge=Badge.LOWEST_PRICE) if o is cheapest and o.badge is None else o
        for o in offers
    ]
