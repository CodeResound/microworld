"""Server-side credential gates, the enrolment password, and the password-check throttle.

Regression (2026-09-27 audit, owner-approved hardening):

- ``must_change_password`` and "superadmin without a confirmed authenticator"
  were only *reported* to the client (on login and ``me/``). Every staff
  endpoint in every app still answered a session in either state, so a
  temporary password or a superadmin with no second factor had the full API.
  Both are now refused in the authenticator, with an allow-list the views
  declare for themselves.
- ``mfa/enroll/`` took no password: a stolen session could bind the attacker's
  authenticator to the account. It now requires ``current_password``, and
  confirming the enrolment signs out every other session.
- The endpoints that re-check the current password after login had no rate
  limit, so a stolen session was an unlimited password-guessing oracle.
"""

from __future__ import annotations

from typing import Any
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from authenticate import services
from authenticate.authentication import OptionalStaffJWTAuthentication, SessionBoundJWTAuthentication
from authenticate.constants import AuthEventType, AuthorityType, ErrorCode, SessionRevocationReason
from authenticate.models import AuthEvent, AuthSession, User
from authenticate.selectors import has_confirmed_mfa

STRONG_PW = "Str0ng-Passphrase-17"
NEW_PW = "An0ther-Str0ng-Phrase-42"


def make_user(username: str, authority: str = AuthorityType.ADMIN, *, must_change: bool = False) -> User:
    return services.create_account(
        username=username,
        password=STRONG_PW,
        authority_type=authority,
        provisioned_via="admin_created",
        must_change_password=must_change,
        display_name="U",
    )


def confirm_device(user: User) -> TOTPDevice:
    return TOTPDevice.objects.create(user=user, name="default", confirmed=True)


def code_for(device: TOTPDevice) -> str:
    value = totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits, drift=device.drift)
    return f"{value:0{device.digits}d}"


def token_for(user: User, device_id: str = "dev-a") -> str:
    session, _ = services.issue_session(user=user, device_id=device_id)
    return services.build_access_token(user, session, must_change_password=False)


# Staff endpoints in every app that authenticates through SessionBoundJWTAuthentication.
# A GET each, so nothing is written whether or not the gate holds.
STAFF_ROUTES_ELSEWHERE = (
    "v1:auth:session-list",
    "v1:inventory:brand-list",
    "v1:orders:admin-list",
    "v1:company:admin-profile",
    "v1:notifications:email-list",
    "v1:audit:event-list",
    "v1:policy:app-list",
)


class _GateCase(APITestCase):
    def _as(self, user: User) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(user)}")

    def assert_gated(self, resp: Any, code: str) -> None:
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN, getattr(resp, "data", resp))
        self.assertEqual(resp.data["success"], False)
        self.assertEqual(resp.data["error"]["code"], code)
        self.assertIn("message", resp.data["error"])
        self.assertIn("meta", resp.data)


class TestPasswordChangeGate(_GateCase):
    def setUp(self) -> None:
        self.user = make_user("fresh", must_change=True)
        self._as(self.user)

    def test_staff_endpoints_in_every_app_are_refused(self) -> None:
        for name in STAFF_ROUTES_ELSEWHERE:
            with self.subTest(route=name):
                self.assert_gated(self.client.get(reverse(name)), ErrorCode.PASSWORD_CHANGE_REQUIRED)

    def test_profile_edit_is_refused(self) -> None:
        resp = self.client.patch(reverse("v1:auth:me"), {"display_name": "x"}, format="json")
        self.assert_gated(resp, ErrorCode.PASSWORD_CHANGE_REQUIRED)

    def test_mfa_enrol_waits_for_the_password_change(self) -> None:
        resp = self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": STRONG_PW}, format="json")
        self.assert_gated(resp, ErrorCode.PASSWORD_CHANGE_REQUIRED)

    def test_me_is_readable(self) -> None:
        resp = self.client.get(reverse("v1:auth:me"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["data"]["must_change_password"])

    def test_logout_works(self) -> None:
        self.assertEqual(self.client.post(reverse("v1:auth:logout")).status_code, status.HTTP_200_OK)

    def test_password_change_works_and_lifts_the_gate(self) -> None:
        resp = self.client.post(
            reverse("v1:auth:password-change"),
            {"current_password": STRONG_PW, "new_password": NEW_PW},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self._as(User.objects.get(pk=self.user.pk))  # every session was revoked; sign in again
        self.assertEqual(self.client.get(reverse("v1:auth:session-list")).status_code, status.HTTP_200_OK)

    def test_refresh_still_works(self) -> None:
        """refresh/ carries no access token (public), so the gate never sees it."""
        login = self.client.post(
            reverse("v1:auth:login"),
            {"username": "fresh", "password": STRONG_PW, "device_id": "dev-r"},
            format="json",
        )
        resp = self.client.post(reverse("v1:auth:refresh"), {"refresh": login.data["data"]["refresh"]}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["data"]["must_change_password"])

    def test_the_password_gate_comes_before_the_mfa_gate(self) -> None:
        root = make_user("root", AuthorityType.SUPERADMIN, must_change=True)
        self._as(root)
        self.assert_gated(self.client.get(reverse("v1:auth:user-list")), ErrorCode.PASSWORD_CHANGE_REQUIRED)


class TestMfaEnrollmentGate(_GateCase):
    def setUp(self) -> None:
        self.root = make_user("root", AuthorityType.SUPERADMIN)
        self._as(self.root)

    def test_staff_endpoints_in_every_app_are_refused(self) -> None:
        for name in (*STAFF_ROUTES_ELSEWHERE, "v1:auth:user-list"):
            with self.subTest(route=name):
                self.assert_gated(self.client.get(reverse(name)), ErrorCode.MFA_ENROLLMENT_REQUIRED)

    def test_profile_edit_is_refused(self) -> None:
        resp = self.client.patch(reverse("v1:auth:me"), {"display_name": "x"}, format="json")
        self.assert_gated(resp, ErrorCode.MFA_ENROLLMENT_REQUIRED)

    def test_setup_endpoints_stay_open(self) -> None:
        me = self.client.get(reverse("v1:auth:me"))
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertTrue(me.data["data"]["mfa_enrollment_required"])

        enroll = self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": STRONG_PW}, format="json")
        self.assertEqual(enroll.status_code, status.HTTP_200_OK)
        device = services.get_unconfirmed_totp_device(self.root)
        verify = self.client.post(reverse("v1:auth:mfa-verify"), {"code": code_for(device)}, format="json")
        self.assertEqual(verify.status_code, status.HTTP_200_OK)
        self.assertEqual(len(verify.data["data"]["backup_codes"]), 10)

        # The same session goes on, now past the gate.
        self.assertEqual(self.client.get(reverse("v1:auth:user-list")).status_code, status.HTTP_200_OK)

    def test_password_change_and_logout_stay_open(self) -> None:
        self.assertEqual(self.client.post(reverse("v1:auth:logout")).status_code, status.HTTP_200_OK)
        self._as(self.root)
        resp = self.client.post(
            reverse("v1:auth:password-change"),
            {"current_password": STRONG_PW, "new_password": NEW_PW},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_an_enrolled_superadmin_is_not_gated(self) -> None:
        confirm_device(self.root)
        self.assertEqual(self.client.get(reverse("v1:auth:user-list")).status_code, status.HTTP_200_OK)

    def test_an_admin_without_mfa_is_not_gated(self) -> None:
        self._as(make_user("clerk"))
        self.assertEqual(self.client.get(reverse("v1:inventory:brand-list")).status_code, status.HTTP_200_OK)


class TestGateInsideTheAuthenticator(TestCase):
    """The gate's state costs no extra query, and optional staff auth goes anonymous."""

    def _request(self, token: str, view: Any = None) -> Request:
        raw = APIRequestFactory().get("/anything/", HTTP_AUTHORIZATION=f"Bearer {token}")
        return Request(raw, parser_context={"view": view})

    def test_a_superadmin_session_costs_two_queries(self) -> None:
        root = make_user("root", AuthorityType.SUPERADMIN)
        validated = AccessToken(token_for(root))
        with self.assertNumQueries(2):
            SessionBoundJWTAuthentication().get_user(validated)

    def test_optional_staff_auth_treats_a_gated_token_as_anonymous(self) -> None:
        for user in (make_user("fresh", must_change=True), make_user("root", AuthorityType.SUPERADMIN)):
            with self.subTest(user=user.username):
                self.assertIsNone(OptionalStaffJWTAuthentication().authenticate(self._request(token_for(user))))

    def test_optional_staff_auth_still_authenticates_a_clear_token(self) -> None:
        clerk = make_user("clerk")
        result = OptionalStaffJWTAuthentication().authenticate(self._request(token_for(clerk)))
        self.assertIsNotNone(result)
        self.assertEqual(result[0].pk, clerk.pk)

    def test_public_media_answers_a_gated_token_as_it_answers_anyone(self) -> None:
        """A missing brand logo is 404 to the public; a gated staff token must not turn it into 403."""
        client = self.client_class()
        url = reverse("v1:inventory:brand-logo", kwargs={"pk": "00000000-0000-0000-0000-000000000000"})
        resp = client.get(url, HTTP_AUTHORIZATION=f"Bearer {token_for(make_user('fresh', must_change=True))}")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)


class TestMfaEnrolRequiresPassword(APITestCase):
    def setUp(self) -> None:
        self.user = make_user("clerk")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.user)}")

    def test_missing_password_is_a_validation_error(self) -> None:
        resp = self.client.post(reverse("v1:auth:mfa-enroll"), {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("current_password", resp.data["error"]["details"])
        self.assertFalse(TOTPDevice.objects.filter(user=self.user).exists())

    def test_wrong_password_is_refused(self) -> None:
        resp = self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": "wrong-one"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)
        self.assertFalse(TOTPDevice.objects.filter(user=self.user).exists())

    def test_right_password_starts_enrolment(self) -> None:
        resp = self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": STRONG_PW}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("secret", resp.data["data"])


class TestMfaConfirmSignsOutOtherSessions(APITestCase):
    def test_other_sessions_are_revoked_and_this_one_kept(self) -> None:
        user = make_user("clerk")
        other, _ = services.issue_session(user=user, device_id="dev-other")
        current, _ = services.issue_session(user=user, device_id="dev-current")
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {services.build_access_token(user, current, must_change_password=False)}"
        )
        self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": STRONG_PW}, format="json")
        device = services.get_unconfirmed_totp_device(user)

        resp = self.client.post(reverse("v1:auth:mfa-verify"), {"code": code_for(device)}, format="json")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        other.refresh_from_db()
        current.refresh_from_db()
        self.assertFalse(other.is_active)
        self.assertEqual(other.revoked_reason, SessionRevocationReason.MFA_CHANGE)
        self.assertTrue(current.is_active)
        self.assertTrue(has_confirmed_mfa(user))
        self.assertEqual(self.client.get(reverse("v1:auth:me")).status_code, status.HTTP_200_OK)
        event = AuthEvent.objects.get(subject=user, event_type=AuthEventType.MFA_ENABLED)
        self.assertEqual(event.metadata.get("sessions_revoked"), 1)

    def test_a_wrong_code_revokes_nothing(self) -> None:
        user = make_user("clerk")
        services.issue_session(user=user, device_id="dev-other")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(user, 'dev-current')}")
        self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": STRONG_PW}, format="json")
        self.client.post(reverse("v1:auth:mfa-verify"), {"code": "000000"}, format="json")
        self.assertEqual(AuthSession.objects.filter(user=user, is_active=True).count(), 2)


class TestPasswordCheckThrottle(APITestCase):
    """Each password-checking endpoint shares one per-user bucket (``auth_password_check``)."""

    def setUp(self) -> None:
        from authenticate.throttling import PasswordCheckThrottle

        cache.clear()
        self.addCleanup(cache.clear)
        rates = {**PasswordCheckThrottle.THROTTLE_RATES, "auth_password_check": "2/hour"}
        patcher = mock.patch.object(PasswordCheckThrottle, "THROTTLE_RATES", rates)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = make_user("clerk")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.user)}")

    def _third_is_throttled(self, method: str, url: str, body: dict[str, Any]) -> None:
        send = getattr(self.client, method)
        for _ in range(2):
            self.assertNotEqual(send(url, body, format="json").status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        resp = send(url, body, format="json")
        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(resp.data["error"]["code"], "RATE_LIMIT_EXCEEDED")
        self.assertIn("Retry-After", resp)

    def test_password_change(self) -> None:
        body = {"current_password": "wrong-one", "new_password": NEW_PW}
        self._third_is_throttled("post", reverse("v1:auth:password-change"), body)

    def test_email_change_on_me(self) -> None:
        body = {"email": "new@example.com", "current_password": "wrong-one"}
        self._third_is_throttled("patch", reverse("v1:auth:me"), body)

    def test_mfa_enrol(self) -> None:
        self._third_is_throttled("post", reverse("v1:auth:mfa-enroll"), {"current_password": "wrong-one"})

    def test_mfa_disable(self) -> None:
        confirm_device(self.user)
        body = {"current_password": "wrong-one", "code": "000000"}
        self._third_is_throttled("post", reverse("v1:auth:mfa-disable"), body)

    def test_backup_code_regeneration(self) -> None:
        confirm_device(self.user)
        body = {"current_password": "wrong-one", "code": "000000"}
        self._third_is_throttled("post", reverse("v1:auth:mfa-backup-codes"), body)

    def test_the_endpoints_share_one_bucket(self) -> None:
        self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": "wrong-one"}, format="json")
        self.client.patch(reverse("v1:auth:me"), {"email": "x@example.com", "current_password": "no"}, format="json")
        resp = self.client.post(
            reverse("v1:auth:password-change"), {"current_password": "no", "new_password": NEW_PW}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_reads_and_plain_profile_edits_are_not_counted(self) -> None:
        for _ in range(3):
            self.assertEqual(self.client.get(reverse("v1:auth:me")).status_code, status.HTTP_200_OK)
            self.assertEqual(self.client.get(reverse("v1:auth:mfa-backup-codes")).status_code, status.HTTP_200_OK)
            resp = self.client.patch(reverse("v1:auth:me"), {"display_name": "Clerk"}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_the_bucket_is_per_user(self) -> None:
        for _ in range(2):
            self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": "wrong-one"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(make_user('other'))}")
        resp = self.client.post(reverse("v1:auth:mfa-enroll"), {"current_password": "wrong-one"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
