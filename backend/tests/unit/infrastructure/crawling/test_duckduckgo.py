from __future__ import annotations

import asyncio
from typing import cast

import pytest
from ddgs.ddgs import DDGS
from ddgs.exceptions import TimeoutException
from hypothesis import given
from hypothesis import strategies as st
from src.domain.errors import WebSearchUnavailableError
from src.domain.research import SNIPPET_CHARS
from src.infrastructure.crawling.duckduckgo import DuckDuckGoSearch


class StubDDGS:
    """The seam the adapter owns: canned `ddgs` answers, never a request."""

    def __init__(self, results: list[object] | None = None, error: Exception | None = None) -> None:
        self._results = results if results is not None else []
        self._error = error
        self.caps: list[object] = []

    def text(self, query: str, **kwargs: object) -> list[object]:
        self.caps.append(kwargs.get("max_results"))
        if self._error:
            raise self._error
        return self._results


def stub_client(results: list[object] | None = None, error: Exception | None = None) -> DDGS:
    return cast("DDGS", StubDDGS(results, error))


def search(results: list[object] | None = None, error: Exception | None = None, limit: int = 3):
    return asyncio.run(DuckDuckGoSearch(stub_client(results, error)).search("q", limit))


def test_results_are_mapped_deduplicated_and_cut_to_the_limit() -> None:
    wide = "x" * (SNIPPET_CHARS + 200)
    hits = search(
        [
            {"title": "A", "href": "https://a", "body": wide},
            {"title": "A again", "href": "https://a", "body": "second"},  # same URL: kept once
            {"title": "B", "href": "https://b", "body": "bee"},
        ],
        limit=2,
    ).hits
    assert [(h.title, h.url) for h in hits] == [("A", "https://a"), ("B", "https://b")]
    assert len(hits[0].snippet) == SNIPPET_CHARS
    assert hits[1].snippet == "bee"


def test_the_port_limit_never_leaves_a_single_engine_answering() -> None:
    # ddgs asks one engine per 10 results it is told to want: asking for a page only, it stops at the
    # first engine (Wikipedia, which usually has nothing to say), so the cap must stay a page's worth.
    client = StubDDGS([])
    assert asyncio.run(DuckDuckGoSearch(cast("DDGS", client)).search("q", 1)).hits == []
    cap = client.caps[0]
    assert isinstance(cap, int) and cap >= 10


def test_a_result_without_a_url_is_never_handed_to_the_page_reader() -> None:
    assert search([{"title": "no url", "href": "", "body": "z"}]).hits == []


def test_a_search_that_answers_nothing_is_no_results_not_a_failure() -> None:
    outcome = search([])
    assert outcome.hits == []
    assert outcome.unresponsive == ()  # DuckDuckGo reports no per-engine answer


def test_a_timed_out_search_is_the_domain_failure() -> None:
    with pytest.raises(WebSearchUnavailableError, match="TimeoutException"):
        search([], error=TimeoutException("timed out"))


URLS = ["", "https://a", "https://b", "http://x/1", "https://a"]
ANSWER = st.fixed_dictionaries(
    {
        "title": st.text(max_size=20),
        "href": st.sampled_from(URLS),
        "body": st.text(max_size=50),
    }
)
PAYLOAD = st.one_of(
    ANSWER,
    st.fixed_dictionaries({"href": st.sampled_from(URLS)}),  # keys a engine forgot
    st.none(),
    st.integers(),
    st.text(max_size=5),
)


@given(st.lists(PAYLOAD, max_size=12), st.integers(1, 8))
def test_any_payload_shape_answers_or_fails_never_crashes(results: list[object], limit: int) -> None:
    adapter = DuckDuckGoSearch(stub_client(results))
    well_formed = all(
        isinstance(r, dict) and all(k in r and isinstance(r[k], str) for k in ("title", "href", "body"))
        for r in results
    )
    if not well_formed:
        with pytest.raises(WebSearchUnavailableError):  # a payload the tool cannot validate
            asyncio.run(adapter.search("q", limit))
        return
    hits = asyncio.run(adapter.search("q", limit)).hits
    assert len(hits) <= limit
    assert all(h.url for h in hits)  # EC-1: a URL-less hit never reaches the reader
    urls = [h.url for h in hits]
    assert len(dict.fromkeys(urls)) == len(urls)
    assert all(isinstance(h.title, str) and isinstance(h.snippet, str) for h in hits)
