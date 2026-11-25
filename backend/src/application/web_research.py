"""Web research use case: search, read the pages, one LLM call writes the cited answer."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from src.application.ports import PageReader, WebSearch, WebSynthesizer
from src.application.progress import StepReporter
from src.domain.errors import WebSearchUnavailableError
from src.domain.pages import Page
from src.domain.research import (
    MAX_CRAWL_PAGES,
    QUICK,
    READ_CONCURRENCY,
    REFINED,
    Depth,
    ResearchResult,
    SearchHit,
    Source,
    cited_sources,
    clean_citations,
    describe_rating,
    paginate,
    review_query,
    usable_url,
)
from src.domain.schema_org import extract_rating

logger = logging.getLogger(__name__)


def _source(page: Page, chars: int, title: str | None = None) -> Source | None:
    text = paginate(page.text, chars)[0] if page.success else ""
    return Source(title or page.title or page.url, page.url, text) if text.strip() else None


@dataclass(frozen=True, slots=True)
class ResearchWeb:
    search: WebSearch
    reader: PageReader
    synthesizer: WebSynthesizer

    async def execute(
        self,
        question: str,
        *,
        url: str | None,
        detailed: bool,
        reporter: StepReporter,
        usage: object,
    ) -> ResearchResult:
        """With `url`, that page is read first and is source [1]; the search only completes it."""
        depth = REFINED if detailed else QUICK
        url = usable_url(url)
        page = None
        if url:
            async with reporter.step("read_page", url):
                page = await self._known_page(url, question, depth.chars)
        try:
            found, unresponsive = await self.gather_sources(
                review_query(page, question),
                depth,
                reporter,
                deep=detailed and page is None,
            )
        except WebSearchUnavailableError as exc:
            if page is None:
                return ResearchResult("search_unavailable", detail=str(exc))
            found, unresponsive = [], ()
        sources = [
            *([page] if page else []),
            *(s for s in found if not (page and s.url == page.url)),
        ]
        if not sources:
            detail = f"Search engines did not answer: {', '.join(unresponsive)}." if unresponsive else None
            return ResearchResult("no_results", detail=detail)
        async with reporter.step("synthesize", f"{len(sources)} sources"):
            raw = await self.synthesizer.synthesize(question, sources, usage)
        answer = clean_citations(raw.strip(), len(sources))
        return ResearchResult("ok", answer, cited_sources(answer, sources))

    async def gather_sources(
        self, query: str, depth: Depth, reporter: StepReporter, *, deep: bool = False
    ) -> tuple[list[Source], tuple[str, ...]]:
        """Search, then read the top hits in parallel. Falls back on search snippets.

        Returns the sources and the engines that did not answer, so a `no_results` can say why.
        """
        async with reporter.step("search", query):
            outcome = await self.search.search(query, depth.pages)
        hits = outcome.hits
        logger.info("research.search_done query=%r hits=%d", query, len(hits))
        async with reporter.step("read_pages", f"{len(hits)} pages"):
            sources = await self._read_sources(hits, query, depth.chars)
        if deep and sources:
            known = {s.url for s in sources}
            async with reporter.step("crawl_site", sources[0].url):
                extra = await self._crawl_site(sources[0].url, query, depth.chars)
            sources += [s for s in extra if s.url not in known]
        return (sources or [Source(h.title, h.url, h.snippet) for h in hits]), outcome.unresponsive

    async def _known_page(self, url: str, question: str, chars: int) -> Source | None:
        """The page itself as the first source, with the reviews it declares in Schema.org."""
        page = await self.reader.fetch(url, question)
        if not page.success:
            return None
        text = paginate(page.text, chars)[0]
        rating = extract_rating(page.html)
        parts = [describe_rating(rating)] if rating else []
        content = "\n".join([*parts, text] if text else parts)
        return Source(page.title or url, url, content) if content.strip() else None

    async def _read_sources(self, hits: list[SearchHit], query: str, chars: int) -> list[Source]:
        """Read all hits in parallel; unreadable pages are dropped, order is kept."""
        semaphore = asyncio.Semaphore(READ_CONCURRENCY)

        async def one(hit: SearchHit) -> Source | None:
            async with semaphore:
                page = await self.reader.fetch(hit.url, query)
            return _source(page, chars, hit.title)

        return [s for s in await asyncio.gather(*(one(h) for h in hits)) if s]

    async def _crawl_site(self, url: str, query: str, chars: int) -> list[Source]:
        pages = (await self.reader.crawl_site(url, query))[:MAX_CRAWL_PAGES]
        return [s for page in pages if (s := _source(page, chars, page.url))]
