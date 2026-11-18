"""Merchants searched by the shopping specialist. Edit this list to add or remove merchants."""

from __future__ import annotations

import re

from src.domain.shopping import Merchant

MERCHANTS = (
    Merchant(
        "LDLC",
        "https://www.ldlc.com/recherche/{query}/",
        re.compile(r"ldlc\.com/fiche/PB\d+"),
    ),
    Merchant(
        "Materiel.net",
        "https://www.materiel.net/recherche/{query}/",
        re.compile(r"materiel\.net/produit/\d+"),
    ),
    Merchant(
        "Fnac",
        "https://www.fnac.com/SearchResult/ResultList.aspx?Search={query}",
        re.compile(r"fnac\.com/.+/a\d+"),
    ),
    Merchant(
        "Boulanger",
        "https://www.boulanger.com/resultats?tr={query}",
        re.compile(r"boulanger\.com/ref/\d+"),
    ),
    # Amazon blocks automated browsers (HTTP 202 challenge): failures are reported, not bypassed.
    Merchant(
        "Amazon.fr",
        "https://www.amazon.fr/s?k={query}",
        re.compile(r"amazon\.fr/(?:[^/]+/)?dp/[A-Z0-9]{10}"),
        reliable=False,
    ),
)
