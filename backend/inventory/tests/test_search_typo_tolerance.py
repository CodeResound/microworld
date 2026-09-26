"""PostgreSQL-only: storefront search tolerates typos (storefront request 0.7).

The contract promised typo-tolerant search while the code did a plain
substring match, so "thinkpda" found nothing. A substring match still runs
first; only when it finds nothing does a pg_trgm word-similarity match on
product and brand names run. SQLite has no pg_trgm, so this runs only under
`core.settings.testing_postgres` (`scripts/ci.sh test-postgres`).
"""

from __future__ import annotations

from unittest import skipUnless

from authenticate.constants import AuthorityType
from django.db import connection
from django.urls import reverse
from rest_framework.test import APITestCase

from inventory.models import Brand
from inventory.tests.factories import make_product, make_taxonomy, make_user

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "pg_trgm similarity; run with --ds=core.settings.testing_postgres",
)


@requires_postgres
class TypoTolerantSearchTests(APITestCase):
    def setUp(self) -> None:
        admin = make_user("adm-search", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        make_product(self.taxonomy, admin)  # Zephyrus G14, brand Asus
        lenovo = Brand.objects.create(name="Lenovo", slug="lenovo")
        self.taxonomy["brand"] = lenovo
        make_product(self.taxonomy, admin, name="ThinkPad X1 Carbon", slug="thinkpad-x1", sku="TP-X1")

    def _search(self, query: str, **extra: str) -> list[str]:
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"q": query, **extra})
        self.assertEqual(response.status_code, 200)
        return [row["slug"] for row in response.data["data"]]

    def test_a_misspelled_product_name_still_matches(self) -> None:
        self.assertEqual(self._search("thinkpda"), ["thinkpad-x1"])
        self.assertEqual(self._search("zephyrs"), ["zephyrus-g14"])

    def test_a_misspelled_brand_name_still_matches(self) -> None:
        self.assertEqual(self._search("lenvo"), ["thinkpad-x1"])

    def test_an_unrelated_word_matches_nothing(self) -> None:
        self.assertEqual(self._search("mouse"), [])

    def test_a_substring_match_wins_over_the_fuzzy_one(self) -> None:
        # "zeph" is a substring of Zephyrus only; the fuzzy fallback never runs.
        self.assertEqual(self._search("zeph"), ["zephyrus-g14"])

    def test_the_fuzzy_match_respects_a_chosen_ordering(self) -> None:
        self.assertEqual(self._search("thinkpda", ordering="price_desc"), ["thinkpad-x1"])
        response = self.client.get(
            reverse("v1:inventory:public-product-list"), {"q": "thinkpda", "include_facets": "1"}
        )
        self.assertEqual(response.data["meta"]["count"], 1)
        self.assertEqual([row["name"] for row in response.data["meta"]["facets"]["brands"]], ["Lenovo"])

    def test_autocomplete_suggests_the_closest_names(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "thinkpda"})
        self.assertEqual([row["name"] for row in response.data["data"]["products"]], ["ThinkPad X1 Carbon"])
