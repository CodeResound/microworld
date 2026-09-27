"""Regressions for the 2026-09-27 remaining-audit batch (owner-approved).

One class per finding. Real concurrency (row locks, a unique index waiting on
another transaction) is exercised in ``test_transaction_safety.py`` on
PostgreSQL; the tests here pin the behaviour every backend can show.
"""

from __future__ import annotations

import unicodedata
from datetime import timedelta
from io import StringIO
from unittest import mock

from audit.models import AuditEvent
from authenticate.constants import AuthorityType
from django.core import mail
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from inventory.models import Brand
from inventory.tests.factories import make_product, make_taxonomy, token_for
from inventory.tests.factories import make_user as make_staff_user
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from customers import selectors, services
from customers.constants import ErrorCode, ReviewStatus, SessionRevocationReason
from customers.models import Address, Customer, CustomerSession, Review
from customers.tests.factories import STRONG_PW, customer_client, make_customer, trust_device
from customers.tests.test_email_security import NEW_PW, _Api, mail_to, run_worker, token_from


def _staff_client(staff) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(staff)}")
    return client


# --- D-a: the "this wasn't me" link dies once the change is settled -------------


class RevertLinkLifetimeTests(_Api):
    """Owner decision D-a: a revert link stops working once the new address is
    verified AND the password was changed after the email change."""

    def setUp(self) -> None:
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)

    def _request_change(self, new: str = "new@example.com") -> str:
        response = self.client_c.post(
            reverse("v1:customers:email-change"), {"new_email": new, "current_password": STRONG_PW}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        run_worker()
        return token_from(mail_to("sita@example.com")[0])

    def _verify(self, new: str = "new@example.com") -> None:
        response = self.client.post(
            reverse("v1:customers:verify-email"), {"token": token_from(mail_to(new)[0])}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def _revert(self, token: str):
        return self.client.post(reverse("v1:customers:email-revert"), {"token": token}, format="json")

    def test_refused_after_verification_then_a_password_change(self) -> None:
        revert = self._request_change()
        self._verify()
        self.customer.refresh_from_db()
        services.change_password(customer=self.customer, current_password=STRONG_PW, new_password=NEW_PW)
        response = self._revert(revert)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.TOKEN_INVALID)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.email, "new@example.com")

    def test_still_works_after_a_password_change_while_the_change_is_pending(self) -> None:
        revert = self._request_change()
        self.customer.refresh_from_db()
        services.change_password(customer=self.customer, current_password=STRONG_PW, new_password=NEW_PW)
        self.assertEqual(self._revert(revert).status_code, status.HTTP_200_OK)

    def test_still_works_after_verification_without_a_password_change(self) -> None:
        revert = self._request_change()
        self._verify()
        self.assertEqual(self._revert(revert).status_code, status.HTTP_200_OK)

    def test_no_link_is_minted_for_a_change_already_settled(self) -> None:
        """The worker may send the notice late; a settled change gets no live link."""
        self.client_c.post(
            reverse("v1:customers:email-change"),
            {"new_email": "new@example.com", "current_password": STRONG_PW},
            format="json",
        )
        later = timezone.now() + timedelta(seconds=5)
        Customer.objects.filter(pk=self.customer.pk).update(
            email="new@example.com", pending_email="", email_verified_at=later, password_changed_at=later
        )
        run_worker()
        self.assertEqual(mail_to("sita@example.com"), [])


# --- 1: moderation carries the version the moderator read -----------------------


class ModerationVersionTests(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.staff = make_staff_user("adm-version", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.staff)
        self.review = services.submit_review(customer=self.customer, product=self.product, rating=5, body="Good.")
        self.staff_client = _staff_client(self.staff)
        self.url = reverse("v1:customers:moderate", args=[self.review.pk])

    def _queue_row(self) -> dict:
        rows = self.staff_client.get(reverse("v1:customers:moderation-queue")).data["data"]
        return next(row for row in rows if row["id"] == str(self.review.pk))

    def test_the_version_is_required(self) -> None:
        response = self.staff_client.post(self.url, {"approve": True}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertIn("expected_updated_at", response.data["error"]["details"])

    def test_the_version_from_the_queue_moderates(self) -> None:
        row = self._queue_row()
        response = self.staff_client.post(
            self.url, {"approve": True, "expected_updated_at": row["updated_at"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["data"]["status"], ReviewStatus.PUBLISHED)

    def test_text_edited_after_it_was_read_is_not_approved(self) -> None:
        row = self._queue_row()
        edited = customer_client(self.customer).patch(
            reverse("v1:customers:my-review-detail", args=[self.review.pk]), {"body": "Spam now."}, format="json"
        )
        self.assertEqual(edited.status_code, status.HTTP_200_OK)
        response = self.staff_client.post(
            self.url, {"approve": True, "expected_updated_at": row["updated_at"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.REVIEW_CHANGED)
        self.review.refresh_from_db()
        self.assertEqual((self.review.status, self.review.body), (ReviewStatus.PENDING, "Spam now."))


# --- 2: a JSON array body is a 400, never a 500 ----------------------------------


class NonObjectBodyTests(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)
        self.staff = make_staff_user("adm-body", AuthorityType.ADMIN)

    def _assert_validation_error(self, response) -> None:
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")

    def test_customer_writes(self) -> None:
        for name in ("wishlist", "my-reviews", "stock-alert-list"):
            with self.subTest(name):
                self._assert_validation_error(self.client_c.post(reverse(f"v1:customers:{name}"), [], format="json"))

    def test_admin_restore(self) -> None:
        url = reverse("v1:customers:admin-restore", args=[self.customer.pk])
        self._assert_validation_error(_staff_client(self.staff).post(url, [], format="json"))

    def test_restore_reason_is_bounded_and_normalized(self) -> None:
        Customer.objects.filter(pk=self.customer.pk).update(is_active=False, blocked_reason="x")
        url = reverse("v1:customers:admin-restore", args=[self.customer.pk])
        staff = _staff_client(self.staff)
        self._assert_validation_error(staff.post(url, {"reason": "r" * 256}, format="json"))
        decomposed = unicodedata.normalize("NFD", "Café appeal")
        response = staff.post(url, {"reason": decomposed}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        event = AuditEvent.objects.get(action="customer_restored")
        self.assertEqual(event.reason, unicodedata.normalize("NFC", "Café appeal"))


# --- 3: a profile edit never writes back fields it did not change ----------------


class ProfileWriteBackTests(TestCase):
    def test_a_stale_request_user_does_not_undo_a_block(self) -> None:
        stale = make_customer()
        Customer.objects.filter(pk=stale.pk).update(is_active=False, blocked_reason="fraud")
        services.update_profile(customer=stale, name="Sita S.")
        fresh = Customer.objects.get(pk=stale.pk)
        self.assertEqual((fresh.name, fresh.is_active, fresh.blocked_reason), ("Sita S.", False, "fraud"))


# --- 4: deletion re-checks obligations under the customer lock -------------------


class DeletionLockTests(TestCase):
    def test_the_lock_selector_returns_the_row(self) -> None:
        customer = make_customer()
        self.assertEqual(selectors.lock_customer_for_update(customer.pk), customer)

    def test_obligations_are_read_after_the_customer_is_locked(self) -> None:
        customer = make_customer()
        challenge = services.open_challenge(customer=customer, purpose="delete_account")
        code = services.mint_challenge_code(challenge)
        order: list[str] = []
        real_lock = selectors.lock_customer_for_update

        def lock(customer_id):
            order.append("lock")
            return real_lock(customer_id)

        def guard(_customer) -> list[str]:
            order.append("guard")
            return []

        with (
            mock.patch.object(services, "lock_customer_for_update", lock),
            mock.patch.object(services, "_DELETION_GUARDS", [guard]),
        ):
            services.confirm_account_deletion(customer=customer, challenge_id=challenge.pk, code=code)
        self.assertEqual(order, ["lock", "guard"])


# --- 5: sign-in endpoints check Origin and accept JSON only -----------------------


@override_settings(
    AUTH_REFRESH_COOKIE_ENABLED=True,
    AUTH_REFRESH_COOKIE_SECURE=False,
    CORS_ALLOWED_ORIGINS=["https://shop.example.test"],
)
class LoginOriginTests(_Api):
    def setUp(self) -> None:
        self.customer = make_customer()

    def test_login_without_an_allowed_origin_is_refused(self) -> None:
        for origin in ({}, {"HTTP_ORIGIN": "https://evil.example.test"}):
            response = self.client.post(
                reverse("v1:customers:login"),
                {"email": "sita@example.com", "password": STRONG_PW, "device_id": "phone"},
                format="json",
                **origin,
            )
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)
            self.assertEqual(response.data["error"]["code"], ErrorCode.ORIGIN_NOT_ALLOWED)
            self.assertNotIn("microworld_customer_refresh", response.cookies)

    def test_login_verify_without_an_allowed_origin_is_refused(self) -> None:
        response = self.client.post(
            reverse("v1:customers:login-verify"),
            {"challenge_id": "6f1d2c1e-8a33-4c1e-9d1c-3b1a2c3d4e5f", "code": "123456", "device_id": "phone"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.ORIGIN_NOT_ALLOWED)

    def test_an_allowed_origin_signs_in(self) -> None:
        origin = {"HTTP_ORIGIN": "https://shop.example.test"}
        trust = trust_device(self.customer, "phone")
        self.client.cookies["microworld_customer_device"] = trust
        response = self.client.post(
            reverse("v1:customers:login"),
            {"email": "sita@example.com", "password": STRONG_PW, "device_id": "phone"},
            format="json",
            **origin,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn("microworld_customer_refresh", response.cookies)


class LoginJsonOnlyTests(APITestCase):
    def test_a_form_encoded_sign_in_is_refused(self) -> None:
        make_customer()
        for name in ("login", "login-verify"):
            with self.subTest(name):
                response = self.client.post(
                    reverse(f"v1:customers:{name}"),
                    {"email": "sita@example.com", "password": STRONG_PW, "device_id": "web"},
                    format="multipart",
                )
                self.assertEqual(response.status_code, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, response.data)


# --- 6: the admin "blocked" filter leaves deleted accounts out -------------------


class BlockedFilterTests(APITestCase):
    def test_deleted_accounts_are_not_blocked_accounts(self) -> None:
        make_customer()
        blocked = make_customer(email="blocked@example.com")
        deleted = make_customer(email="deleted@example.com")
        Customer.objects.filter(pk=blocked.pk).update(is_active=False, blocked_reason="fraud")
        Customer.objects.filter(pk=deleted.pk).update(is_active=False, deleted_at=timezone.now())
        staff = _staff_client(make_staff_user("adm-filter", AuthorityType.ADMIN))
        rows = staff.get(reverse("v1:customers:admin-list"), {"status": "blocked"}).data["data"]
        self.assertEqual([row["email"] for row in rows], ["blocked@example.com"])


# --- 7: the squatted-account purge asks the registered guards --------------------


class PurgeGuardTests(TestCase):
    def setUp(self) -> None:
        self.squat = make_customer(email="squat@example.com", verified=False)
        Customer.objects.filter(pk=self.squat.pk).update(created_at=timezone.now() - timedelta(days=8))

    def test_an_account_a_guard_names_is_kept(self) -> None:
        with mock.patch.object(services, "_DELETION_GUARDS", [lambda customer: ["MW-2026-000001"]]):
            result = services.purge_expired_security_records()
        self.assertEqual(result["unverified_accounts"], 0)
        self.assertTrue(Customer.objects.filter(pk=self.squat.pk).exists())

    def test_an_account_another_module_protects_is_kept(self) -> None:
        with mock.patch.object(Customer, "delete", side_effect=ProtectedError("orders", set())):
            result = services.purge_expired_security_records()
        self.assertEqual(result["unverified_accounts"], 0)

    def test_an_unguarded_squat_is_still_purged(self) -> None:
        self.assertEqual(services.purge_expired_security_records()["unverified_accounts"], 1)


# --- 8: only a rotated token is reuse; expiry is recorded as expiry --------------


class RefreshClassificationTests(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        _, self.session, _, self.refresh = services.login_customer(
            email="sita@example.com", password=STRONG_PW, device_id="web", trust_secret=trust_device(self.customer)
        )

    def _refresh(self, raw: str):
        return self.client.post(reverse("v1:customers:refresh"), {"refresh": raw}, format="json")

    def test_a_logged_out_token_is_invalid_not_reuse(self) -> None:
        services.logout_customer(session=self.session)
        response = self._refresh(self.refresh)
        self.assertEqual(response.data["error"]["code"], ErrorCode.REFRESH_INVALID)

    def test_an_evicted_token_is_invalid_not_reuse(self) -> None:
        services.revoke_session(self.session, SessionRevocationReason.DEVICE_LIMIT)
        self.assertEqual(self._refresh(self.refresh).data["error"]["code"], ErrorCode.REFRESH_INVALID)

    def test_an_expired_session_is_revoked_as_expired(self) -> None:
        CustomerSession.objects.filter(pk=self.session.pk).update(idle_expires_at=timezone.now() - timedelta(1))
        self.assertEqual(self._refresh(self.refresh).data["error"]["code"], ErrorCode.REFRESH_INVALID)
        self.session.refresh_from_db()
        self.assertEqual(self.session.revoked_reason, SessionRevocationReason.EXPIRED)
        # Presenting it again is still just invalid, not theft.
        self.assertEqual(self._refresh(self.refresh).data["error"]["code"], ErrorCode.REFRESH_INVALID)

    def test_a_rotated_token_is_still_reuse(self) -> None:
        services.refresh_customer_session(raw_refresh=self.refresh)
        self.assertEqual(self._refresh(self.refresh).data["error"]["code"], ErrorCode.REFRESH_REUSED)


# --- 9: a colliding session insert replaces instead of failing -------------------


class SessionInsertCollisionTests(TestCase):
    def test_a_session_committed_meanwhile_on_the_device_is_replaced(self) -> None:
        """Simulates a concurrent sign-in on the same device: the replaced-session
        pass misses the other session, so the insert hits the per-device unique
        constraint. Until 2026-09-27 that ``IntegrityError`` was a 500."""
        customer = make_customer()
        first, _ = services.issue_customer_session(customer=customer, device_id="phone")
        real_revoke = services.revoke_session
        calls: list[int] = []

        def miss_the_first(session: CustomerSession, reason: str) -> None:
            calls.append(1)
            if len(calls) > 1:
                real_revoke(session, reason)

        with mock.patch.object(services, "revoke_session", miss_the_first):
            second, _ = services.issue_customer_session(customer=customer, device_id="phone")
        first.refresh_from_db()
        self.assertFalse(first.is_active)
        self.assertEqual(first.revoked_reason, SessionRevocationReason.REPLACED_SAME_DEVICE)
        self.assertEqual(list(CustomerSession.objects.filter(is_active=True)), [second])


# --- 10: "on the storefront" is inventory's rule everywhere ----------------------


class StorefrontVisibilityTests(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)
        staff = make_staff_user("adm-visible", AuthorityType.ADMIN)
        taxonomy = make_taxonomy()
        self.product, _ = make_product(taxonomy, staff)
        # Published, but its brand was withdrawn: the storefront no longer shows it.
        Brand.objects.filter(pk=taxonomy["brand"].pk).update(is_active=False)

    def test_wishlist(self) -> None:
        response = self.client_c.post(reverse("v1:customers:wishlist"), {"product": str(self.product.pk)})
        self.assertEqual(response.data["error"]["code"], ErrorCode.WISHLIST_PRODUCT_UNAVAILABLE)

    def test_review(self) -> None:
        response = self.client_c.post(
            reverse("v1:customers:my-reviews"), {"product": str(self.product.pk), "rating": 5, "body": "Hi"}
        )
        self.assertEqual(response.data["error"]["code"], ErrorCode.REVIEW_PRODUCT_UNAVAILABLE)
        self.assertFalse(Review.objects.exists())

    def test_activity(self) -> None:
        response = self.client_c.post(
            reverse("v1:customers:activity-track"), {"event_type": "product_viewed", "product": str(self.product.pk)}
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


# --- 11: old sessions are purged --------------------------------------------------


class SessionPurgeTests(TestCase):
    def test_sessions_long_past_their_expiry_are_deleted(self) -> None:
        customer = make_customer()
        old, _ = services.issue_customer_session(customer=customer, device_id="old")
        recent, _ = services.issue_customer_session(customer=customer, device_id="recent")
        CustomerSession.objects.filter(pk=old.pk).update(expires_at=timezone.now() - timedelta(days=91))
        CustomerSession.objects.filter(pk=recent.pk).update(expires_at=timezone.now() - timedelta(days=89))
        result = services.purge_expired_security_records()
        self.assertEqual(result["sessions"], 1)
        self.assertEqual(list(CustomerSession.objects.all()), [recent])

    def test_the_command_reports_the_session_count(self) -> None:
        out = StringIO()
        call_command("purge_expired_tokens", stdout=out)
        self.assertIn("sessions=0", out.getvalue())


# --- 9b: address limit and default flags under the customer lock -----------------


class AddressLockTests(TestCase):
    def test_address_writes_take_the_customer_lock(self) -> None:
        customer = make_customer()
        locked: list[object] = []
        real_lock = selectors.lock_customer_for_update

        def lock(customer_id):
            locked.append(customer_id)
            return real_lock(customer_id)

        with mock.patch.object(services, "lock_customer_for_update", lock):
            address = services.create_address(
                customer=customer, label="H", recipient_name="S", phone="1", street="s", city="c", district="d"
            )
            services.update_address(customer=customer, address=address, is_default_billing=True)
        self.assertEqual(locked, [customer.pk, customer.pk])
        self.assertEqual(Address.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)
