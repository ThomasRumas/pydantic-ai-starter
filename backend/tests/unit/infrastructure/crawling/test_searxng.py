from __future__ import annotations

import asyncio

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st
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

    hits = asyncio.run(search_with(handler).search("query", 2)).hits
    assert [h.url for h in hits] == ["https://a", "https://b"]
    assert len(hits[0].snippet) == 300


def test_an_empty_answer_is_retried_with_the_keywords_only() -> None:
    queries: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        queries.append(request.url.params["q"])
        found = [{"title": "t", "url": "https://t"}] if len(queries) == 2 else []
        return httpx.Response(200, json={"results": found, "unresponsive_engines": [["ddg", "error"]]})

    outcome = asyncio.run(search_with(handler).search("what is the best mouse?", 3))
    assert queries == ["what is the best mouse?", "best mouse"]
    assert len(outcome.hits) == 1
    assert outcome.unresponsive == ("ddg (error)",)  # reported from the last query attempted


def test_empty_results_carry_the_unresponsive_engines_with_their_reason() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"results": [], "unresponsive_engines": [["duckduckgo", "CAPTCHA"], ["bing"]]},
        )

    outcome = asyncio.run(search_with(handler).search("q", 3))
    assert outcome.hits == []
    assert outcome.unresponsive == ("duckduckgo (CAPTCHA)", "bing")


def test_empty_results_without_unresponsive_engines_carry_nothing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": []})

    outcome = asyncio.run(search_with(handler).search("q", 3))
    assert outcome.hits == []
    assert outcome.unresponsive == ()


# Fuzzed names drop "(" (the test maps engines back by splitting on " (") and surrogates
# (never valid in the UTF-8 JSON this payload models).
NAME = st.text(
    min_size=1,
    max_size=30,
    alphabet=st.characters(exclude_characters="(", exclude_categories=("Cs",)),
)
ENTRY = st.one_of(
    st.lists(NAME, max_size=2),
    NAME,
    st.none(),
    st.integers(),
)


@given(st.lists(ENTRY, max_size=6))
def test_unresponsive_engines_of_any_shape_never_crash(entries: list[object]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [], "unresponsive_engines": entries})

    outcome = asyncio.run(search_with(handler).search("q", 3))
    assert all(isinstance(engine, str) for engine in outcome.unresponsive)
    named = [e for e in entries if isinstance(e, str)] + [
        e[0] for e in entries if isinstance(e, list) and e and isinstance(e[0], str)
    ]
    assert len(outcome.unresponsive) == len(named)
    for engine in named:
        assert any(reported.split(" (")[0] == engine for reported in outcome.unresponsive)


def test_transport_errors_become_a_domain_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    with pytest.raises(WebSearchUnavailableError, match="http://searx:8080"):
        asyncio.run(search_with(handler).search("q", 3))
