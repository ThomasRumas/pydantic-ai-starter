"""Shopping use case: plan the search, read every merchant, rank, apply the budget."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace

from src.application.ports import OfferExtractor, OfferRanker, PageReader, ShoppingPlanner
from src.application.progress import StepReporter
from src.application.web_research import ResearchWeb
from src.domain.errors import WebSearchUnavailableError
from src.domain.research import (
    QUICK,
    REFINED,
    SHOPPING_CONCURRENCY,
    build_context,
)
from src.domain.schema_org import extract_offers, og_image
from src.domain.shopping import (
    MAX_RANKED_OFFERS,
    MAX_RECOMMENDATIONS,
    Comparison,
    Merchant,
    MerchantIssue,
    Offer,
    ShoppingResult,
    apply_ranking,
    best_links,
    find_product_links,
    validated_models,
    with_lowest_price_badge,
    within_budget,
)

logger = logging.getLogger(__name__)


class _MerchantFailedError(Exception):
    def __init__(self, issue: MerchantIssue) -> None:
        super().__init__(issue.reason)
        self.issue = issue


@dataclass(frozen=True, slots=True)
class CompareProducts:
    research: ResearchWeb
    reader: PageReader
    planner: ShoppingPlanner
    extractor: OfferExtractor
    ranker: OfferRanker
    merchants: Sequence[Merchant]

    async def execute(
        self,
        product: str,
        *,
        budget: float | None,
        detailed: bool,
        reporter: StepReporter,
        usage: object,
    ) -> ShoppingResult:
        """One LLM call prepares the search, then the shops are searched directly by code.

        Quick: the shops' own results for the need. Refined: also the models that reviews recommend.
        """
        depth = REFINED if detailed else QUICK
        sources = []
        if depth.products:
            try:
                sources, _ = await self.research.gather_sources(
                    f"best {product} review", depth, reporter
                )
            except WebSearchUnavailableError:
                logger.warning("shopping.reviews_unavailable product=%r", product)  # a bonus only
        context = build_context(sources) if sources else "(none)"
        async with reporter.step("plan", product):
            plan = await self.planner.plan(product, budget, context, usage)
        store_query = plan.store_query.strip() or product
        models = validated_models(plan.models, context, depth.products) if sources else []
        logger.info("shopping.planned store_query=%r models=%d", store_query, len(models))
        found = await self._compare([store_query], usage, reporter, depth.links, exact=False)
        if models:
            by_model = await self._compare(models, usage, reporter, 1, exact=True)
            merged = {o.url: o for o in [*found.offers, *by_model.offers]}
            # a recommended model missing at a shop is not a shop problem: only the need's issues are kept
            found = Comparison(tuple(sorted(merged.values(), key=lambda o: o.price)), found.issues)
        # the budget comes first: the ranking is an LLM call, it only looks at offers that can be kept
        kept = within_budget(found.offers, budget) if budget else list(found.offers)
        picks = kept[:MAX_RANKED_OFFERS]
        if picks:
            async with reporter.step("rank", f"{len(picks)} offers"):
                picks = apply_ranking(picks, await self.ranker.rank(product, picks, usage))
        recommendations = with_lowest_price_badge(picks[:MAX_RECOMMENDATIONS])
        cheapest = (
            min(found.offers, key=lambda o: o.price)
            if budget and not kept and found.offers
            else None
        )
        logger.info(
            "shopping.completed offers=%d kept=%d issues=%d",
            len(found.offers),
            len(recommendations),
            len(found.issues),
        )
        return ShoppingResult(store_query, tuple(recommendations), found.issues, budget, cheapest)

    async def _compare(
        self,
        queries: Sequence[str],
        usage: object,
        reporter: StepReporter,
        links_per_merchant: int,
        *,
        exact: bool,
    ) -> Comparison:
        queries = [q.strip() for q in queries if q.strip()]
        pages = asyncio.Semaphore(SHOPPING_CONCURRENCY)
        results = await asyncio.gather(
            *(
                self._merchant_offers(m, q, usage, reporter, links_per_merchant, exact, pages)
                for q in queries
                for m in self.merchants
            )
        )
        unique = {o.url: o for found, _ in results for o in found}  # two queries can hit one page
        issues = {(i.merchant, i.reason): i for _, i in results if i is not None}
        return Comparison(
            tuple(sorted(unique.values(), key=lambda o: o.price)), tuple(issues.values())
        )

    async def _merchant_offers(
        self,
        merchant: Merchant,
        query: str,
        usage: object,
        reporter: StepReporter,
        links: int,
        exact: bool,
        pages: asyncio.Semaphore,
    ) -> tuple[list[Offer], MerchantIssue | None]:
        """Offers of the first product pages a merchant returns for `query`. Never raises on site failures."""
        try:
            async with reporter.step(f"merchant:{merchant.name}", query):
                return await self._read_merchant(merchant, query, usage, links, exact, pages), None
        except _MerchantFailedError as failure:
            logger.warning(
                "shopping.merchant_issue merchant=%s reason=%s", merchant.name, failure.issue.reason
            )
            return [], failure.issue
        except Exception as exc:
            logger.warning(
                "shopping.merchant_error merchant=%s error=%s", merchant.name, type(exc).__name__
            )
            return [], MerchantIssue(merchant.name, f"error: {exc!r}")

    async def _read_merchant(
        self,
        merchant: Merchant,
        query: str,
        usage: object,
        links_per_merchant: int,
        exact: bool,
        pages: asyncio.Semaphore,
    ) -> list[Offer]:
        async with pages:
            listing = await self.reader.fetch(merchant.search_for(query), query)
        if not listing.success or not listing.html:
            raise _MerchantFailedError(
                MerchantIssue(
                    merchant.name, f"search page unavailable (HTTP {listing.status_code})"
                )
            )
        urls = (
            best_links(merchant, listing.links, query, links_per_merchant)
            if exact
            else find_product_links(merchant, listing.links)[:links_per_merchant]
        )
        if not urls:
            raise _MerchantFailedError(
                MerchantIssue(merchant.name, "no product found (blocked or layout changed)")
            )
        offers = [
            o
            for o in await asyncio.gather(
                *(self._product_offer(merchant, u, query, usage, pages) for u in urls)
            )
            if o
        ]
        if not offers:
            raise _MerchantFailedError(
                MerchantIssue(merchant.name, "no price found on product pages")
            )
        logger.info("shopping.merchant_done merchant=%s offers=%d", merchant.name, len(offers))
        return offers

    async def _product_offer(
        self, merchant: Merchant, url: str, query: str, usage: object, pages: asyncio.Semaphore
    ) -> Offer | None:
        async with pages:
            page = await self.reader.fetch(url, query)
        if not page.success:
            return None
        found = extract_offers(page.html, url, merchant.name)
        # a page that declares only second-hand offers has schema.org data: no fallback
        if not found and not extract_offers(page.html, url, include_used=True):
            fallback = await self.extractor.extract(page.text, url, merchant.name, usage)
            found = [fallback] if fallback else []
        if not found:
            return None
        best = min(found, key=lambda o: o.price)
        return best if best.image else replace(best, image=og_image(page.html, url))
