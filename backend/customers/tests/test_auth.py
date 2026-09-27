"""Registration, login, lockout, refresh rotation, and cross-surface token isolation."""

from __future__ import annotations

from datetime import timedelta
from unittest import mock

from authenticate import services as staff_services
from authenticate.constants import AuthorityType
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from customers.constants import LOCKOUT_COOLOFF_MINUTES, LOCKOUT_FAILURE_LIMIT, ErrorCode
from customers.models import Customer, CustomerSession
from customers.services import (
    block_customer,
    change_password,
    login_customer,
    refresh_customer_session,
)
from customers.tests.factories import STRONG_PW, customer_client, make_customer, trust_device


def _staff_admin():
    return staff_services.create_account(
        username="adminc",
        password=STRONG_PW,
        authority_type=AuthorityType.ADMIN,
        provisioned_via="admin_created",
        must_change_password=False,
        display_name="A",
    )


class RegistrationTests(APITestCase):
    """Registration never reveals whether an address already has an account (ROADMAP.md §17)."""

    def test_register_success_and_envelope(self) -> None:
        response = self.client.post(
            reverse("v1:customers:register"),
            {"email": "Ram@Example.com", "password": STRONG_PW, "name": "Ram Thapa"},
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"], {})
        customer = Customer.objects.get(email="ram@example.com")
        self.assertIsNone(customer.email_verified_at)

    def test_register_duplicate_email_answers_the_same(self) -> None:
        make_customer()
        new = self.client.post(
            reverse("v1:customers:register"), {"email": "new@example.com", "password": STRONG_PW, "name": "New"}
        )
        taken = self.client.post(
            reverse("v1:customers:register"),
            {"email": "SITA@example.com", "password": STRONG_PW, "name": "Other"},
        )
        self.assertEqual(taken.status_code, new.status_code)
        self.assertEqual(taken.data, new.data)
        self.assertEqual(Customer.objects.filter(email="sita@example.com").count(), 1)
        self.assertEqual(Customer.objects.get(email="sita@example.com").name, "Sita Sharma")

    def test_register_weak_password(self) -> None:
        response = self.client.post(
            reverse("v1:customers:register"),
            {"email": "weak@example.com", "password": "short", "name": "Weak"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PASSWORD_WEAK)
        self.assertFalse(Customer.objects.filter(email="weak@example.com").exists())


class LoginTests(APITestCase):
    """Password checks on a trusted device; the code step is in test_email_security."""

    def setUp(self) -> None:
        self.customer = make_customer()
        self.trust = trust_device(self.customer, "web")

    def _login(self, password: str = STRONG_PW):
        return self.client.post(
            reverse("v1:customers:login"),
            {"email": "sita@example.com", "password": password, "device_id": "web", "trust_token": self.trust},
            format="json",
        )

    def test_login_success_returns_tokens(self) -> None:
        response = self._login()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data["data"])
        self.assertIn("refresh", response.data["data"])
        self.assertEqual(response.data["data"]["customer"]["email"], "sita@example.com")

    def test_login_wrong_password_and_unknown_email_same_code(self) -> None:
        wrong = self._login("Wrong-Password-99")
        self.assertEqual(wrong.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(wrong.data["error"]["code"], ErrorCode.CREDENTIALS_INVALID)
        unknown = self.client.post(
            reverse("v1:customers:login"),
            {"email": "nobody@example.com", "password": STRONG_PW, "device_id": "web"},
            format="json",
        )
        self.assertEqual(unknown.data["error"]["code"], ErrorCode.CREDENTIALS_INVALID)

    def test_lockout_after_five_failures(self) -> None:
        for _ in range(5):
            self._login("Wrong-Password-99")
        locked = self._login()  # correct password, but locked
        self.assertEqual(locked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(locked.data["error"]["code"], ErrorCode.ACCOUNT_LOCKED)
        # The refusal says when the lock ends (storefront 1.6); it already
        # confirms the account exists, so the time reveals nothing more.
        self.customer.refresh_from_db()
        self.assertEqual(
            locked.data["error"]["details"],
            {"locked_until": self.customer.lockout_until.isoformat().replace("+00:00", "Z")},
        )

    def test_lockout_expires(self) -> None:
        for _ in range(5):
            self._login("Wrong-Password-99")
        Customer.objects.filter(pk=self.customer.pk).update(
            lockout_until=timezone.now() - timezone.timedelta(minutes=1)
        )
        response = self._login()
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_blocked_account_refused(self) -> None:
        block_customer(actor=_staff_admin(), customer=self.customer, reason="fraud")
        response = self._login()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], ErrorCode.ACCOUNT_BLOCKED)


class RefreshRotationTests(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        _, _, self.access, self.refresh = login_customer(
            email="sita@example.com", password=STRONG_PW, device_id="web", trust_secret=trust_device(self.customer)
        )

    def test_refresh_rotates(self) -> None:
        response = self.client.post(reverse("v1:customers:refresh"), {"refresh": self.refresh})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        new_refresh = response.data["data"]["refresh"]
        self.assertNotEqual(new_refresh, self.refresh)

    def test_reuse_revokes_family(self) -> None:
        refresh_customer_session(raw_refresh=self.refresh)
        response = self.client.post(reverse("v1:customers:refresh"), {"refresh": self.refresh})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], ErrorCode.REFRESH_REUSED)
        self.assertFalse(CustomerSession.objects.filter(customer=self.customer, is_active=True).exists())

    def test_garbage_refresh_invalid(self) -> None:
        response = self.client.post(reverse("v1:customers:refresh"), {"refresh": "not-a-token"})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], ErrorCode.REFRESH_INVALID)

    def test_rotation_keeps_the_absolute_expiry(self) -> None:
        """Regression (2026-09-27): each rotation issued the replacement with a
        fresh 7-day absolute expiry, so a session refreshed at least every 12
        hours never expired. The limit now runs from sign-in, as on staff."""
        deadline = CustomerSession.objects.get(customer=self.customer, is_active=True).expires_at
        refresh = self.refresh
        moment = timezone.now()
        with mock.patch("django.utils.timezone.now") as now:
            while True:
                moment += timedelta(hours=11)
                now.return_value = moment
                if moment >= deadline:
                    break
                _, session, _, refresh = refresh_customer_session(raw_refresh=refresh)
                self.assertEqual(session.expires_at, deadline)
                self.assertEqual(session.idle_expires_at, moment + timedelta(hours=12))
            response = self.client.post(reverse("v1:customers:refresh"), {"refresh": refresh})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], ErrorCode.REFRESH_INVALID)
        self.assertFalse(CustomerSession.objects.filter(customer=self.customer, is_active=True).exists())

    def test_password_change_revokes_sessions(self) -> None:
        change_password(customer=self.customer, current_password=STRONG_PW, new_password="An0ther-Strong-Pass-18")
        self.assertFalse(CustomerSession.objects.filter(customer=self.customer, is_active=True).exists())
        client = self.client
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access}")
        response = client.get(reverse("v1:customers:me"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class TokenIsolationTests(APITestCase):
    """A staff token must never act as a customer, nor a customer token as staff."""

    def setUp(self) -> None:
        self.customer = make_customer()
        self.staff = _staff_admin()

    def test_staff_token_rejected_on_customer_surface(self) -> None:
        session, _ = staff_services.issue_session(user=self.staff, device_id="staff-dev")
        staff_access = staff_services.build_access_token(self.staff, session, must_change_password=False)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_access}")
        response = self.client.get(reverse("v1:customers:me"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_token_rejected_on_staff_surface(self) -> None:
        client = customer_client(self.customer)
        for url in (
            reverse("v1:customers:admin-list"),
            reverse("v1:inventory:product-list"),
            reverse("v1:audit:event-list"),
        ):
            response = client.get(url)
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED, url)

    def test_device_eviction_over_limit(self) -> None:
        from customers.services import issue_customer_session

        for index in range(6):
            issue_customer_session(customer=self.customer, device_id=f"device-{index}")
        active = CustomerSession.objects.filter(customer=self.customer, is_active=True)
        self.assertEqual(active.count(), 5)
        self.assertFalse(active.filter(device_id="device-0").exists())


class ResetThrottleKeyTests(APITestCase):
    """Regression (2026-09-27): the per-email reset throttle read ``request.data``
    before the serializer ran, so a JSON array body raised ``AttributeError``
    (``list.get``) — an unauthenticated 500 on ``password/reset/``. The rate is
    live in production, so the test turns it on.
    """

    def setUp(self) -> None:
        from django.core.cache import cache

        from customers.views import _ResetEmailThrottle

        cache.clear()
        self.addCleanup(cache.clear)
        rates = {**_ResetEmailThrottle.THROTTLE_RATES, "customer_password_reset_email": "100/minute"}
        patcher = mock.patch.object(_ResetEmailThrottle, "THROTTLE_RATES", rates)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _assert_validation_error(self, response: object) -> None:
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")

    def test_a_json_array_body(self) -> None:
        self._assert_validation_error(
            self.client.post(reverse("v1:customers:password-reset"), ["sita@example.com"], format="json")
        )

    def test_a_non_string_email(self) -> None:
        for email in (["sita@example.com"], {"a": 1}, None, True, 5):
            response = self.client.post(reverse("v1:customers:password-reset"), {"email": email}, format="json")
            self._assert_validation_error(response)


class UnknownEmailLockoutTests(APITestCase):
    """Regression (2026-09-27 audit): login told an unknown email from a real one.

    Two oracles. An unknown email hashed twice (``make_password`` then
    ``check_password``) against once for a real account, so it answered slower;
    and only a real account ever reached ``CUSTOMERS_ACCOUNT_LOCKED``, so five
    wrong passwords proved the address had an account. An unknown email now
    costs one check against one precomputed hash and locks exactly like a real
    account (owner decision: lock unknown emails too, keep the 429).
    """

    UNKNOWN = "nobody@example.com"

    def setUp(self) -> None:
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)
        self.customer = make_customer()
        self.trust = trust_device(self.customer, "web")

    def _login(self, email: str, password: str = "Wrong-Password-99"):
        return self.client.post(
            reverse("v1:customers:login"),
            {"email": email, "password": password, "device_id": "web", "trust_token": self.trust},
            format="json",
        )

    @staticmethod
    def _shape(response) -> tuple[int, dict]:
        """The response with the lock's end time blanked (it differs by milliseconds)."""
        body = {**response.data, "error": {**response.data["error"]}}
        details = body["error"].get("details")
        if details and "locked_until" in details:
            body["error"]["details"] = {**details, "locked_until": "<time>"}
        return response.status_code, body

    def test_an_unknown_email_locks_after_the_same_number_of_failures(self) -> None:
        for _ in range(LOCKOUT_FAILURE_LIMIT):
            failure = self._login(self.UNKNOWN)
            self.assertEqual(failure.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertEqual(failure.data["error"]["code"], ErrorCode.CREDENTIALS_INVALID)
        before = timezone.now()
        locked = self._login(self.UNKNOWN)
        self.assertEqual(locked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(locked.data["error"]["code"], ErrorCode.ACCOUNT_LOCKED)
        self.assertEqual(set(locked.data["error"]["details"]), {"locked_until"})
        until = locked.data["error"]["details"]["locked_until"]
        self.assertTrue(until.endswith("Z"), until)
        ends = timezone.datetime.fromisoformat(until.replace("Z", "+00:00"))
        window = timedelta(minutes=LOCKOUT_COOLOFF_MINUTES)
        self.assertTrue(before - timedelta(seconds=5) < ends - window <= before + timedelta(seconds=1), until)

    def test_known_and_unknown_emails_answer_identically_through_the_lock(self) -> None:
        for _ in range(LOCKOUT_FAILURE_LIMIT + 1):
            known, unknown = self._login("sita@example.com"), self._login(self.UNKNOWN)
            self.assertEqual(self._shape(known), self._shape(unknown))
        self.assertEqual(known.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_case_and_spacing_do_not_reset_the_count(self) -> None:
        variants = ("Nobody@Example.com", " NOBODY@example.com", "nobody@EXAMPLE.COM", "NoBody@example.com")
        for email in (*variants, self.UNKNOWN):
            self._login(email)
        self.assertEqual(self._login(self.UNKNOWN).data["error"]["code"], ErrorCode.ACCOUNT_LOCKED)

    def test_the_cache_never_holds_the_raw_email(self) -> None:
        from django.core.cache import cache

        for _ in range(LOCKOUT_FAILURE_LIMIT):
            self._login(self.UNKNOWN)
        keys = " ".join(str(key) for key in cache._cache)  # LocMemCache in tests
        self.assertTrue(keys)
        self.assertNotIn("nobody", keys.lower())

    def test_an_unknown_email_costs_one_check_against_one_precomputed_hash(self) -> None:
        from customers import services

        dummy = getattr(services, "_dummy_password_hash", None)
        if dummy is not None:
            dummy.cache_clear()
        with (
            mock.patch("customers.services.make_password", wraps=services.make_password) as made,
            mock.patch("customers.services.check_password", wraps=services.check_password) as checked,
        ):
            for _ in range(3):
                self._login(self.UNKNOWN)
            self.assertEqual(made.call_count, 1)  # the dummy hash, once for the process
            self.assertEqual(checked.call_count, 3)  # one check per attempt, like a real account
            self._login("sita@example.com")
            self.assertEqual((made.call_count, checked.call_count), (1, 4))

    def test_the_lock_is_checked_before_the_password_for_both(self) -> None:
        from customers import services

        for _ in range(LOCKOUT_FAILURE_LIMIT):
            self._login(self.UNKNOWN)
            self._login("sita@example.com")
        with mock.patch("customers.services.check_password", wraps=services.check_password) as checked:
            self.assertEqual(self._login(self.UNKNOWN).status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertEqual(self._login("sita@example.com").status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(checked.call_count, 0)
