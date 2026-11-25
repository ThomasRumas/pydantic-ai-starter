"""Fakes for the specialist pipelines: no browser, no search engine, no model."""

from __future__ import annotations

import json
from collections.abc import Sequence

from src.application.progress import StepReporter
from src.domain.agents import AgentRole
from src.domain.errors import WebSearchUnavailableError
from src.domain.pages import Link, Page
from src.domain.research import SearchHit, SearchOutcome, Source
from src.domain.shopping import Offer, ProductPlan, Ranking


def reporter(role: AgentRole = AgentRole.WEB_RESEARCH) -> StepReporter:
    return StepReporter(role, "invocation-1")


def ld_product(name: str, price: str, **extra: object) -> str:
    product = {
        "@type": "Product",
        "name": name,
        "offers": {
            "@type": "Offer",
            "price": price,
            "priceCurrency": "EUR",
            "availability": "https://schema.org/InStock",
        },
        **extra,
    }
    return f'<html><script type="application/ld+json">{json.dumps(product)}</script></html>'


def page(url: str, text: str = "", html: str = "<html></html>", hrefs: Sequence[str] = ()) -> Page:
    return Page(
        url=url,
        success=True,
        status_code=200,
        title=f"Title of {url}",
        text=text,
        html=html,
        links=tuple(Link(h, "mouse pro Acme Zoom 3") for h in hrefs),
    )


class FakeReader:
    def __init__(self, pages: dict[str, Page] | None = None, crawled: list[Page] | None = None):
        self.pages = pages or {}
        self.crawled = crawled or []
        self.fetched: list[str] = []

    async def fetch(self, url: str, query: str) -> Page:
        self.fetched.append(url)
        return self.pages.get(url) or Page(url=url, success=False, status_code=500)

    async def crawl_site(self, url: str, query: str) -> list[Page]:
        return self.crawled


class FakeSearch:
    def __init__(
        self,
        hits: list[SearchHit] | None = None,
        down: bool = False,
        unresponsive: tuple[str, ...] = (),
    ) -> None:
        self.hits = hits or []
        self.down = down
        self.unresponsive = unresponsive
        self.queries: list[str] = []

    async def search(self, query: str, limit: int) -> SearchOutcome:
        self.queries.append(query)
        if self.down:
            raise WebSearchUnavailableError("down")
        return SearchOutcome(self.hits[:limit], self.unresponsive)


class FakeSynthesizer:
    def __init__(self, answer: str = "Answer [1] [7]") -> None:
        self.answer = answer
        self.sources: Sequence[Source] = ()

    async def synthesize(self, question: str, sources: Sequence[Source], usage: object) -> str:
        self.sources = sources
        return self.answer


class FakePlanner:
    def __init__(self, plan: ProductPlan) -> None:
        self.plan_value = plan
        self.context = ""

    async def plan(
        self, need: str, budget: float | None, context: str, usage: object
    ) -> ProductPlan:
        self.context = context
        return self.plan_value


class FakeExtractor:
    def __init__(self, offer: Offer | None = None) -> None:
        self.offer = offer
        self.calls = 0

    async def extract(self, markdown: str, url: str, merchant: str, usage: object) -> Offer | None:
        self.calls += 1
        return self.offer


class FakeRanker:
    def __init__(self, ranking: Ranking | None = None) -> None:
        self.ranking = ranking or Ranking()
        self.shown: Sequence[Offer] = ()

    async def rank(self, need: str, offers: Sequence[Offer], usage: object) -> Ranking:
        self.shown = offers
        return self.ranking
