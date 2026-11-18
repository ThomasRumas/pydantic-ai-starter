from __future__ import annotations

import asyncio
import re
from decimal import Decimal
from urllib.parse import quote

from src.application.shopping import CompareProducts
from src.application.web_research import ResearchWeb
from src.domain.agents import AgentRole
from src.domain.pages import Page
from src.domain.research import SearchHit
from src.domain.shopping import (
    Availability,
    Badge,
    Merchant,
    Offer,
    ProductPlan,
    Ranking,
)

from tests.support.pipeline_fakes import (
    FakeExtractor,
    FakePlanner,
    FakeRanker,
    FakeReader,
    FakeSearch,
    FakeSynthesizer,
    ld_product,
    page,
    reporter,
)

SHOP = Merchant("Shop", "https://shop/s?q={query}", re.compile(r"shop/p/\d+"))
BROKEN = Merchant("Broken", "https://broken/s?q={query}", re.compile(r"broken/p/\d+"))


def listing(query: str, ids: list[int], host: str = "shop") -> tuple[str, Page]:
    url = f"https://{host}/s?q={quote(query)}"
    return url, page(url, html="<html>listing</html>", hrefs=[f"https://{host}/p/{i}" for i in ids])


def build(reader, merchants=(SHOP,), plan=None, ranker=None, extractor=None, search=None):
    return CompareProducts(
        research=ResearchWeb(search or FakeSearch(), reader, FakeSynthesizer()),
        reader=reader,
        planner=FakePlanner(plan or ProductPlan("souris")),
        extractor=extractor or FakeExtractor(),
        ranker=ranker or FakeRanker(),
        merchants=merchants,
    )


def run(use_case: CompareProducts, **kwargs):
    return asyncio.run(
        use_case.execute(
            "ergonomic mouse",
            budget=kwargs.get("budget"),
            detailed=kwargs.get("detailed", False),
            reporter=reporter(AgentRole.SHOPPING),
            usage=object(),
        )
    )


def shop_pages(prices: dict[int, str]) -> dict[str, Page]:
    url, listing_page = listing("souris", list(prices))
    pages = {url: listing_page}
    for i, price in prices.items():
        pages[f"https://shop/p/{i}"] = page(
            f"https://shop/p/{i}", html=ld_product(f"Mouse {i}", price, image=f"/img{i}.png")
        )
    return pages


def test_quick_search_returns_offers_cheapest_in_stock_badged() -> None:
    result = run(build(FakeReader(shop_pages({1: "30", 2: "20"}))))
    assert [o.product_name for o in result.recommendations] == ["Mouse 2", "Mouse 1"]
    assert result.recommendations[0].badge is Badge.LOWEST_PRICE
    assert result.recommendations[0].image == "https://shop/img2.png"
    assert result.query == "souris"
    assert not result.issues


def test_ranking_orders_and_annotates() -> None:
    ranking = Ranking(relevant=(2, 1), best_value=2, highlights={2: ("Mouse 1",)})
    result = run(build(FakeReader(shop_pages({1: "30", 2: "20"})), ranker=FakeRanker(ranking)))
    # indexes are positions in the price-sorted offers the ranker was shown
    assert [o.product_name for o in result.recommendations] == ["Mouse 1", "Mouse 2"]
    assert result.recommendations[0].badge is Badge.BEST_VALUE
    assert result.recommendations[0].highlights == ("Mouse 1",)


def test_budget_filters_and_reports_the_cheapest_when_nothing_fits() -> None:
    use_case = build(FakeReader(shop_pages({1: "30", 2: "20"})))
    assert [o.product_name for o in run(use_case, budget=25).recommendations] == ["Mouse 2"]
    nothing = run(use_case, budget=10)
    assert nothing.recommendations == ()
    assert nothing.cheapest_over_budget is not None
    assert nothing.cheapest_over_budget.price == Decimal(20)


def test_recommendations_are_capped() -> None:
    many = build(FakeReader(shop_pages({i: str(10 + i) for i in range(1, 9)})))
    assert len(run(many, detailed=True).recommendations) == 5
    assert len(run(many).recommendations) == 4  # the quick search opens 4 pages per merchant


def test_a_failing_merchant_is_reported_not_raised() -> None:
    reader = FakeReader(shop_pages({1: "30"}))
    result = run(build(reader, merchants=(SHOP, BROKEN)))
    assert [o.product_name for o in result.recommendations] == ["Mouse 1"]
    assert [(i.merchant, i.reason) for i in result.issues] == [
        ("Broken", "search page unavailable (HTTP 500)")
    ]


def test_markdown_fallback_only_runs_without_schema_org_data() -> None:
    url, listing_page = listing("souris", [1, 2])
    pages = {
        url: listing_page,
        "https://shop/p/1": page("https://shop/p/1", text="Mouse for 12,50 EUR"),
        "https://shop/p/2": page(
            "https://shop/p/2",
            html='<script type="application/ld+json">{"@type":"Product","name":"Used","offers":{"price":"5","itemCondition":"https://schema.org/UsedCondition"}}</script>',
        ),
    }
    fallback = Offer(
        "Mouse",
        "https://shop/p/1",
        Decimal("12.50"),
        "Shop",
        source="markdown",
        availability=Availability.IN_STOCK,
    )
    extractor = FakeExtractor(fallback)
    result = run(build(FakeReader(pages), extractor=extractor))
    assert extractor.calls == 1  # the second-hand-only page has schema.org data: no fallback
    assert [o.price for o in result.recommendations] == [Decimal("12.50")]


def test_detailed_search_also_checks_models_found_in_reviews() -> None:
    hits = [SearchHit("Review", "https://reviews/1", "best")]
    reader = FakeReader(
        {
            **shop_pages({1: "30"}),
            "https://reviews/1": page("https://reviews/1", "The Acme Zoom 3 is great"),
        }
    )
    model_url, model_listing = listing("Acme Zoom 3", [7])
    reader.pages[model_url] = model_listing
    reader.pages["https://shop/p/7"] = page(
        "https://shop/p/7", html=ld_product("Acme Zoom 3", "40")
    )
    # best_links needs the anchor text to contain the model words
    plan = ProductPlan("souris", ("Acme Zoom 3", "Invented Model 9"))
    use_case = build(reader, plan=plan, search=FakeSearch(hits))
    result = run(use_case, detailed=True)
    assert {o.product_name for o in result.recommendations} == {"Mouse 1", "Acme Zoom 3"}


def test_the_ranker_only_sees_offers_that_fit_the_budget() -> None:
    ranker = FakeRanker()
    prices = {i: str(10 + 5 * i) for i in range(1, 7)}  # 15 ... 40
    run(build(FakeReader(shop_pages(prices)), ranker=ranker), budget=30, detailed=True)
    assert [o.price for o in ranker.shown] == [Decimal(15), Decimal(20), Decimal(25), Decimal(30)]
