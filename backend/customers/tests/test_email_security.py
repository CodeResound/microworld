"""Customer email security: verification, login codes, trusted devices, reset,
email change, "this wasn't me", account deletion and housekeeping.

ROADMAP.md §17, Phase 3. Mail is queued in the notifications outbox and sent by
its worker (``run_email_worker --once``); every link and code is created there.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from io import StringIO
from unittest import mock

from authenticate.constants import AuthorityType
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from inventory.constants import ProductStatus
from inventory.models import Product
from inventory.tests.factories import make_product, make_taxonomy, token_for
from inventory.tests.factories import make_user as make_staff_user
from notifications.models import OutboundEmail, RecoveryRequest
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from customers import services
from customers.constants import CODE_MAX_ATTEMPTS, CODE_TTL, MAX_RESENDS_PER_CHALLENGE, ActivityEventType, ErrorCode
from customers.models import (
    ActivityEvent,
    Address,
    Customer,
    CustomerSession,
    CustomerToken,
    EmailChallenge,
    StockAlert,
    TrustedDevice,
    WishlistItem,
)
from customers.tests.factories import STRONG_PW, customer_client, make_customer, trust_device

NEW_PW = "An0ther-Strong-Phrase-29"
TOKEN_RE = re.compile(r"#token=([A-Za-z0-9_\-]+)")
CODE_RE = re.compile(r"^(\d{6})$", re.MULTILINE)


def run_worker() -> None:
    call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())


def token_from(message: mail.EmailMessage) -> str:
    match = TOKEN_RE.search(message.body)
    assert match, message.body
    return match.group(1)


def code_from(message: mail.EmailMessage) -> str:
    match = CODE_RE.search(message.body)
    assert match, message.body
    return match.group(1)


def mail_to(address: str) -> list[mail.EmailMessage]:
    return [m for m in mail.outbox if m.to == [address]]


class _Api(APITestCase):
    def login(self, email: str = "sita@example.com", password: str = STRONG_PW, device: str = "phone", **extra):
        return self.client.post(
            reverse("v1:customers:login"),
            {"email": email, "password": password, "device_id": device, **extra},
            format="json",
        )

    def verify(self, challenge_id: str, code: str, device: str = "phone", **extra):
        return self.client.post(
            reverse("v1:customers:login-verify"),
            {"challenge_id": challenge_id, "code": code, "device_id": device, **extra},
            format="json",
        )

    def challenge_and_code(self, **login_extra) -> tuple[str, str]:
        response = self.login(**login_extra)
        self.assertEqual(response.data["error"]["code"], ErrorCode.OTP_REQUIRED, response.data)
        run_worker()
        return response.data["error"]["details"]["challenge_id"], code_from(mail.outbox[-1])


class RegistrationMailTests(_Api):
    def test_new_address_gets_a_verification_link_existing_one_gets_a_notice(self) -> None:
        make_customer(email="taken@example.com")
        for email in ("fresh@example.com", "taken@example.com"):
            self.client.post(
                reverse("v1:customers:register"), {"email": email, "password": STRONG_PW, "name": "X"}, format="json"
            )
        run_worker()
        self.assertIn("/verify-email#token=", mail_to("fresh@example.com")[0].body)
        exists = mail_to("taken@example.com")[0]
        self.assertEqual(exists.subject, "You already have a Microworld account")
        self.assertIsNone(TOKEN_RE.search(exists.body))
        token = token_from(mail_to("fresh@example.com")[0])
        response = self.client.post(reverse("v1:customers:verify-email"), {"token": token}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(Customer.objects.get(email="fresh@example.com").is_email_verified)

    def test_weak_password_is_refused_before_anything_else(self) -> None:
        response = self.client.post(
            reverse("v1:customers:register"), {"email": "w@example.com", "password": "short", "name": "W"}
        )
        self.assertEqual(response.data["error"]["code"], ErrorCode.PASSWORD_WEAK)
        self.assertEqual(OutboundEmail.objects.count(), 0)


class LoginCodeTests(_Api):
    def setUp(self) -> None:
        self.customer = make_customer(verified=False)

    def test_code_requirement_carries_a_z_timestamp(self) -> None:
        details = self.login().data["error"]["details"]
        self.assertTrue(details["expires_at"].endswith("Z"), details)

    def test_new_device_needs_a_code_then_can_be_trusted(self) -> None:
        Customer.objects.filter(pk=self.customer.pk).update(failed_login_count=3)
        challenge, code = self.challenge_and_code()
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.failed_login_count, 3)  # not reset by the password alone
        self.assertIsNone(self.customer.last_login_at)
        response = self.verify(challenge, code, trust_device=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn("access", response.data["data"])
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_email_verified)  # the code proved the inbox
        self.assertEqual(self.customer.failed_login_count, 0)
        trusted = self.login(trust_token=response.data["data"]["trust_token"])
        self.assertEqual(trusted.status_code, status.HTTP_200_OK, trusted.data)

    def test_the_device_id_alone_is_not_trust(self) -> None:
        trust_device(self.customer, "phone")
        self.assertEqual(self.login(trust_token="guessed").data["error"]["code"], ErrorCode.OTP_REQUIRED)
        self.assertEqual(self.login().data["error"]["code"], ErrorCode.OTP_REQUIRED)

    def test_always_ask_overrides_a_trusted_device(self) -> None:
        secret = trust_device(self.customer, "phone")
        Customer.objects.filter(pk=self.customer.pk).update(always_require_otp=True)
        self.assertEqual(self.login(trust_token=secret).data["error"]["code"], ErrorCode.OTP_REQUIRED)

    def test_a_code_works_only_on_the_device_that_asked(self) -> None:
        challenge, code = self.challenge_and_code()
        other = self.verify(challenge, code, device="laptop")
        self.assertEqual(other.data["error"]["code"], ErrorCode.CHALLENGE_INVALID)
        self.assertEqual(self.verify(challenge, code).status_code, status.HTTP_200_OK)
        self.assertEqual(self.verify(challenge, code).data["error"]["code"], ErrorCode.CHALLENGE_INVALID)

    def test_five_wrong_tries_kill_a_code(self) -> None:
        challenge, code = self.challenge_and_code()
        for _ in range(CODE_MAX_ATTEMPTS):
            self.assertEqual(self.verify(challenge, "000000").data["error"]["code"], ErrorCode.OTP_INVALID)
        self.assertEqual(self.verify(challenge, code).data["error"]["code"], ErrorCode.CHALLENGE_INVALID)

    def test_ten_wrong_codes_across_challenges_lock_the_account(self) -> None:
        for _ in range(2):
            challenge, _code = self.challenge_and_code()
            for _ in range(CODE_MAX_ATTEMPTS):
                self.verify(challenge, "000000")
        locked = self.login()
        self.assertEqual(locked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(locked.data["error"]["code"], ErrorCode.ACCOUNT_LOCKED)

    def test_new_codes_are_capped_per_hour(self) -> None:
        for _ in range(5):
            self.login()
        capped = self.login()
        self.assertEqual(capped.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(capped.data["error"]["code"], ErrorCode.OTP_RATE_LIMITED)

    def test_blocked_account_is_refused_before_any_code(self) -> None:
        Customer.objects.filter(pk=self.customer.pk).update(is_active=False)
        self.assertEqual(self.login().data["error"]["code"], ErrorCode.ACCOUNT_BLOCKED)
        self.assertFalse(EmailChallenge.objects.exists())

    def test_resend_replaces_the_code_and_keeps_the_count(self) -> None:
        challenge, first = self.challenge_and_code()
        self.verify(challenge, "000000")
        response = self.client.post(
            reverse("v1:customers:login-resend"), {"challenge_id": challenge, "device_id": "phone"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        run_worker()
        second = code_from(mail.outbox[-1])
        self.assertEqual(EmailChallenge.objects.get(pk=challenge).attempts, 1)
        if second != first:
            self.assertEqual(self.verify(challenge, first).data["error"]["code"], ErrorCode.OTP_INVALID)
        self.assertEqual(self.verify(challenge, second).status_code, status.HTTP_200_OK)

    def test_expired_code(self) -> None:
        challenge, code = self.challenge_and_code()
        EmailChallenge.objects.filter(pk=challenge).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.verify(challenge, code).data["error"]["code"], ErrorCode.CHALLENGE_INVALID)

    def test_no_table_or_log_holds_a_usable_code(self) -> None:
        with self.assertLogs(level=logging.DEBUG) as captured:
            logging.getLogger("probe").debug("start")
            challenge, code = self.challenge_and_code()
        row = EmailChallenge.objects.get(pk=challenge)
        self.assertNotIn(code, row.code_hmac)
        self.assertEqual(len(row.code_hmac), 64)
        outbox_row = OutboundEmail.objects.get(purpose="customer.code")
        self.assertEqual((outbox_row.body_text, outbox_row.body_html), ("", ""))
        self.assertFalse(any(code in line for line in captured.output))


@override_settings(
    AUTH_REFRESH_COOKIE_ENABLED=True,
    AUTH_REFRESH_COOKIE_SECURE=False,
    CORS_ALLOWED_ORIGINS=["https://shop.example.test"],
)
class CookieTransportTests(_Api):
    def setUp(self) -> None:
        self.customer = make_customer()
        # Every cookie-carrying endpoint checks Origin, login included (2026-09-27).
        self.client.defaults["HTTP_ORIGIN"] = "https://shop.example.test"

    def test_tokens_travel_in_cookies_and_refresh_checks_origin(self) -> None:
        challenge, code = self.challenge_and_code()
        response = self.verify(challenge, code, trust_device=True)
        self.assertNotIn("refresh", response.data["data"])
        self.assertNotIn("trust_token", response.data["data"])
        refresh_cookie = response.cookies["microworld_customer_refresh"]
        self.assertTrue(refresh_cookie["httponly"])
        self.assertEqual(refresh_cookie["path"], "/api/v1/customers/")
        self.assertIn("microworld_customer_device", response.cookies)
        refused = self.client.post(reverse("v1:customers:refresh"), HTTP_ORIGIN="")
        self.assertEqual(refused.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(refused.data["error"]["code"], ErrorCode.ORIGIN_NOT_ALLOWED)
        rotated = self.client.post(reverse("v1:customers:refresh"), HTTP_ORIGIN="https://shop.example.test")
        self.assertEqual(rotated.status_code, status.HTTP_200_OK, rotated.data)
        self.assertNotEqual(rotated.cookies["microworld_customer_refresh"].value, refresh_cookie.value)
        # The device cookie now lets this browser skip the code.
        self.assertEqual(self.login().status_code, status.HTTP_200_OK)


class PasswordResetTests(_Api):
    url = reverse("v1:customers:password-reset")

    def setUp(self) -> None:
        self.customer = make_customer()

    def _link(self, email: str = "sita@example.com") -> str:
        self.client.post(self.url, {"email": email}, format="json")
        run_worker()
        return token_from(mail_to(email)[-1])

    def _confirm(self, token: str, password: str = NEW_PW):
        return self.client.post(
            reverse("v1:customers:password-reset-confirm"), {"token": token, "new_password": password}, format="json"
        )

    def test_same_answer_for_every_address_and_mail_only_to_accounts(self) -> None:
        answers = {
            str(self.client.post(self.url, {"email": e}, format="json").data)
            for e in ("sita@example.com", "nobody@example.com")
        }
        self.assertEqual(len(answers), 1)
        self.assertEqual(RecoveryRequest.objects.count(), 2)
        run_worker()
        self.assertEqual([m.to for m in mail.outbox], [["sita@example.com"]])

    def test_reset_signs_out_everywhere_and_forgets_devices(self) -> None:
        trust_device(self.customer)
        services.issue_customer_session(customer=self.customer, device_id="old")
        Customer.objects.filter(pk=self.customer.pk).update(lockout_until=timezone.now() + timedelta(minutes=5))
        response = self._confirm(self._link())
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.customer.refresh_from_db()
        self.assertIsNone(self.customer.lockout_until)
        self.assertFalse(CustomerSession.objects.filter(customer=self.customer, is_active=True).exists())
        self.assertFalse(TrustedDevice.objects.filter(customer=self.customer).exists())
        run_worker()
        self.assertEqual(mail.outbox[-1].subject, "Your password was changed")

    def test_link_rules(self) -> None:
        token = self._link()
        self.assertEqual(self._confirm(token, "short").data["error"]["code"], ErrorCode.PASSWORD_WEAK)
        self.assertEqual(self._confirm(token).status_code, status.HTTP_200_OK)
        self.assertEqual(self._confirm(token).data["error"]["code"], ErrorCode.TOKEN_INVALID)
        stale = self._link()
        self.customer.refresh_from_db()
        services.change_password(customer=self.customer, current_password=NEW_PW, new_password=STRONG_PW)
        self.assertEqual(self._confirm(stale).data["error"]["code"], ErrorCode.TOKEN_INVALID)

    def test_a_reset_that_proves_the_address_clears_a_squatters_leftovers(self) -> None:
        squat = make_customer(email="victim@example.com", verified=False, newsletter_opt_in=True)
        services.create_address(
            customer=squat, label="X", recipient_name="X", phone="1", street="s", city="c", district="d"
        )
        self._confirm(self._link("victim@example.com"))
        squat.refresh_from_db()
        self.assertTrue(squat.is_email_verified)
        self.assertFalse(squat.newsletter_opt_in)
        self.assertFalse(Address.objects.filter(customer=squat).exists())

    def test_old_access_token_and_refresh_die(self) -> None:
        session, refresh = services.issue_customer_session(customer=self.customer, device_id="phone")
        access = services.build_customer_access_token(self.customer, session)
        self._confirm(self._link())
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        me = client.get(reverse("v1:customers:me"))
        self.assertEqual(me.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn(me.data["error"]["details"]["reason"], {"session_revoked", "session_stale"})
        self.assertEqual(
            self.client.post(reverse("v1:customers:refresh"), {"refresh": refresh}).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class SessionAgeTests(TestCase):
    def test_a_rotated_session_from_before_a_password_change_is_refused(self) -> None:
        customer = make_customer()
        _session, refresh = services.issue_customer_session(customer=customer, device_id="phone")
        _c, rotated, _a, second = services.refresh_customer_session(raw_refresh=refresh)
        Customer.objects.filter(pk=customer.pk).update(password_changed_at=timezone.now())
        from customers.exceptions import AuthError

        with self.assertRaises(AuthError):
            services.refresh_customer_session(raw_refresh=second)
        self.assertIsNotNone(rotated.auth_time)


class EmailChangeTests(_Api):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)

    def _change(self, new: str, password: str = STRONG_PW):
        return self.client_c.post(
            reverse("v1:customers:email-change"), {"new_email": new, "current_password": password}, format="json"
        )

    def test_change_needs_the_password_and_waits_for_verification(self) -> None:
        self.assertEqual(self._change("new@example.com", "wrong").data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)
        response = self._change("New@Example.com")
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(response.data["data"]["pending_email"], "new@example.com")
        self.assertEqual(response.data["data"]["email"], "sita@example.com")
        run_worker()
        self.assertIn("/revert-email#token=", mail_to("sita@example.com")[0].body)
        token = token_from(mail_to("new@example.com")[0])
        self.client.post(reverse("v1:customers:verify-email"), {"token": token}, format="json")
        self.customer.refresh_from_db()
        self.assertEqual((self.customer.email, self.customer.pending_email), ("new@example.com", ""))

    def test_a_taken_address_gets_a_notice_not_a_link(self) -> None:
        make_customer(email="other@example.com")
        response = self._change("other@example.com")
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)  # does not reveal it
        run_worker()
        notice = mail_to("other@example.com")[0]
        self.assertIsNone(TOKEN_RE.search(notice.body))

    def test_sending_the_current_address_cancels_a_pending_change(self) -> None:
        self._change("new@example.com")
        self.assertEqual(self._change("sita@example.com").data["data"]["pending_email"], "")

    def test_this_wasnt_me_restores_the_address_and_locks_everyone_out(self) -> None:
        trust_device(self.customer)
        self._change("attacker@example.com")
        run_worker()
        revert = token_from(mail_to("sita@example.com")[0])
        self.client.post(
            reverse("v1:customers:verify-email"), {"token": token_from(mail_to("attacker@example.com")[0])}
        )
        response = self.client.post(reverse("v1:customers:email-revert"), {"token": revert}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.email, "sita@example.com")
        self.assertFalse(
            self.customer.has_usable_password() if hasattr(self.customer, "has_usable_password") else False
        )
        self.assertEqual(self.login().data["error"]["code"], ErrorCode.CREDENTIALS_INVALID)
        self.assertFalse(CustomerSession.objects.filter(customer=self.customer, is_active=True).exists())
        self.assertFalse(TrustedDevice.objects.filter(customer=self.customer).exists())
        # The owner recovers with a reset at the restored address.
        self.client.post(reverse("v1:customers:password-reset"), {"email": "sita@example.com"}, format="json")
        run_worker()
        reset = self.client.post(
            reverse("v1:customers:password-reset-confirm"),
            {"token": token_from(mail_to("sita@example.com")[-1]), "new_password": NEW_PW},
            format="json",
        )
        self.assertEqual(reset.status_code, status.HTTP_200_OK)


class SettingAndDeviceTests(_Api):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)

    def test_always_ask_needs_a_code(self) -> None:
        start = self.client_c.post(reverse("v1:customers:otp-setting"), {"enabled": True}, format="json")
        self.assertEqual(start.status_code, status.HTTP_202_ACCEPTED)
        run_worker()
        confirm = self.client_c.post(
            reverse("v1:customers:otp-setting-confirm"),
            {"challenge_id": start.data["data"]["challenge_id"], "code": code_from(mail.outbox[-1])},
            format="json",
        )
        self.assertTrue(confirm.data["data"]["always_require_otp"])
        unchanged = self.client_c.post(reverse("v1:customers:otp-setting"), {"enabled": True}, format="json")
        self.assertEqual(unchanged.status_code, status.HTTP_200_OK)

    def test_list_and_forget_devices_ownership_scoped(self) -> None:
        trust_device(self.customer, "phone")
        other = make_customer(email="ram@example.com")
        trust_device(other, "theirs")
        listed = self.client_c.get(reverse("v1:customers:device-list")).data["data"]
        self.assertEqual([d["device_id"] for d in listed], ["phone"])
        foreign = TrustedDevice.objects.get(customer=other)
        self.assertEqual(
            self.client_c.delete(reverse("v1:customers:device-detail", args=[foreign.pk])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        mine = self.client_c.delete(reverse("v1:customers:device-detail", args=[listed[0]["id"]]))
        self.assertEqual(mine.status_code, status.HTTP_200_OK)
        self.assertFalse(TrustedDevice.objects.filter(customer=self.customer).exists())


class DeletionTests(_Api):
    def setUp(self) -> None:
        self.customer = make_customer(phone="9800000000", newsletter_opt_in=True)
        self.client_c = customer_client(self.customer)
        self.staff = make_staff_user("adm-del", AuthorityType.ADMIN)
        self.product, self.variant = make_product(make_taxonomy(), self.staff)

    def _start(self, password: str = STRONG_PW):
        return self.client_c.post(reverse("v1:customers:delete-account"), {"password": password}, format="json")

    def test_refused_while_an_order_is_open(self) -> None:
        with mock.patch.object(services, "_DELETION_GUARDS", [lambda customer: ["MW-2026-000001"]]):
            response = self._start()
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["details"], {"order_numbers": ["MW-2026-000001"]})

    def test_deletion_anonymizes_and_keeps_reviews(self) -> None:
        services.create_address(
            customer=self.customer, label="H", recipient_name="S", phone="1", street="s", city="c", district="d"
        )
        services.add_to_wishlist(customer=self.customer, product=self.product)
        StockAlert.objects.create(customer=self.customer, variant=self.variant)
        review = services.submit_review(customer=self.customer, product=self.product, rating=5, body="Great")
        self.assertEqual(self._start("wrong").data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)
        start = self._start()
        self.assertEqual(start.status_code, status.HTTP_202_ACCEPTED)
        run_worker()
        done = self.client_c.post(
            reverse("v1:customers:delete-account-confirm"),
            {"challenge_id": start.data["data"]["challenge_id"], "code": code_from(mail.outbox[-1])},
            format="json",
        )
        self.assertEqual(done.status_code, status.HTTP_200_OK, done.data)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.email.startswith("deleted-") and self.customer.email.endswith("@invalid"))
        self.assertEqual((self.customer.name, self.customer.phone), ("Former customer", ""))
        self.assertFalse(self.customer.newsletter_opt_in or self.customer.is_active)
        self.assertIsNotNone(self.customer.deleted_at)
        for model in (Address, WishlistItem, ActivityEvent, TrustedDevice, CustomerToken, StockAlert):
            self.assertFalse(model.objects.filter(customer=self.customer).exists(), model.__name__)
        self.assertFalse(CustomerSession.objects.filter(customer=self.customer, is_active=True).exists())
        review.refresh_from_db()
        self.assertEqual(review.customer.name, "Former customer")
        self.assertEqual(self.login().data["error"]["code"], ErrorCode.CREDENTIALS_INVALID)
        staff = APIClient()
        staff.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")
        restore = staff.post(reverse("v1:customers:admin-restore", args=[self.customer.pk]))
        self.assertEqual(restore.data["error"]["code"], ErrorCode.CUSTOMER_DELETED)


class GapFixTests(_Api):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)
        self.staff = make_staff_user("adm-gap", AuthorityType.ADMIN)
        self.product, _variant = make_product(make_taxonomy(), self.staff)

    def test_recently_viewed_and_public_reviews_hide_unpublished_products(self) -> None:
        services.log_activity(
            customer=self.customer, event_type=ActivityEventType.PRODUCT_VIEWED, product=self.product
        )
        review = services.submit_review(customer=self.customer, product=self.product, rating=4, body="Good")
        services.moderate_review(actor=self.staff, review=review, approve=True)
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.ARCHIVED)
        self.assertEqual(self.client_c.get(reverse("v1:customers:recently-viewed")).data["data"], [])
        public = self.client.get(reverse("v1:customers:public-reviews"), {"product": str(self.product.pk)})
        self.assertEqual(public.data["meta"]["count"], 0)
        self.assertEqual(public.data["meta"]["rating"]["count"], 0)

    def test_staff_can_read_a_customers_wishlist(self) -> None:
        services.add_to_wishlist(customer=self.customer, product=self.product)
        staff = APIClient()
        staff.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")
        url = reverse("v1:customers:admin-wishlist", args=[self.customer.pk])
        self.assertEqual(len(staff.get(url).data["data"]), 1)
        self.assertEqual(self.client_c.get(url).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_consent_changes_record_where_and_what_wording(self) -> None:
        self.client_c.patch(reverse("v1:customers:me"), {"marketing_opt_in": True}, format="json")
        event = ActivityEvent.objects.filter(
            customer=self.customer, event_type=ActivityEventType.CONSENT_CHANGED
        ).first()
        self.assertEqual(event.metadata["wording_version"], "2026-09-26")
        self.assertIn("ip_address", event.metadata)

    def test_an_expired_or_garbage_token_is_the_one_reason_to_refresh(self) -> None:
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-jwt")
        response = client.get(reverse("v1:customers:me"))
        self.assertEqual(response.data["error"]["details"], {"reason": "token_not_valid"})
        self.assertIsInstance(response.data["error"]["message"], str)
        self.assertNotIn("{", response.data["error"]["message"])  # the sentence, not a dict

    def test_401_names_the_reason(self) -> None:
        Customer.objects.filter(pk=self.customer.pk).update(is_active=False)
        response = self.client_c.get(reverse("v1:customers:me"))
        self.assertEqual(response.data["error"]["details"], {"reason": "account_blocked"})


class PurgeTests(TestCase):
    def test_purges_only_squatted_accounts_and_dead_records(self) -> None:
        old = timezone.now() - timedelta(days=8)
        squat = make_customer(email="squat@example.com", verified=False)
        verified = make_customer(email="real@example.com")
        signed_in = make_customer(email="used@example.com", verified=False)
        make_customer(email="young@example.com", verified=False)
        Customer.objects.filter(pk__in=[squat.pk, verified.pk, signed_in.pk]).update(created_at=old)
        Customer.objects.filter(pk=signed_in.pk).update(last_login_at=old)
        EmailChallenge.objects.create(customer=verified, purpose="login", expires_at=old)
        call_command("purge_expired_tokens", stdout=StringIO())
        remaining = set(Customer.objects.values_list("email", flat=True))
        self.assertEqual(remaining, {"real@example.com", "used@example.com", "young@example.com"})
        self.assertFalse(EmailChallenge.objects.exists())
        self.assertLess(CODE_TTL, timedelta(days=1))


class ResendCapTests(_Api):
    """Regression (2026-09-27 audit): ``login/resend/`` had no cap of its own.

    It skipped the hourly code budget that new challenges respect, so one live
    challenge could mail the account's inbox 20 times a minute (the per-IP
    ``customer_code`` throttle was the only limit) — a mail flood against
    anyone who registered with the victim's address. A code may now be resent
    three times, and every resend spends the same 5-an-hour budget.
    """

    def setUp(self) -> None:
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)
        self.customer = make_customer()

    def _challenge(self) -> str:
        response = self.login()
        self.assertEqual(response.data["error"]["code"], ErrorCode.OTP_REQUIRED, response.data)
        return response.data["error"]["details"]["challenge_id"]

    def resend(self, challenge_id: str, device: str = "phone"):
        return self.client.post(
            reverse("v1:customers:login-resend"), {"challenge_id": challenge_id, "device_id": device}, format="json"
        )

    def test_one_code_is_resent_at_most_three_times(self) -> None:
        challenge = self._challenge()
        for _ in range(MAX_RESENDS_PER_CHALLENGE):
            self.assertEqual(self.resend(challenge).status_code, status.HTTP_202_ACCEPTED)
        capped = self.resend(challenge)
        self.assertEqual(capped.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(capped.data["error"]["code"], ErrorCode.OTP_RATE_LIMITED)
        self.assertEqual(OutboundEmail.objects.count(), 1 + MAX_RESENDS_PER_CHALLENGE)

    def test_resends_spend_the_hourly_code_budget(self) -> None:
        first = self._challenge()
        for _ in range(MAX_RESENDS_PER_CHALLENGE):
            self.resend(first)
        self._challenge()  # the fifth code this hour
        capped = self.login()
        self.assertEqual(capped.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(capped.data["error"]["code"], ErrorCode.OTP_RATE_LIMITED)

    def test_a_resend_is_refused_once_the_hourly_budget_is_spent(self) -> None:
        challenges = [self._challenge() for _ in range(5)]
        queued = OutboundEmail.objects.count()
        refused = self.resend(challenges[-1])
        self.assertEqual(refused.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(refused.data["error"]["code"], ErrorCode.OTP_RATE_LIMITED)
        self.assertEqual(OutboundEmail.objects.count(), queued)

    def test_a_dead_challenge_still_answers_challenge_invalid(self) -> None:
        challenge = self._challenge()
        self.assertEqual(self.resend(challenge, device="other").data["error"]["code"], ErrorCode.CHALLENGE_INVALID)


class PasswordRecheckThrottleTests(_Api):
    """Regression (2026-09-27 audit): the endpoints that re-check the password
    after login (password change, email change, account deletion) had only the
    project's default user rate, so a stolen access token was an unlimited
    password-guessing oracle. They now share a per-customer budget; email
    change, which mails two addresses, also has its own tighter one. The rates
    are off in testing settings, so each test turns them on.
    """

    def setUp(self) -> None:
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)

    def _rates(self, **rates: str) -> None:
        from rest_framework.throttling import SimpleRateThrottle

        patcher = mock.patch.object(
            SimpleRateThrottle, "THROTTLE_RATES", {**SimpleRateThrottle.THROTTLE_RATES, **rates}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _password(self, client: APIClient, password: str = "wrong"):
        return client.post(
            reverse("v1:customers:password-change"),
            {"current_password": password, "new_password": NEW_PW},
            format="json",
        )

    def _email(self, client: APIClient, password: str = "wrong", new: str = "new@example.com"):
        return client.post(
            reverse("v1:customers:email-change"), {"new_email": new, "current_password": password}, format="json"
        )

    def _delete(self, client: APIClient, password: str = "wrong"):
        return client.post(reverse("v1:customers:delete-account"), {"password": password}, format="json")

    def _assert_throttled(self, response) -> None:
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS, response.data)
        self.assertEqual(response.data["error"]["code"], "RATE_LIMIT_EXCEEDED")
        self.assertIn("Retry-After", response.headers)

    def test_the_password_rechecks_share_one_budget_per_customer(self) -> None:
        self._rates(customer_password_check="3/hour")
        for call in (self._password, self._email, self._delete):
            self.assertEqual(call(self.client_c).data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)
        for call in (self._password, self._email, self._delete):
            self._assert_throttled(call(self.client_c))
        # Counted per customer, not per IP: another shopper is unaffected.
        other = customer_client(make_customer(email="other@example.com"))
        self.assertEqual(self._password(other).data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)

    def test_email_change_has_its_own_budget(self) -> None:
        self._rates(customer_email_change="2/hour")
        for new in ("a@example.com", "b@example.com"):
            self.assertEqual(self._email(self.client_c, STRONG_PW, new).status_code, status.HTTP_202_ACCEPTED)
        self._assert_throttled(self._email(self.client_c, STRONG_PW, "c@example.com"))
        self.assertEqual(self._password(self.client_c).data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)
