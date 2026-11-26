"""Web search through Pydantic AI's DuckDuckGo tool (`ddgs` answers the query behind it)."""

from __future__ import annotations

import logging
import time

from ddgs.ddgs import DDGS  # the real class: `from ddgs import DDGS` is a lazy proxy, not a type
from pydantic_ai.common_tools.duckduckgo import DuckDuckGoSearchTool

from src.domain.errors import WebSearchUnavailableError
from src.domain.research import SNIPPET_CHARS, SearchHit, SearchOutcome, dedupe_hits

logger = logging.getLogger(__name__)

# ddgs asks one engine per 10 results it wants: a small cap leaves a single engine answering.
# shortcut: 20 covers every depth the port is called with; lower it if callers want fewer results.
MAX_RESULTS = 20


class DuckDuckGoSearch:
    """DuckDuckGo gives no per-engine answer to report: one query, and its own relevance ranking."""

    def __init__(self, client: DDGS) -> None:
        self._tool = DuckDuckGoSearchTool(client=client, max_results=MAX_RESULTS)

    async def search(self, query: str, limit: int) -> SearchOutcome:
        started = time.monotonic()
        try:
            results = await self._tool(query)
        except Exception as exc:  # ddgs reports a failed search by raising, never by answering empty
            logger.error("search.unavailable error=%s", type(exc).__name__)
            raise WebSearchUnavailableError(
                f"DuckDuckGo did not answer ({type(exc).__name__})"
            ) from exc
        outcome = SearchOutcome(
            dedupe_hits(
                [
                    SearchHit(title=r["title"], url=r["href"], snippet=r["body"][:SNIPPET_CHARS])
                    for r in results
                    if r["href"]
                ]
            )[:limit]
        )
        logger.info(
            "search.completed query=%r hits=%d duration_ms=%d",
            query,
            len(outcome.hits),
            int((time.monotonic() - started) * 1000),
        )
        return outcome
