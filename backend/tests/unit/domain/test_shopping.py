from __future__ import annotations

import re
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.domain.pages import Link
from src.domain.shopping import (
    MAX_HIGHLIGHTS,
    Availability,
    Badge,
    Merchant,
    Offer,
    Ranking,
    apply_ranking,
    best_links,
    cheapest_in_stock,
    find_product_links,
    grounded_highlights,
    price_in_text,
    validated_models,
    with_lowest_price_badge,
    within_budget,
)

LDLC = Merchant(
    "LDLC", "https://www.ldlc.com/recherche/{query}/", re.compile(r"ldlc\.com/fiche/PB\d+")
)
prices = st.decimals(min_value="0.01", max_value="9999.99", places=2)


def offer(price: str, name: str = "Mouse", **kwargs: object) -> Offer:
    return Offer(product_name=name, url=f"https://s/{name}{price}", price=Decimal(price), **kwargs)  # ty: ignore[invalid-argument-type]


def test_offer_requires_a_positive_price() -> None:
    with pytest.raises(ValueError, match="positive"):
        offer("0")


def test_merchant_search_url_is_encoded() -> None:
    assert (
        LDLC.search_for("souris sans fil") == "https://www.ldlc.com/recherche/souris%20sans%20fil/"
    )


@given(st.lists(st.integers(1, 9), max_size=12))
def test_find_product_links_dedupes_in_order(ids: list[int]) -> None:
    links = [Link(f"https://www.ldlc.com/fiche/PB{i}.html#reviews") for i in ids]
    links.append(Link("https://www.ldlc.com/aide/"))
    assert find_product_links(LDLC, links) == [
        f"https://www.ldlc.com/fiche/PB{i}.html" for i in dict.fromkeys(ids)
    ]


def test_best_links_keeps_links_that_match_the_model() -> None:
    links = [
        Link("https://www.ldlc.com/fiche/PB1.html", "Logitech MX Master 3S"),
        Link("https://www.ldlc.com/fiche/PB2.html", "Logitech MX Anywhere"),
    ]
    assert best_links(LDLC, links, "logitech mx master 3s") == [
        "https://www.ldlc.com/fiche/PB1.html"
    ]


@given(st.lists(st.text(alphabet="abc xyz", max_size=12), max_size=6), st.integers(0, 4))
def test_validated_models_are_always_written_in_the_sources(models: list[str], limit: int) -> None:
    context = "abc xyz abc"
    kept = validated_models(models, context, limit)
    assert len(kept) <= limit
    assert all(set(m.lower().split()) <= set(context.split()) for m in kept)


@given(st.lists(prices, max_size=8), prices)
def test_within_budget_never_exceeds_the_limit(values: list[Decimal], budget: Decimal) -> None:
    offers = [offer(str(v), f"m{i}") for i, v in enumerate(values)]
    kept = within_budget(offers, float(budget))
    assert all(o.price <= budget for o in kept)
    assert len(kept) == sum(v <= budget for v in values)


@given(prices)
def test_price_in_text_needs_the_price_to_be_written(price: Decimal) -> None:
    assert price_in_text(price, f"Prix : {price} EUR")
    assert price_in_text(price, f"Prix : {price}".replace(".", ",") + " €")
    assert not price_in_text(price, "no price here")


@given(st.lists(st.text(alphabet="abcdef ", max_size=100), max_size=8))
def test_grounded_highlights_are_short_unique_and_written_in_the_source(
    highlights: list[str],
) -> None:
    source = "abc def"
    kept = grounded_highlights(highlights, source)
    assert len(kept) <= MAX_HIGHLIGHTS
    assert len(set(kept)) == len(kept)
    assert all(set(h.split()) <= {"abc", "def"} for h in kept)


def test_apply_ranking_orders_annotates_and_drops_unlisted_offers() -> None:
    offers = [
        offer("10", "a", description="silent clicks"),
        offer("20", "b"),
        offer("30", "c"),
    ]
    ranking = Ranking(
        relevant=(3, 1, 9),
        best_value=1,
        highlights={1: ("silent clicks", "invented claim")},
    )
    ranked = apply_ranking(offers, ranking)
    assert [o.product_name for o in ranked] == ["c", "a"]
    assert ranked[1].badge is Badge.BEST_VALUE
    assert ranked[1].highlights == ("silent clicks",)


@given(st.lists(st.integers(-3, 20), max_size=5))
def test_apply_ranking_with_unusable_indexes_keeps_everything(relevant: list[int]) -> None:
    offers = [offer("10", "a"), offer("20", "b")]
    ranked = apply_ranking(offers, Ranking(relevant=tuple(i for i in relevant if i > 2 or i < 1)))
    assert [o.product_name for o in ranked] == ["a", "b"]


def test_cheapest_in_stock_prefers_schema_org_prices() -> None:
    offers = [
        offer("5", "x", availability=Availability.IN_STOCK, source="markdown"),
        offer("9", "y", availability=Availability.IN_STOCK),
        offer("1", "z", availability=Availability.OUT_OF_STOCK),
    ]
    assert cheapest_in_stock(offers) == offers[1]
    assert cheapest_in_stock([offers[2]]) is None


def test_lowest_price_badge_does_not_override_a_ranking_badge() -> None:
    cheap = offer("5", "x", availability=Availability.IN_STOCK, badge=Badge.BEST_VALUE)
    other = offer("9", "y", availability=Availability.IN_STOCK)
    assert with_lowest_price_badge([cheap, other]) == [cheap, other]
    assert with_lowest_price_badge([other])[0].badge is Badge.LOWEST_PRICE
