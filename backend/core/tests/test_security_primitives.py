"""Shared auth primitives: ``core.security`` and ``core.network.submitted_text``.

Both sign-in surfaces (authenticate, customers) use these; until 2026-09-27
each carried its own copy. The tests pin the behaviour both copies had.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from core.network import submitted_text
from core.security import (
    credentials_predate_password_change,
    hash_opaque_token,
    new_opaque_token,
    session_lifetimes,
)


class OpaqueTokenTests(SimpleTestCase):
    def test_new_tokens_are_url_safe_random_and_sized_by_bytes(self) -> None:
        tokens = {new_opaque_token(32) for _ in range(50)}
        self.assertEqual(len(tokens), 50)
        for token in tokens:
            self.assertEqual(len(token), 43)  # 32 bytes, base64url without padding
            self.assertRegex(token, r"^[A-Za-z0-9_-]+$")
        self.assertEqual(len(new_opaque_token(48)), 64)

    def test_the_stored_form_is_the_sha256_hex_digest(self) -> None:
        raw = new_opaque_token(48)
        self.assertEqual(hash_opaque_token(raw), hashlib.sha256(raw.encode("utf-8")).hexdigest())
        self.assertEqual(hash_opaque_token(raw), hash_opaque_token(raw))
        self.assertNotEqual(hash_opaque_token(raw), hash_opaque_token(raw + "x"))


class SessionLifetimeTests(SimpleTestCase):
    @override_settings(AUTH_SESSION_IDLE_LIFETIME=timedelta(hours=3), AUTH_SESSION_ABSOLUTE_LIFETIME=timedelta(days=2))
    def test_idle_and_absolute_expiry_come_from_settings(self) -> None:
        start = timezone.now()
        self.assertEqual(session_lifetimes(start), (start + timedelta(hours=3), start + timedelta(days=2)))

    def test_now_defaults_to_the_current_time(self) -> None:
        before = timezone.now()
        idle, absolute = session_lifetimes()
        after = timezone.now()
        self.assertTrue(
            before + settings.AUTH_SESSION_IDLE_LIFETIME <= idle <= after + settings.AUTH_SESSION_IDLE_LIFETIME
        )
        self.assertEqual(
            absolute - idle, settings.AUTH_SESSION_ABSOLUTE_LIFETIME - settings.AUTH_SESSION_IDLE_LIFETIME
        )


class CredentialsPredatePasswordChangeTests(SimpleTestCase):
    def setUp(self) -> None:
        self.change = timezone.now()

    def test_no_password_change_means_nothing_predates_it(self) -> None:
        self.assertFalse(
            credentials_predate_password_change(
                auth_time=self.change - timedelta(days=1), created_at=self.change, password_changed_at=None
            )
        )

    def test_auth_time_decides_when_present(self) -> None:
        earlier, later = self.change - timedelta(seconds=1), self.change + timedelta(seconds=1)
        # created_at is ignored when auth_time is set (rotation carries auth_time forward).
        self.assertTrue(
            credentials_predate_password_change(auth_time=earlier, created_at=later, password_changed_at=self.change)
        )
        self.assertFalse(
            credentials_predate_password_change(auth_time=later, created_at=earlier, password_changed_at=self.change)
        )
        # Proven at the very moment of the change is not "before" it.
        self.assertFalse(
            credentials_predate_password_change(
                auth_time=self.change, created_at=earlier, password_changed_at=self.change
            )
        )

    def test_created_at_is_the_fallback(self) -> None:
        self.assertTrue(
            credentials_predate_password_change(
                auth_time=None, created_at=self.change - timedelta(seconds=1), password_changed_at=self.change
            )
        )
        self.assertFalse(
            credentials_predate_password_change(
                auth_time=None, created_at=self.change + timedelta(seconds=1), password_changed_at=self.change
            )
        )


class SubmittedTextTests(SimpleTestCase):
    @staticmethod
    def _request(data: object) -> SimpleNamespace:
        return SimpleNamespace(data=data)

    def test_text_is_returned_raw_for_the_caller_to_normalize(self) -> None:
        for accept_numbers in (True, False):
            self.assertEqual(
                submitted_text(self._request({"email": "  Ram@Example.com "}), "email", accept_numbers=accept_numbers),
                "  Ram@Example.com ",
            )

    def test_a_non_object_body_or_missing_field_gives_no_key(self) -> None:
        for body in ([{"email": "a@b.c"}], "a@b.c", None, 5, {"other": "x"}):
            for accept_numbers in (True, False):
                self.assertEqual(submitted_text(self._request(body), "email", accept_numbers=accept_numbers), "")

    def test_non_text_values_give_no_key(self) -> None:
        for value in (None, True, False, ["a"], {"a": 1}):
            for accept_numbers in (True, False):
                self.assertEqual(
                    submitted_text(self._request({"f": value}), "f", accept_numbers=accept_numbers), "", value
                )

    def test_numbers_are_text_only_when_accepted(self) -> None:
        # authenticate's username/identifier throttles accept them (a CharField
        # reads 5 as "5"); customers' reset-email throttle does not.
        self.assertEqual(submitted_text(self._request({"f": 5}), "f", accept_numbers=True), "5")
        self.assertEqual(submitted_text(self._request({"f": 1.5}), "f", accept_numbers=True), "1.5")
        self.assertEqual(submitted_text(self._request({"f": 5}), "f", accept_numbers=False), "")
        self.assertEqual(submitted_text(self._request({"f": 1.5}), "f", accept_numbers=False), "")
