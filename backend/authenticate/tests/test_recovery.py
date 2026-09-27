"""Email recovery, verified staff email, backup codes and the second-factor limit.

ROADMAP.md §17, Phase 2. Mail is queued in the notifications outbox and sent by
its worker (``run_email_worker --once``), which is where every link is minted.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from io import StringIO

from axes.models import AccessAttempt
from core.security import hash_opaque_token
from django.core import mail
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django_otp import devices_for_user
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from notifications.models import OutboundEmail, RecoveryRequest
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from authenticate import services
from authenticate.constants import AuthEventType, AuthorityType, ErrorCode, TokenPurpose
from authenticate.models import AuthEvent, AuthSession, MfaBackupCode, User, UserSecurityState, UserToken

STRONG_PW = "Str0ng-Passphrase-17"
NEW_PW = "An0ther-Strong-Phrase-29"
TOKEN_RE = re.compile(r"#token=([A-Za-z0-9_\-]+)")


def make_user(username: str = "clerk", *, authority: str = AuthorityType.ADMIN, email: str = "") -> User:
    return services.create_account(
        username=username,
        password=STRONG_PW,
        authority_type=authority,
        provisioned_via="admin_created",
        must_change_password=False,
        display_name="Clerk",
        email=email,
    )


def verify_email(user: User) -> None:
    user.email_verified_at = timezone.now()
    user.save(update_fields=["email_verified_at"])


def add_totp(user: User) -> TOTPDevice:
    return TOTPDevice.objects.create(user=user, name="default", confirmed=True)


def code_for(device: TOTPDevice) -> str:
    # django-otp refuses a code it has already accepted; forget the last one.
    TOTPDevice.objects.filter(pk=device.pk).update(last_t=-1, throttling_failure_count=0)
    device.refresh_from_db()
    value = totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits, drift=device.drift)
    return f"{value:0{device.digits}d}"


def run_worker() -> None:
    call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())


def token_from(message: mail.EmailMessage) -> str:
    match = TOKEN_RE.search(message.body)
    assert match, message.body
    return match.group(1)


def eligible_user(username: str = "clerk", email: str = "clerk@example.com") -> tuple[User, TOTPDevice]:
    user = make_user(username, email=email)
    verify_email(user)
    return user, add_totp(user)


class ResetRequestTests(APITestCase):
    url = reverse("v1:auth:password-reset")

    def test_every_identifier_gets_the_same_answer(self) -> None:
        eligible_user()
        make_user("nomail")
        bodies = []
        for identifier in ("clerk", "CLERK@example.com", "nomail", "nobody", "nobody@example.com"):
            response = self.client.post(self.url, {"identifier": identifier}, format="json")
            self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
            bodies.append(response.data)
        self.assertEqual(len({str(body) for body in bodies}), 1)
        self.assertEqual(RecoveryRequest.objects.count(), 5)
        self.assertEqual(OutboundEmail.objects.count(), 0)  # nothing decided in the request

    def test_the_audit_keeps_only_a_keyed_hash(self) -> None:
        self.client.post(self.url, {"identifier": "Hunter2-typed-by-mistake"}, format="json")
        event = AuthEvent.objects.get(event_type=AuthEventType.PASSWORD_RESET_REQUESTED)
        self.assertNotIn("hunter2", str(event.metadata).lower())
        self.assertEqual(len(event.metadata["identifier_hmac"]), 64)

    def test_only_an_eligible_account_is_mailed(self) -> None:
        eligible_user()
        unverified = make_user("unverified", email="u@example.com")
        add_totp(unverified)
        no_mfa = make_user("nomfa", email="n@example.com")
        verify_email(no_mfa)
        blocked, _ = eligible_user("blocked", "b@example.com")
        User.objects.filter(pk=blocked.pk).update(is_active=False)
        for identifier in ("clerk", "unverified", "nomfa", "blocked", "ghost"):
            self.client.post(self.url, {"identifier": identifier}, format="json")
        run_worker()
        self.assertEqual([m.to for m in mail.outbox], [["clerk@example.com"]])
        self.assertEqual(RecoveryRequest.objects.filter(identifier="").count(), 5)  # forgotten once resolved

    @override_settings(ALLOWED_HOSTS=["*"])
    def test_links_come_from_settings_not_the_request_host(self) -> None:
        eligible_user()
        self.client.post(self.url, {"identifier": "clerk"}, format="json", HTTP_HOST="evil.example.com")
        run_worker()
        self.assertIn("https://admin.example.test/reset-password#token=", mail.outbox[0].body)
        self.assertNotIn("evil", mail.outbox[0].body)

    def test_no_table_holds_a_usable_token(self) -> None:
        eligible_user()
        self.client.post(self.url, {"identifier": "clerk"}, format="json")
        run_worker()
        raw = token_from(mail.outbox[0])
        row = OutboundEmail.objects.get()
        self.assertEqual((row.subject, row.body_text, row.body_html), ("", "", ""))
        self.assertNotIn(raw, str(row.context))
        token = UserToken.objects.get()
        self.assertNotEqual(token.token_hash, raw)
        self.assertEqual(token.token_hash, hash_opaque_token(raw))

    def test_no_token_reaches_the_logs(self) -> None:
        eligible_user()
        with self.assertLogs(level=logging.DEBUG) as captured:
            logging.getLogger("probe").debug("start")
            self.client.post(self.url, {"identifier": "clerk"}, format="json")
            run_worker()
            raw = token_from(mail.outbox[0])
            self.client.post(
                reverse("v1:auth:password-reset-confirm"), {"token": raw, "new_password": NEW_PW}, format="json"
            )
        self.assertFalse(any(raw in line for line in captured.output))


class ResetConfirmTests(APITestCase):
    url = reverse("v1:auth:password-reset-confirm")

    def setUp(self) -> None:
        self.user, self.device = eligible_user()

    def _link(self) -> str:
        self.client.post(reverse("v1:auth:password-reset"), {"identifier": "clerk"}, format="json")
        run_worker()
        return token_from(mail.outbox[-1])

    def _confirm(self, token: str, password: str = NEW_PW):
        return self.client.post(self.url, {"token": token, "new_password": password}, format="json")

    def test_resets_revokes_sessions_and_still_needs_the_second_factor(self) -> None:
        services.issue_session(user=self.user, device_id="laptop")
        AccessAttempt.objects.create(username="clerk", ip_address="10.0.0.9", failures_since_start=3)
        response = self._confirm(self._link())
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PW))
        self.assertFalse(AuthSession.objects.filter(user=self.user, is_active=True).exists())
        self.assertFalse(AccessAttempt.objects.filter(username="clerk").exists())
        self.assertTrue(AuthEvent.objects.filter(event_type=AuthEventType.PASSWORD_RESET).exists())
        login = self.client.post(
            reverse("v1:auth:login"), {"username": "clerk", "password": NEW_PW, "device_id": "d1"}, format="json"
        )
        self.assertEqual(login.data["error"]["code"], ErrorCode.MFA_REQUIRED)
        run_worker()
        self.assertEqual(mail.outbox[-1].subject, "Your password was changed")

    def test_a_link_works_once(self) -> None:
        token = self._link()
        self.assertEqual(self._confirm(token).status_code, status.HTTP_200_OK)
        again = self._confirm(token, "Yet-Another-Phrase-31")
        self.assertEqual(again.data["error"]["code"], ErrorCode.TOKEN_INVALID)

    def test_a_weak_password_leaves_the_link_usable(self) -> None:
        token = self._link()
        weak = self._confirm(token, "short")
        self.assertEqual(weak.data["error"]["code"], ErrorCode.PASSWORD_WEAK)
        self.assertEqual(self._confirm(token).status_code, status.HTTP_200_OK)

    def test_expired_and_unknown_links_are_refused(self) -> None:
        token = self._link()
        UserToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self._confirm(token).data["error"]["code"], ErrorCode.TOKEN_INVALID)
        self.assertEqual(self._confirm("not-a-real-token").data["error"]["code"], ErrorCode.TOKEN_INVALID)

    def test_a_new_link_replaces_the_old_one(self) -> None:
        first = self._link()
        second = self._link()
        self.assertEqual(self._confirm(first).data["error"]["code"], ErrorCode.TOKEN_INVALID)
        self.assertEqual(self._confirm(second).status_code, status.HTTP_200_OK)

    def test_a_password_change_kills_an_outstanding_link(self) -> None:
        token = self._link()
        services.change_own_password(user=self.user, current_password=STRONG_PW, new_password="Changed-Phrase-44")
        self.assertEqual(self._confirm(token).data["error"]["code"], ErrorCode.TOKEN_INVALID)

    def test_an_email_change_kills_an_outstanding_link(self) -> None:
        token = self._link()
        User.objects.filter(pk=self.user.pk).update(email="other@example.com")
        self.assertEqual(self._confirm(token).data["error"]["code"], ErrorCode.TOKEN_INVALID)

    def test_an_old_access_token_dies_with_the_reset(self) -> None:
        session, _ = services.issue_session(user=self.user, device_id="laptop")
        access = services.build_access_token(self.user, session, False)
        self._confirm(self._link())
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(client.get(reverse("v1:auth:me")).status_code, status.HTTP_401_UNAUTHORIZED)


class SessionAgeTests(TestCase):
    """A session rotated from a login made before a password change cannot outlive it."""

    def test_rotation_carries_auth_time_and_is_refused_after_a_reset(self) -> None:
        user = make_user()
        session, raw = services.issue_session(user=user, device_id="phone")
        rotated = services.refresh_session(raw_token=raw)
        self.assertEqual(rotated["session"].auth_time, session.auth_time)
        UserSecurityState.objects.filter(user=user).update(password_changed_at=timezone.now())
        from authenticate.exceptions import InvalidRefreshTokenError

        with self.assertRaises(InvalidRefreshTokenError):
            services.refresh_session(raw_token=rotated["refresh"])

    def test_a_session_created_after_the_reset_from_an_older_login_is_rejected(self) -> None:
        user = make_user()
        earlier = timezone.now() - timedelta(minutes=5)
        UserSecurityState.objects.filter(user=user).update(password_changed_at=timezone.now() - timedelta(minutes=1))
        session, _ = services.issue_session(user=user, device_id="phone")
        AuthSession.objects.filter(pk=session.pk).update(auth_time=earlier)
        session.refresh_from_db()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.build_access_token(user, session, False)}")
        self.assertEqual(client.get(reverse("v1:auth:me")).status_code, status.HTTP_401_UNAUTHORIZED)


class EmailChangeTests(APITestCase):
    def setUp(self) -> None:
        self.user = make_user(email="old@example.com")
        verify_email(self.user)
        session, _ = services.issue_session(user=self.user, device_id="laptop")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.build_access_token(self.user, session, False)}")

    def _change(self, email: str):
        return self.client.patch(reverse("v1:auth:me"), {"email": email, "current_password": STRONG_PW}, format="json")

    def _mail_to(self, address: str) -> mail.EmailMessage:
        return next(m for m in mail.outbox if m.to == [address])

    def test_a_new_address_waits_until_verified_and_the_old_one_is_told(self) -> None:
        response = self._change("New@Example.com")
        self.assertEqual(response.data["data"]["pending_email"], "new@example.com")
        run_worker()
        self.assertIn("/verify-email#token=", self._mail_to("new@example.com").body)
        notice = self._mail_to("old@example.com")
        self.assertIn("/revert-email#token=", notice.body)
        verify = self.client.post(
            reverse("v1:auth:email-verify"), {"token": token_from(self._mail_to("new@example.com"))}, format="json"
        )
        self.assertEqual(verify.status_code, status.HTTP_200_OK, verify.data)
        self.user.refresh_from_db()
        self.assertEqual((self.user.email, self.user.pending_email), ("new@example.com", ""))
        self.assertTrue(self.user.has_verified_email)

    def test_an_address_held_by_another_account_is_refused(self) -> None:
        make_user("other", email="taken@example.com")
        response = self._change("TAKEN@example.com")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], ErrorCode.EMAIL_TAKEN)

    def test_claimed_in_the_meantime_is_a_conflict_at_verification(self) -> None:
        self._change("wanted@example.com")
        run_worker()
        token = token_from(self._mail_to("wanted@example.com"))
        make_user("sniper", email="wanted@example.com")
        response = self.client.post(reverse("v1:auth:email-verify"), {"token": token}, format="json")
        self.assertEqual(response.data["error"]["code"], ErrorCode.EMAIL_TAKEN)

    def test_a_superseded_pending_address_cannot_be_verified(self) -> None:
        self._change("first@example.com")
        run_worker()
        stale = token_from(self._mail_to("first@example.com"))
        self._change("second@example.com")
        response = self.client.post(reverse("v1:auth:email-verify"), {"token": stale}, format="json")
        self.assertEqual(response.data["error"]["code"], ErrorCode.TOKEN_INVALID)

    def test_this_wasnt_me_restores_and_blocks_even_after_a_password_reset(self) -> None:
        self._change("attacker@example.com")
        run_worker()
        revert = token_from(self._mail_to("old@example.com"))
        self.client.post(
            reverse("v1:auth:email-verify"),
            {"token": token_from(self._mail_to("attacker@example.com"))},
            format="json",
        )
        services.change_own_password(user=self.user, current_password=STRONG_PW, new_password=NEW_PW)
        response = self.client.post(reverse("v1:auth:email-revert"), {"token": revert}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "old@example.com")
        self.assertFalse(self.user.is_active)
        self.assertFalse(AuthSession.objects.filter(user=self.user, is_active=True).exists())
        again = self.client.post(reverse("v1:auth:email-revert"), {"token": revert}, format="json")
        self.assertEqual(again.data["error"]["code"], ErrorCode.TOKEN_INVALID)

    def test_resend(self) -> None:
        url = reverse("v1:auth:email-verify-resend")
        self.assertEqual(self.client.post(url).data["error"]["code"], ErrorCode.EMAIL_NOTHING_TO_VERIFY)
        User.objects.filter(pk=self.user.pk).update(email_verified_at=None)
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        run_worker()
        token = token_from(self._mail_to("old@example.com"))
        self.client.post(reverse("v1:auth:email-verify"), {"token": token}, format="json")
        self.user.refresh_from_db()
        self.assertTrue(self.user.has_verified_email)

    def test_email_lookups_use_the_case_insensitive_index_expression(self) -> None:
        """Regression (2026-09-27): ``email_in_use`` and the reset-identifier lookup
        filtered ``email = <lowered>``, which the ``uniq_user_email_ci`` index on
        ``LOWER(email) WHERE NOT email = ''`` cannot serve, and which missed an
        address stored in mixed case (the Django admin writes it as typed)."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from authenticate.selectors import email_in_use, get_user_by_login_identifier

        holder = make_user("holder")
        User.objects.filter(pk=holder.pk).update(email="Mixed.Case@Example.com")
        with CaptureQueriesContext(connection) as captured:
            self.assertTrue(email_in_use("mixed.case@example.com"))
            self.assertEqual(get_user_by_login_identifier("MIXED.case@example.com"), holder)
        self.assertFalse(email_in_use("mixed.case@example.com", exclude_user_id=holder.pk))
        for query in captured.captured_queries:
            self.assertIn('LOWER("authenticate_user"."email")', query["sql"])
            self.assertIn('NOT ("authenticate_user"."email" = \'\'', query["sql"])

    def test_emails_are_unique_ignoring_case(self) -> None:
        with self.assertRaises(IntegrityError):
            User.objects.create(
                username="dup", authority_type=AuthorityType.ADMIN, display_name="D", email="OLD@example.com"
            )


class ManagedEmailTests(APITestCase):
    def setUp(self) -> None:
        self.root = make_user("root", authority=AuthorityType.SUPERADMIN)
        add_totp(self.root)  # a superadmin reaches users/ only once enrolled (credential gate)
        session, _ = services.issue_session(user=self.root, device_id="desk")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.build_access_token(self.root, session, False)}")

    def test_an_email_given_at_creation_is_pending_until_verified(self) -> None:
        response = self.client.post(
            reverse("v1:auth:user-list"),
            {"username": "newclerk", "authority_type": "admin", "email": "NewClerk@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        user = response.data["data"]["user"]
        self.assertEqual(
            (user["email"], user["pending_email"], user["email_verified"]), ("", "newclerk@example.com", False)
        )
        run_worker()
        self.assertEqual(mail.outbox[0].to, ["newclerk@example.com"])

    def test_creation_with_a_taken_email_is_refused(self) -> None:
        make_user("holder", email="held@example.com")
        response = self.client.post(
            reverse("v1:auth:user-list"),
            {"username": "second", "authority_type": "admin", "email": "held@example.com"},
            format="json",
        )
        self.assertEqual(response.data["error"]["code"], ErrorCode.EMAIL_TAKEN)
        self.assertFalse(User.objects.filter(username="second").exists())


class BackupCodeTests(APITestCase):
    def setUp(self) -> None:
        self.user = make_user(email="clerk@example.com")
        verify_email(self.user)
        services.begin_mfa_enrollment(self.user, STRONG_PW)
        self.device = TOTPDevice.objects.get(user=self.user)
        self.codes = services.confirm_mfa_enrollment(self.user, code_for(self.device))
        self.device.refresh_from_db()

    def _login(self, **second_factor: str):
        return APIClient().post(
            reverse("v1:auth:login"),
            {"username": "clerk", "password": STRONG_PW, "device_id": "d1", **second_factor},
            format="json",
        )

    def test_ten_codes_shown_once_and_stored_only_as_keyed_hashes(self) -> None:
        self.assertEqual(len(self.codes), 10)
        self.assertTrue(all(re.fullmatch(r"[a-z2-7]{5}-[a-z2-7]{5}", code) for code in self.codes))
        stored = set(MfaBackupCode.objects.values_list("code_hash", flat=True))
        self.assertFalse(stored & ({code for code in self.codes} | {code.replace("-", "") for code in self.codes}))

    def test_enrollment_returns_them_over_http(self) -> None:
        other = make_user("other")
        services.begin_mfa_enrollment(other, STRONG_PW)
        device = TOTPDevice.objects.get(user=other)
        session, _ = services.issue_session(user=other, device_id="x")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.build_access_token(other, session, False)}")
        response = client.post(reverse("v1:auth:mfa-verify"), {"code": code_for(device)}, format="json")
        self.assertEqual(len(response.data["data"]["backup_codes"]), 10)

    def test_a_backup_code_signs_in_exactly_once_and_mails_the_count(self) -> None:
        code = self.codes[0].upper()  # case and dash are forgiven
        self.assertEqual(self._login(backup_code=code).status_code, status.HTTP_200_OK)
        self.assertEqual(self._login(backup_code=code).data["error"]["code"], ErrorCode.MFA_INVALID)
        self.assertEqual(services.backup_codes_remaining(self.user), 9)
        event = AuthEvent.objects.get(event_type=AuthEventType.BACKUP_CODE_USED)
        self.assertEqual(event.metadata, {"remaining": 9})
        run_worker()
        self.assertIn("You have 9 backup codes left.", mail.outbox[-1].body)

    def test_status_and_regeneration(self) -> None:
        session, _ = services.issue_session(user=self.user, device_id="d2")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.build_access_token(self.user, session, False)}")
        url = reverse("v1:auth:mfa-backup-codes")
        self.assertEqual(self.client.get(url).data["data"], {"remaining": 10})
        refused = self.client.post(
            url, {"current_password": STRONG_PW, "code": self.codes[1].replace("-", "")}, format="json"
        )
        self.assertEqual(refused.data["error"]["code"], ErrorCode.MFA_INVALID)  # a backup code cannot mint more
        fresh = self.client.post(url, {"current_password": STRONG_PW, "code": code_for(self.device)}, format="json")
        self.assertEqual(fresh.status_code, status.HTTP_200_OK, fresh.data)
        self.assertEqual(self._login(backup_code=self.codes[2]).data["error"]["code"], ErrorCode.MFA_INVALID)
        self.assertEqual(
            self._login(backup_code=fresh.data["data"]["backup_codes"][0]).status_code, status.HTTP_200_OK
        )

    @override_settings(AUTH_MAX_ACTIVE_DEVICES=1)
    def test_a_device_limit_refusal_does_not_spend_the_backup_code(self) -> None:
        """Regression (2026-09-27): the code was spent by ``check_second_factor``
        before ``issue_session`` refused the device, so a login that opened no
        session still cost one of ten codes, and audited it as used."""
        services.issue_session(user=self.user, device_id="elsewhere")
        response = self._login(backup_code=self.codes[0])
        self.assertEqual(response.data["error"]["code"], ErrorCode.DEVICE_LIMIT_REACHED)
        self.assertEqual(services.backup_codes_remaining(self.user), 10)
        self.assertFalse(AuthEvent.objects.filter(event_type=AuthEventType.BACKUP_CODE_USED).exists())
        # The same code still works once a slot is free.
        AuthSession.objects.filter(user=self.user).update(is_active=False)
        self.assertEqual(self._login(backup_code=self.codes[0]).status_code, status.HTTP_200_OK)
        self.assertEqual(services.backup_codes_remaining(self.user), 9)

    def test_disabling_or_resetting_mfa_deletes_them(self) -> None:
        services.disable_mfa(self.user, STRONG_PW, code_for(self.device))
        self.assertFalse(MfaBackupCode.objects.filter(user=self.user).exists())

    def test_rotating_the_key_id_retires_the_set(self) -> None:
        with override_settings(MFA_BACKUP_CODE_KEY_ID="2"):
            self.assertEqual(services.backup_codes_remaining(self.user), 0)
            self.assertEqual(self._login(backup_code=self.codes[0]).data["error"]["code"], ErrorCode.MFA_INVALID)

    def test_backup_codes_are_not_an_otp_device_so_the_admin_site_ignores_them(self) -> None:
        self.assertEqual([type(d).__name__ for d in devices_for_user(self.user)], ["TOTPDevice"])


class SecondFactorLimitTests(APITestCase):
    def setUp(self) -> None:
        self.user = make_user()
        self.device = add_totp(self.user)
        self.codes = services.issue_backup_codes(self.user)

    def _login(self, **second_factor: str):
        return self.client.post(
            reverse("v1:auth:login"),
            {"username": "clerk", "password": STRONG_PW, "device_id": "d1", **second_factor},
            format="json",
        )

    def test_five_wrong_codes_of_either_kind_lock_the_step(self) -> None:
        for attempt in range(5):
            wrong = {"otp_code": "000000"} if attempt % 2 else {"backup_code": "aaaaa-aaaaa"}
            self.assertEqual(self._login(**wrong).data["error"]["code"], ErrorCode.MFA_INVALID)
        locked = self._login(otp_code=code_for(self.device))
        self.assertEqual(locked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(locked.data["error"]["code"], ErrorCode.MFA_LOCKED)
        self.assertTrue(AuthEvent.objects.filter(event_type=AuthEventType.MFA_LOCKED).exists())
        UserSecurityState.objects.filter(user=self.user).update(mfa_locked_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self._login(otp_code=code_for(self.device)).status_code, status.HTTP_200_OK)

    def test_old_failures_age_out_of_the_window(self) -> None:
        for _ in range(4):
            self._login(otp_code="000000")
        UserSecurityState.objects.filter(user=self.user).update(
            mfa_failures_since=timezone.now() - timedelta(minutes=16)
        )
        self._login(otp_code="000000")
        state = UserSecurityState.objects.get(user=self.user)
        self.assertEqual((state.mfa_failures, state.mfa_locked_until), (1, None))

    def test_a_reset_does_not_clear_the_lock(self) -> None:
        UserSecurityState.objects.filter(user=self.user).update(
            mfa_locked_until=timezone.now() + timedelta(minutes=10)
        )
        services.admin_reset_password(actor=None, target=self.user, new_password=NEW_PW)
        self.assertIsNotNone(UserSecurityState.objects.get(user=self.user).mfa_locked_until)


class NoticeTests(TestCase):
    def test_notices_go_only_to_a_verified_address(self) -> None:
        verified = make_user("verified", email="v@example.com")
        verify_email(verified)
        unverified = make_user("unverified", email="u@example.com")
        for user in (verified, unverified):
            services.change_own_password(user=user, current_password=STRONG_PW, new_password=NEW_PW)
        run_worker()
        self.assertEqual([m.to for m in mail.outbox], [["v@example.com"]])
        self.assertNotIn("verified", mail.outbox[0].subject)  # subjects never carry names

    def test_blocking_kills_outstanding_links_but_not_the_notice(self) -> None:
        user, _ = eligible_user()
        services.request_password_reset(identifier="clerk")
        run_worker()
        root = make_user("root", authority=AuthorityType.SUPERADMIN)
        services.block_account(actor=root, target=user, reason="left the company")
        self.assertFalse(UserToken.objects.filter(user=user, purpose=TokenPurpose.PASSWORD_RESET).exists())
        run_worker()
        self.assertEqual(mail.outbox[-1].subject, "Your account was blocked")
