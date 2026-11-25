"""Web search through a SearXNG instance (JSON API)."""

from __future__ import annotations

import logging
import time

import httpx

from src.domain.errors import WebSearchUnavailableError
from src.domain.research import SNIPPET_CHARS, SearchHit, SearchOutcome, dedupe_hits, keywords

logger = logging.getLogger(__name__)

SEARCH_TIMEOUT_S = 20.0


class SearxngSearch:
    """Engines sometimes answer nothing (CAPTCHA, throttling): one retry with the keywords only."""

    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base_url = base_url.rstrip("/")

    async def search(self, query: str, limit: int) -> SearchOutcome:
        started = time.monotonic()
        try:
            hits, unresponsive = await self._query(query, limit)
            if not hits and keywords(query) != query:
                logger.info("search.retry_with_keywords query=%r", query)
                hits, unresponsive = await self._query(keywords(query), limit)
        except httpx.HTTPError as exc:
            logger.error("search.unavailable error=%s", type(exc).__name__)
            raise WebSearchUnavailableError(
                f"SearXNG did not answer at {self._base_url} ({type(exc).__name__}); is it running?"
            ) from exc
        logger.info(
            "search.completed query=%r hits=%d unresponsive=%s duration_ms=%d",
            query,
            len(hits),
            unresponsive,
            int((time.monotonic() - started) * 1000),
        )
        return SearchOutcome(hits, unresponsive)

    async def _query(self, query: str, limit: int) -> tuple[list[SearchHit], tuple[str, ...]]:
        response = await self._client.get(
            f"{self._base_url}/search",
            params={"q": query, "format": "json"},
            timeout=SEARCH_TIMEOUT_S,
        )
        response.raise_for_status()
        payload = response.json()
        hits = [
            SearchHit(
                title=r.get("title", ""),
                url=r["url"],
                snippet=r.get("content", "")[:SNIPPET_CHARS],
            )
            for r in payload.get("results", [])
            if "url" in r
        ]
        return dedupe_hits(hits)[:limit], _unresponsive(payload.get("unresponsive_engines"))


def _unresponsive(raw: object) -> tuple[str, ...]:
    """Engine names that did not answer, with their reason when SearXNG gave one. Shapes vary by version."""
    if not isinstance(raw, list):
        return ()
    engines: list[str] = []
    for entry in raw:
        if isinstance(entry, str):
            engines.append(entry)
        elif isinstance(entry, (list, tuple)) and entry and isinstance(entry[0], str):
            name = entry[0]
            reason = entry[1] if len(entry) > 1 and isinstance(entry[1], str) else ""
            engines.append(f"{name} ({reason})" if reason else name)
    return tuple(engines)
