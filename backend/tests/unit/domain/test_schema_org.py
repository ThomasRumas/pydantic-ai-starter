from __future__ import annotations

import json
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st
from src.domain.schema_org import (
    extract_offers,
    extract_rating,
    og_image,
    parse_availability,
    parse_price,
    safe_image,
)
from src.domain.shopping import Availability

prices = st.decimals(min_value="0.01", max_value="99999.99", places=2)


def ld_page(*blocks: object) -> str:
    return "".join(f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in blocks)


@given(prices)
def test_parse_price_formats(price: Decimal) -> None:
    for text in (
        f"{price}",
        f"{price}".replace(".", ","),
        f"{price:,.2f} €",
        f"{price:,.2f}".replace(",", " ").replace(".", ",") + " €",
    ):
        assert parse_price(text) == price


@given(
    st.one_of(
        st.none(),
        st.booleans(),
        st.text(alphabet="abc -€", max_size=8),
        st.just("0"),
        st.just("-5"),
    )
)
def test_parse_price_rejects_garbage(value: object) -> None:
    assert parse_price(value) is None


@given(
    st.sampled_from(["InStock", "OutOfStock", "PreOrder", "Weird"]),
    st.sampled_from(["http", "https"]),
)
def test_availability_ignores_scheme(name: str, scheme: str) -> None:
    expected = {
        "InStock": Availability.IN_STOCK,
        "OutOfStock": Availability.OUT_OF_STOCK,
        "PreOrder": Availability.PREORDER,
    }.get(name, Availability.UNKNOWN)
    assert parse_availability(f"{scheme}://schema.org/{name}") == expected


@given(prices, st.sampled_from(["offer", "list", "aggregate", "graph", "type_list"]))
def test_extract_offers_shapes(price: Decimal, shape: str) -> None:
    offer = {
        "@type": "Offer",
        "price": str(price),
        "priceCurrency": "EUR",
        "availability": "https://schema.org/InStock",
    }
    product = {
        "@type": "Product",
        "name": "Mouse X",
        "description": "Silent clicks",
        "offers": offer,
    }
    block: object = product
    if shape == "list":
        product["offers"] = [offer]
    elif shape == "aggregate":
        product["offers"] = {"@type": "AggregateOffer", "lowPrice": str(price)}
    elif shape == "graph":
        block = {"@context": "https://schema.org", "@graph": [{"@type": "Organization"}, product]}
    elif shape == "type_list":
        product["@type"] = ["Product", "IndividualProduct"]
    found = extract_offers(ld_page(block), "https://m/x", "M")
    assert [(o.product_name, o.price, o.merchant, o.description) for o in found] == [
        ("Mouse X", price, "M", "Silent clicks")
    ]


@given(st.text())
def test_extract_offers_never_raises(garbage: str) -> None:
    html = f'<script type="application/ld+json">{garbage}</script>' + ld_page(
        {"@type": "Product", "name": "ok", "offers": {"price": "5"}}
    )
    assert [o.price for o in extract_offers(html, "u")] == [Decimal(5)]


def test_extract_offers_skips_second_hand_unless_asked() -> None:
    html = ld_page(
        {
            "@type": "Product",
            "name": "n",
            "offers": {"price": "5", "itemCondition": "https://schema.org/UsedCondition"},
        }
    )
    assert extract_offers(html, "u") == []
    assert len(extract_offers(html, "u", include_used=True)) == 1


def test_extract_rating_reads_aggregate_and_reviews() -> None:
    html = ld_page(
        {
            "@type": "Product",
            "aggregateRating": {"ratingValue": "4,6", "reviewCount": "51"},
            "review": [{"reviewBody": "Great", "reviewRating": {"ratingValue": 5}}],
        }
    )
    rating = extract_rating(html)
    assert rating is not None
    assert (rating.value, rating.best, rating.count) == (4.6, 5, 51)
    assert rating.reviews == ("5/5: Great",)


@given(st.text(max_size=20))
def test_safe_image_only_returns_absolute_http_urls(path: str) -> None:
    image = safe_image(path, "https://shop.example/p/1")
    assert image == "" or image.startswith(("http://", "https://"))


def test_safe_image_rejects_other_schemes_and_reads_image_objects() -> None:
    assert safe_image("javascript:alert(1)", "https://s/") == ""
    assert safe_image({"url": "/a b.png"}, "https://s/x") == "https://s/a%20b.png"


def test_og_image_is_a_fallback() -> None:
    html = '<meta property="og:image" content="/img.png">'
    assert og_image(html, "https://s/p") == "https://s/img.png"
    assert og_image("<html></html>", "https://s/p") == ""
