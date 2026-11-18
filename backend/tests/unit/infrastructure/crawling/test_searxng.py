from __future__ import annotations

import asyncio

import httpx
import pytest
from src.domain.errors import WebSearchUnavailableError
from src.infrastructure.crawling.searxng import SearxngSearch


def search_with(handler) -> SearxngSearch:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return SearxngSearch(client, "http://searx:8080/")


def test_hits_are_deduplicated_limited_and_snippets_cut() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["format"] == "json"
        results = [{"title": "a", "url": "https://a", "content": "x" * 1000}] * 2
        results += [{"title": "b", "url": "https://b"}, {"title": "no url"}]
        return httpx.Response(200, json={"results": results})

    hits = asyncio.run(search_with(handler).search("query", 2))
    assert [h.url for h in hits] == ["https://a", "https://b"]
    assert len(hits[0].snippet) == 300


def test_an_empty_answer_is_retried_with_the_keywords_only() -> None:
    queries: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        queries.append(request.url.params["q"])
        found = [{"title": "t", "url": "https://t"}] if len(queries) == 2 else []
        return httpx.Response(200, json={"results": found})

    hits = asyncio.run(search_with(handler).search("what is the best mouse?", 3))
    assert queries == ["what is the best mouse?", "best mouse"]
    assert len(hits) == 1


def test_transport_errors_become_a_domain_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    with pytest.raises(WebSearchUnavailableError, match="http://searx:8080"):
        asyncio.run(search_with(handler).search("q", 3))
