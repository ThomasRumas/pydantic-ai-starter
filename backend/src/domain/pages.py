"""Web page values exchanged between the crawling adapter and the use cases."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Link:
    href: str
    text: str = ""


@dataclass(frozen=True, slots=True)
class Page:
    """A crawled page: `text` is the part relevant to the query, `html` the raw document."""

    url: str
    success: bool
    status_code: int | None = None
    title: str = ""
    text: str = ""
    html: str = ""
    links: tuple[Link, ...] = ()
