"""Pure parsing of Schema.org JSON-LD (price, availability, image, rating) found on product pages."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from src.domain.shopping import Availability, Offer, Rating

_LD_JSON = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)
MAX_REVIEWS = 3
REVIEW_CHARS = 300
DESCRIPTION_CHARS = 400


def parse_price(value: Any) -> Decimal | None:  # noqa: ANN401
    """Positive decimal from 29.95, "29,95", "1 299,00 €"... or None."""
    if isinstance(value, bool) or value is None:
        return None
    if str(value).strip().startswith("-"):
        return None
    text = re.sub(r"[^\d.,]", "", str(value))
    if "," in text and "." in text:  # the last separator is the decimal one
        decimal_sep = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal_sep == "," else ","
        text = text.replace(thousands, "").replace(decimal_sep, ".")
    else:
        text = text.replace(",", ".")
    try:
        price = Decimal(text)
    except InvalidOperation:
        return None
    return price if price.is_finite() and price > 0 else None


def parse_availability(value: Any) -> Availability:  # noqa: ANN401
    name = str(value).rsplit("/", 1)[-1].lower()
    if name in {"instock", "onlineonly", "instoreonly", "limitedavailability"}:
        return Availability.IN_STOCK
    if name in {"outofstock", "soldout", "discontinued"}:
        return Availability.OUT_OF_STOCK
    if name in {"preorder", "presale", "backorder"}:
        return Availability.PREORDER
    return Availability.UNKNOWN


def is_second_hand(condition: Any) -> bool:  # noqa: ANN401
    return str(condition).rsplit("/", 1)[-1] in {
        "UsedCondition",
        "RefurbishedCondition",
        "DamagedCondition",
    }


def safe_image(value: Any, base_url: str) -> str:  # noqa: ANN401
    """An absolute http(s) image URL, percent-encoded where needed, or ""."""
    if isinstance(value, dict):  # schema.org ImageObject
        value = value.get("url") or value.get("contentUrl")
    if not isinstance(value, str) or not value.strip():
        return ""
    url = urljoin(base_url, value.strip())
    if urlsplit(url).scheme not in ("http", "https"):
        return ""
    return quote(url, safe=":/?&=%#@+,;~!*'-._")


def product_image(node: dict[str, Any], base_url: str) -> str:
    """First usable image of a Product: `image` is a string, an ImageObject or a list of them."""
    for candidate in _as_list(node.get("image")):
        if image := safe_image(candidate, base_url):
            return image
    return ""


_OG_IMAGE = (
    re.compile(
        r'<meta[^>]+property=["\']og:image["\'][^>]*content=["\']([^"\']+)',
        re.IGNORECASE,
    ),
    re.compile(
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*property=["\']og:image["\']',
        re.IGNORECASE,
    ),
)


def og_image(html: str, base_url: str) -> str:
    """The page's Open Graph image: a fallback when the product has no Schema.org image."""
    for pattern in _OG_IMAGE:
        if match := pattern.search(html):
            return safe_image(match.group(1), base_url)
    return ""


def _as_list(value: Any) -> list[Any]:  # noqa: ANN401
    return value if isinstance(value, list) else [] if value is None else [value]


def _has_type(node: dict[str, Any], name: str) -> bool:
    return name in [str(t) for t in _as_list(node.get("@type"))]


def _walk(node: Any) -> Iterator[dict[str, Any]]:  # noqa: ANN401
    """Yield every dict in a JSON-LD tree (handles @graph, lists, nested items)."""
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for value in node.values():
            if isinstance(value, dict | list):
                yield from _walk(value)


def _number(value: Any) -> float | None:  # noqa: ANN401
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _review_text(review: Any) -> str:  # noqa: ANN401
    if not isinstance(review, dict):
        return ""
    text = str(review.get("reviewBody") or review.get("description") or "").strip()
    text = " ".join(text.split())[:REVIEW_CHARS]
    rating = review.get("reviewRating")
    score = _number(rating.get("ratingValue")) if isinstance(rating, dict) else None
    return f"{score:g}/5: {text}" if score is not None and text else text


def product_rating(node: dict[str, Any]) -> Rating | None:
    """Rating and a few review excerpts a Schema.org Product declares, if any."""
    aggregate = node.get("aggregateRating")
    aggregate = aggregate if isinstance(aggregate, dict) else {}
    value = _number(aggregate.get("ratingValue"))
    best = _number(aggregate.get("bestRating")) or 5
    reviews = [t for r in _as_list(node.get("review")) if (t := _review_text(r))]
    if value is None or not 0 <= value <= best:
        return None
    count = _number(aggregate.get("reviewCount") or aggregate.get("ratingCount"))
    return Rating(
        value=value,
        best=best,
        count=int(count) if count and count > 0 else None,
        reviews=tuple(reviews[:MAX_REVIEWS]),
    )


def _products(html: str) -> Iterator[dict[str, Any]]:
    for match in _LD_JSON.finditer(html):
        try:
            data = json.loads(match.group(1).strip())
        except ValueError:
            continue
        for node in _walk(data):
            if _has_type(node, "Product"):
                yield node


def extract_rating(html: str) -> Rating | None:
    """The first rating declared by a Schema.org Product in the page's JSON-LD."""
    for node in _products(html):
        if rating := product_rating(node):
            return rating
    return None


def _offer_prices(offers: Any) -> list[tuple[dict[str, Any], Decimal]]:  # noqa: ANN401
    found = []
    for offer in _as_list(offers):
        if not isinstance(offer, dict):
            continue
        # AggregateOffer: lowPrice, or nested offers
        price = parse_price(offer.get("price"))
        if price is None:
            price = parse_price(offer.get("lowPrice"))
        if price is not None:
            found.append((offer, price))
        elif "offers" in offer:
            found.extend(_offer_prices(offer["offers"]))
    return found


def extract_offers(
    html: str, url: str, merchant: str = "", include_used: bool = False
) -> list[Offer]:
    """Offers declared as Schema.org JSON-LD Product on a page. Never raises on bad markup."""
    offers: list[Offer] = []
    for node in _products(html):
        if "offers" not in node:
            continue
        description = " ".join(str(node.get("description") or "").split())[:DESCRIPTION_CHARS]
        for offer, price in _offer_prices(node["offers"]):
            if not include_used and is_second_hand(offer.get("itemCondition")):
                continue  # the user compares new products
            offers.append(
                Offer(
                    merchant=merchant,
                    product_name=str(node.get("name") or "").strip() or url,
                    url=url,
                    price=price,
                    currency=str(offer.get("priceCurrency") or "EUR"),
                    availability=parse_availability(offer.get("availability")),
                    image=product_image(node, url),
                    rating=product_rating(node),
                    description=description,
                )
            )
    return offers
