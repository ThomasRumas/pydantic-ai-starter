"""Web research values and deterministic rules: sources, depth profiles, citations, URL safety."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from src.domain.shopping import Rating

MIN_EXCERPT_CHARS = 500  # below this, the filtered excerpt is replaced by the full page
SNIPPET_CHARS = 300
MAX_CRAWL_DEPTH = 1  # deep crawl of the best site, refined searches only
MAX_CRAWL_PAGES = 3
READ_CONCURRENCY = 4
SHOPPING_CONCURRENCY = 5  # page loads at once


@dataclass(frozen=True, slots=True)
class Depth:
    pages: int  # web pages read per question
    chars: int  # relevant text kept per page
    products: int  # shopping: review-recommended models also checked (0: shops only)
    links: int  # shopping: product pages opened per merchant for the need


# First answer: fast. Once the user answered the questions: deeper.
QUICK = Depth(pages=3, chars=3_000, products=0, links=4)
REFINED = Depth(pages=5, chars=8_000, products=3, links=6)


@dataclass(frozen=True, slots=True)
class SearchHit:
    title: str
    url: str
    snippet: str = ""


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    """Search hits, plus the engines that failed to answer (names, with reason when known)."""

    hits: list[SearchHit]
    unresponsive: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Source:
    title: str
    url: str
    content: str


def paginate(text: str, size: int) -> list[str]:
    """Split text into pages of at most `size` chars, cutting at paragraph or line breaks.

    Lossless: "".join(pages) == text.
    """
    pages = []
    while len(text) > size:
        window = text[:size]
        cut = max(window.rfind("\n\n"), window.rfind("\n"))
        cut = cut + 1 if cut > size // 2 else size
        pages.append(text[:cut])
        text = text[cut:]
    return [*pages, text]


def dedupe_hits(hits: Sequence[SearchHit]) -> list[SearchHit]:
    seen: set[str] = set()
    unique = []
    for hit in hits:
        if hit.url not in seen:
            seen.add(hit.url)
            unique.append(hit)
    return unique


STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "in",
        "on",
        "for",
        "to",
        "is",
        "are",
        "was",
        "were",
        "be",
        "do",
        "does",
        "did",
        "what",
        "which",
        "who",
        "how",
        "why",
        "when",
        "where",
        "can",
        "could",
        "should",
        "would",
        "i",
        "me",
        "my",
        "we",
        "you",
        "your",
        "it",
        "its",
        "and",
        "or",
        "with",
        "about",
    }
)


def keywords(query: str) -> str:
    """The query without question words and punctuation: search engines answer these more reliably."""
    words = re.findall(r"[\w'+.#-]+", query)
    return " ".join(w for w in words if w.lower() not in STOPWORDS) or query


def build_context(sources: Sequence[Source]) -> str:
    return "\n\n".join(f"[{i}] {s.title} ({s.url})\n{s.content}" for i, s in enumerate(sources, 1))


def clean_citations(text: str, count: int) -> str:
    """Drop [n] markers that do not match a source."""
    return re.sub(
        r"\[(\d+)\]",
        lambda m: m.group(0) if 1 <= int(m.group(1)) <= count else "",
        text,
    )


def cited_sources(text: str, sources: Sequence[Source]) -> tuple[tuple[int, Source], ...]:
    """Numbered sources the text cites, or all of them when it cites none."""
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", text)}
    return tuple((i, s) for i, s in enumerate(sources, 1) if not cited or i in cited)


def usable_url(url: str | None) -> str | None:
    """An http(s) URL that is not a local or private address, else None (a model may pass junk)."""
    if not url or not url.strip():
        return None
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host or host == "localhost":
        return None
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        # shortcut: a name that resolves to a private address is not detected, add DNS checks if exposed
        return url.strip()
    return url.strip() if address.is_global else None


def describe_rating(rating: Rating) -> str:
    lines = [f"Customer rating declared by the merchant: {rating.label()}."]
    lines += [f"Customer review {n}: {r}" for n, r in enumerate(rating.reviews, 1)]
    return "\n".join(lines)


def review_query(page: Source | None, question: str) -> str:
    """What to search to complete a known page: its product name plus "review".

    The page title is "Product - Category | Shop"; engines answer that better than a long question.
    """
    if page is None or page.title == page.url:
        return question
    name = re.split(r"\s[-|\u2013\u2014]\s", page.title)[0].strip()
    return f"{name} review" if name else question


@dataclass(frozen=True, slots=True)
class ResearchResult:
    """Outcome of one web research: an answer with its sources, or why there is none."""

    status: Literal["ok", "no_results", "search_unavailable"]
    answer: str = ""
    sources: tuple[tuple[int, Source], ...] = ()
    detail: str | None = None
