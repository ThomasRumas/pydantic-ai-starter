from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from src.domain.research import (
    SearchHit,
    Source,
    cited_sources,
    clean_citations,
    dedupe_hits,
    keywords,
    paginate,
    review_query,
    usable_url,
)


@given(st.text(), st.integers(1, 50))
def test_paginate_is_lossless_and_bounded(text: str, size: int) -> None:
    pages = paginate(text, size)
    assert "".join(pages) == text
    assert all(len(p) <= size for p in pages)


@given(st.lists(st.sampled_from(["a", "b", "c"])))
def test_dedupe_hits_keeps_first_of_each_url(urls: list[str]) -> None:
    hits = [SearchHit(f"t{i}", u) for i, u in enumerate(urls)]
    assert [h.url for h in dedupe_hits(hits)] == list(dict.fromkeys(urls))


@given(st.text(max_size=60), st.integers(0, 5))
def test_clean_citations_keeps_only_existing_sources(text: str, count: int) -> None:
    cleaned = clean_citations(f"{text} [1] [3] [9]", count)
    assert "[9]" not in cleaned or count >= 9
    assert ("[1]" in cleaned) == (count >= 1)


def test_cited_sources_lists_cited_ones_or_all() -> None:
    sources = [Source(f"t{i}", f"u{i}", "c") for i in range(3)]
    assert [n for n, _ in cited_sources("a [2]", sources)] == [2]
    assert [n for n, _ in cited_sources("nothing", sources)] == [1, 2, 3]


@given(st.text(max_size=40))
def test_keywords_never_returns_empty_for_a_non_empty_query(query: str) -> None:
    assert keywords(query) or not query


def test_usable_url_rejects_local_and_non_http() -> None:
    assert usable_url("https://example.com/a") == "https://example.com/a"
    for bad in (
        None,
        "",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://localhost:8000",
        "http://127.0.0.1/x",
        "http://192.168.1.2",
        "http://[::1]/",
    ):
        assert usable_url(bad) is None


def test_review_query_uses_the_product_name() -> None:
    page = Source("Logitech MX - Mice | LDLC", "https://u", "c")
    assert review_query(page, "is it good?") == "Logitech MX review"
    assert review_query(None, "is it good?") == "is it good?"
    assert review_query(Source("https://u", "https://u", "c"), "q") == "q"
