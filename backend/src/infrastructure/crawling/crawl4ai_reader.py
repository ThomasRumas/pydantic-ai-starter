"""Page reading with Crawl4AI: one shared Chromium, started on first use, closed with the app."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any
from urllib.parse import urlparse

from crawl4ai import (
    AsyncWebCrawler,
    BM25ContentFilter,
    BrowserConfig,
    CacheMode,
    CrawlerRunConfig,
    CrawlResult,
    DefaultMarkdownGenerator,
    PruningContentFilter,
)
from crawl4ai.deep_crawling import (
    BFSDeepCrawlStrategy,
    DomainFilter,
    FilterChain,
    KeywordRelevanceScorer,
)

from src.domain.pages import Link, Page
from src.domain.research import MAX_CRAWL_DEPTH, MAX_CRAWL_PAGES, MIN_EXCERPT_CHARS

logger = logging.getLogger(__name__)


def _run_config(query: str, **kwargs: Any) -> CrawlerRunConfig:  # noqa: ANN401
    # BM25 keeps the sections relevant to the question; pruning drops boilerplate when there is none.
    content_filter = (
        BM25ContentFilter(user_query=query) if query.strip() else PruningContentFilter()
    )
    return CrawlerRunConfig(
        markdown_generator=DefaultMarkdownGenerator(
            content_filter=content_filter, options={"ignore_links": True}
        ),
        cache_mode=CacheMode.BYPASS,
        verbose=False,
        **kwargs,
    )


def _excerpt(result: CrawlResult) -> str:
    """Filtered markdown, or the whole page when the filter kept too little."""
    markdown = result.markdown
    fit = getattr(markdown, "fit_markdown", "") or ""
    return fit if len(fit) >= MIN_EXCERPT_CHARS else str(markdown or "")


def _page(url: str, result: CrawlResult) -> Page:
    links = result.links or {}
    return Page(
        url=result.url or url,
        success=bool(result.success),
        status_code=result.status_code,
        title=str((result.metadata or {}).get("title") or ""),
        text=_excerpt(result) if result.success else "",
        html=result.html or "",
        links=tuple(
            Link(link.get("href", ""), link.get("text", ""))
            for link in [*links.get("internal", []), *links.get("external", [])]
        ),
    )


class Crawl4AIPageReader:
    def __init__(self) -> None:
        self._crawler: AsyncWebCrawler | None = None
        self._lock = asyncio.Lock()

    async def _browser(self) -> AsyncWebCrawler:
        async with self._lock:
            if self._crawler is None:
                crawler = AsyncWebCrawler(config=BrowserConfig(verbose=False))
                await crawler.start()
                self._crawler = crawler
                logger.info("crawl.browser_started")
            return self._crawler

    async def aclose(self) -> None:
        async with self._lock:
            if self._crawler is not None:
                await self._crawler.close()
                self._crawler = None
                logger.info("crawl.browser_closed")

    async def fetch(self, url: str, query: str) -> Page:
        started = time.monotonic()
        try:
            crawler = await self._browser()
            result = (await crawler.arun(url, config=_run_config(query)))[0]
        except Exception as exc:
            logger.warning("crawl.page_failed url=%s error=%s", url, type(exc).__name__)
            return Page(url=url, success=False)
        page = _page(url, result)
        logger.info(
            "crawl.page_fetched url=%s success=%s status=%s chars=%d duration_ms=%d",
            url,
            page.success,
            page.status_code,
            len(page.text),
            int((time.monotonic() - started) * 1000),
        )
        return page

    async def crawl_site(self, url: str, query: str) -> list[Page]:
        strategy = BFSDeepCrawlStrategy(
            max_depth=MAX_CRAWL_DEPTH,
            max_pages=MAX_CRAWL_PAGES,
            filter_chain=FilterChain([DomainFilter(allowed_domains=[urlparse(url).netloc])]),
            url_scorer=KeywordRelevanceScorer(keywords=query.split()),
        )
        try:
            crawler = await self._browser()
            results = await crawler.arun(
                url, config=_run_config(query, deep_crawl_strategy=strategy)
            )
        except Exception as exc:
            logger.warning("crawl.site_failed url=%s error=%s", url, type(exc).__name__)
            return []
        pages = [_page(url, r) for r in results if r.success]
        logger.info("crawl.site_done url=%s pages=%d", url, len(pages))
        return pages
