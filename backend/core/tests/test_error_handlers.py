"""Regression test: Django-level 404s and 500s use the standard error envelope (§7).

``core.exceptions.global_exception_handler`` only sees exceptions raised inside
a DRF view. An unrouted URL (``GET /api/v1/does-not-exist/``) never reaches one,
and neither does an exception raised by middleware or a plain Django view —
until 2026-09-27 both fell through to Django's default HTML ``Not Found`` /
``Server Error`` pages, so a client branching on ``error.code`` got an HTML
body it could not parse. ``core/urls.py`` now names JSON ``handler404`` and
``handler500`` that emit the same envelope the DRF handler does.

``handler404``/``handler500`` only apply when ``DEBUG`` is False (with DEBUG
on, Django renders its technical pages instead), so every test pins it.

See ``core/docs/DEBUG_HISTORY.md`` (2026-09-27).

This module doubles as a URLconf for the 500 test: it serves the real routes
plus one that raises, and inherits whatever error handlers ``core.urls`` names.
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.test import Client, SimpleTestCase, override_settings
from django.urls import path

import core.urls as core_urls
from core.constants import ErrorCode

_SECRET_DETAIL = "boom: secret-internal-detail"


def _explode(request: HttpRequest) -> HttpResponse:
    raise RuntimeError(_SECRET_DETAIL)


urlpatterns = [*core_urls.urlpatterns, path("__explode__/", _explode)]
handler404 = getattr(core_urls, "handler404", None)
handler500 = getattr(core_urls, "handler500", None)


@override_settings(DEBUG=False)
class TestNotFoundHandler(SimpleTestCase):
    def _assert_not_found_envelope(self, url: str) -> None:
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(
            response.json(),
            {
                "success": False,
                "error": {"code": ErrorCode.NOT_FOUND, "message": "Not found.", "details": {}},
                "meta": {},
            },
        )
        # Still passes back through the middleware stack.
        self.assertTrue(response.has_header("X-Request-ID"))

    def test_unrouted_api_url_returns_the_standard_envelope(self) -> None:
        self._assert_not_found_envelope("/api/v1/does-not-exist/")

    def test_unrouted_url_outside_the_api_prefix_returns_the_standard_envelope(self) -> None:
        self._assert_not_found_envelope("/no-such-page/")


@override_settings(DEBUG=False, ROOT_URLCONF=__name__)
class TestServerErrorHandler(SimpleTestCase):
    def test_unhandled_exception_outside_drf_returns_the_standard_envelope(self) -> None:
        client = Client(raise_request_exception=False)
        response = client.get("/__explode__/")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(
            response.json(),
            {
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_SERVER_ERROR,
                    "message": "An unexpected error occurred.",
                    "details": {},
                },
                "meta": {},
            },
        )
        body = response.content.decode()
        self.assertNotIn(_SECRET_DETAIL, body)
        self.assertNotIn("Traceback", body)
        self.assertTrue(response.has_header("X-Request-ID"))
