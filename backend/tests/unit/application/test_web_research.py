from __future__ import annotations

import asyncio

from src.application.web_research import ResearchWeb
from src.domain.research import SearchHit

from tests.support.pipeline_fakes import (
    FakeReader,
    FakeSearch,
    FakeSynthesizer,
    ld_product,
    page,
    reporter,
)

HITS = [SearchHit(f"Hit {i}", f"https://site/{i}", f"snippet {i}") for i in range(1, 6)]


def run(search, reader, synthesizer, **kwargs):
    use_case = ResearchWeb(search, reader, synthesizer)
    return asyncio.run(
        use_case.execute(
            kwargs.pop("question", "why?"),
            url=kwargs.pop("url", None),
            detailed=kwargs.pop("detailed", False),
            reporter=reporter(),
            usage=object(),
        )
    )


def test_quick_research_reads_three_pages_and_cites_only_existing_sources() -> None:
    reader = FakeReader({h.url: page(h.url, f"content {h.url}") for h in HITS})
    synthesizer = FakeSynthesizer("Answer [1] [7]")
    result = run(FakeSearch(HITS), reader, synthesizer)
    assert result.status == "ok"
    assert result.answer == "Answer [1] "
    assert [n for n, _ in result.sources] == [1]
    assert len(synthesizer.sources) == 3
    assert reader.fetched == [h.url for h in HITS[:3]]


def test_detailed_research_reads_more_pages_and_crawls_the_best_site() -> None:
    reader = FakeReader(
        {h.url: page(h.url, "text") for h in HITS},
        crawled=[page("https://site/1", "dup"), page("https://site/extra", "more")],
    )
    synthesizer = FakeSynthesizer("a [1]")
    run(FakeSearch(HITS), reader, synthesizer, detailed=True)
    assert [s.url for s in synthesizer.sources] == [
        *(h.url for h in HITS),
        "https://site/extra",
    ]


def test_unreadable_pages_fall_back_on_search_snippets() -> None:
    synthesizer = FakeSynthesizer("a [1]")
    run(FakeSearch(HITS), FakeReader(), synthesizer)
    assert [s.content for s in synthesizer.sources] == ["snippet 1", "snippet 2", "snippet 3"]


def test_search_down_is_reported_without_raising() -> None:
    result = run(FakeSearch(down=True), FakeReader(), FakeSynthesizer())
    assert result.status == "search_unavailable"


def test_no_results() -> None:
    result = run(FakeSearch([]), FakeReader(), FakeSynthesizer())
    assert result.status == "no_results"
    assert result.detail is None


def test_no_results_names_the_engines_that_did_not_answer() -> None:
    search = FakeSearch([], unresponsive=("duckduckgo (CAPTCHA)", "bing"))
    result = run(search, FakeReader(), FakeSynthesizer())
    assert result.status == "no_results"
    assert result.detail == "Search engines did not answer: duckduckgo (CAPTCHA), bing."


def test_known_page_is_source_one_with_its_declared_rating() -> None:
    url = "https://shop/product"
    html = ld_product("Mouse", "10", aggregateRating={"ratingValue": 4.5, "reviewCount": 12})
    reader = FakeReader(
        {url: page(url, "product page text", html), HITS[0].url: page(HITS[0].url, "t")}
    )
    search, synthesizer = FakeSearch(HITS), FakeSynthesizer("a [1]")
    result = run(search, reader, synthesizer, url=url)
    first = synthesizer.sources[0]
    assert first.url == url
    assert "4.5/5 (12)" in first.content
    assert search.queries == ["Title of https://shop/product review"]
    assert result.status == "ok"


def test_known_page_still_answers_when_search_is_down() -> None:
    url = "https://shop/product"
    reader = FakeReader({url: page(url, "product page text")})
    synthesizer = FakeSynthesizer("a [1]")
    result = run(FakeSearch(down=True), reader, synthesizer, url=url)
    assert result.status == "ok"
    assert [s.url for s in synthesizer.sources] == [url]


def test_unsafe_urls_are_ignored() -> None:
    reader = FakeReader({HITS[0].url: page(HITS[0].url, "t")})
    run(FakeSearch(HITS), reader, FakeSynthesizer(), url="http://localhost:8080/admin")
    assert "http://localhost:8080/admin" not in reader.fetched
