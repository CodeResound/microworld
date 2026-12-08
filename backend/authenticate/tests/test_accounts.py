"""Phase 3 tests: account management + authority hierarchy + session/event admin."""

from __future__ import annotations

from datetime import timedelta

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.test import APITestCase

from authenticate import services
from authenticate.constants import AuthEventType, AuthorityType, ErrorCode
from authenticate.models import AuthEvent, AuthSession, User
from authenticate.selectors import has_confirmed_mfa

STRONG_PW = "Str0ng-Passphrase-17"


def make(username: str, authority: str) -> User:
    user = services.create_account(
        username=username,
        password=STRONG_PW,
        authority_type=authority,
        provisioned_via="admin_created",
        must_change_password=False,
        display_name="U",
    )
    if authority == AuthorityType.SUPERADMIN:
        # An enrolled owner: a superadmin without an authenticator is held at the
        # MFA enrolment gate (test_credential_gates.py covers that state).
        TOTPDevice.objects.create(user=user, name="default", confirmed=True)
    return user


def token_for(user: User) -> str:
    session, _ = services.issue_session(user=user, device_id=f"test-{user.username}")
    return services.build_access_token(user, session, must_change_password=False)


class TestAccountCreate(APITestCase):
    def setUp(self) -> None:
        self.superadmin = make("root", AuthorityType.SUPERADMIN)
        self.admin = make("adminx", AuthorityType.ADMIN)
        self.url = reverse("v1:auth:user-list")

    def _as(self, user: User) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(user)}")

    def test_superadmin_creates_admin_with_generated_password(self) -> None:
        self._as(self.superadmin)
        resp = self.client.post(self.url, {"username": "newadmin", "authority_type": "admin"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIn("temporary_password", resp.data["data"])
        created = User.objects.get(username="newadmin")
        self.assertEqual(created.authority_type, AuthorityType.ADMIN)
        self.assertTrue(created.security_state.must_change_password)

    def test_admin_creates_nobody(self) -> None:
        """Removing the staff tier left `admin` managing no one.

        Provisioning collapses onto superadmin by design: the owner holds
        superadmin and issues an admin login per person, so no admin can create
        a colleague. Refusal is a 403 from the view's authority check, which
        runs before serialization — the caller never learns the field shape of
        an endpoint they may not use.
        """
        self._as(self.admin)
        resp = self.client.post(self.url, {"username": "adm1", "authority_type": "admin"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(User.objects.filter(username="adm1").exists())

    def test_staff_is_no_longer_an_accepted_authority(self) -> None:
        """`staff` was removed from the enum, so the value is now a 400, not a 403.

        The distinction matters: 403 would imply the tier exists and is barred,
        400 says correctly that no such authority exists at all.
        """
        self._as(self.superadmin)
        resp = self.client.post(self.url, {"username": "adm3", "authority_type": "staff"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("authority_type", resp.data["error"]["details"])

    def test_username_breaking_the_format_rule_is_a_validation_error(self) -> None:
        """Regression (2026-09-27): "a b" passed the serializer and the model's
        ``full_clean`` raised a Django ``ValidationError`` — an unhandled 500."""
        self._as(self.superadmin)
        for bad in ("a b", "-dash", "नाम"):
            resp = self.client.post(self.url, {"username": bad, "authority_type": "admin"}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, bad)
            self.assertFalse(resp.data["success"])
            self.assertEqual(resp.data["error"]["code"], "VALIDATION_ERROR")
            self.assertIn("username", resp.data["error"]["details"])
        self.assertFalse(User.objects.filter(authority_type=AuthorityType.ADMIN).exclude(username="adminx").exists())

    def test_username_is_normalized_before_the_format_rule(self) -> None:
        self._as(self.superadmin)
        resp = self.client.post(self.url, {"username": "  NewAdmin ", "authority_type": "admin"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.filter(username="newadmin").exists())

    def test_username_taken(self) -> None:
        self._as(self.superadmin)
        make("dupe", AuthorityType.ADMIN)
        resp = self.client.post(self.url, {"username": "dupe", "authority_type": "admin"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.USERNAME_TAKEN)

    def test_a_weak_supplied_password_is_refused(self) -> None:
        """Regression (2026-09-27): ``create_managed_account`` never ran the
        strength validators on a superadmin-supplied password (the admin reset
        endpoint did), so ``"password"`` became a live admin credential."""
        self._as(self.superadmin)
        resp = self.client.post(
            self.url, {"username": "weakling", "authority_type": "admin", "password": "password"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.PASSWORD_WEAK)
        self.assertIn("password", resp.data["error"]["details"])
        self.assertFalse(User.objects.filter(username="weakling").exists())

    def test_a_strong_supplied_password_is_accepted_and_not_echoed(self) -> None:
        self._as(self.superadmin)
        resp = self.client.post(
            self.url, {"username": "strongone", "authority_type": "admin", "password": STRONG_PW}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("temporary_password", resp.data["data"])
        self.assertTrue(User.objects.get(username="strongone").check_password(STRONG_PW))

    def test_admin_is_refused_the_account_list(self) -> None:
        """An authority that manages nobody is denied, not handed an empty page.

        This previously asserted `200 []`, which an actor managing no one holds
        no authority to receive: `get_manageable_users` returns `none()` for
        them, so the endpoint answered success for a request it should refuse.
        Nothing leaked — the queryset really was empty — but it was the one route
        in this app whose denial was indistinguishable from a permitted empty
        result, and a client could not tell the two apart. Since the staff tier
        was removed, this is the path every admin takes.
        """
        self._as(self.admin)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_is_refused_before_field_validation(self) -> None:
        """Denial must not describe the endpoint it is refusing.

        Posting garbage used to return 400 with the serializer's field errors —
        enumerating the shape of an endpoint the caller may not use — because
        validation ran before the authority check.
        """
        self._as(self.admin)
        resp = self.client.post(self.url, {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


class TestAccountManagement(APITestCase):
    def setUp(self) -> None:
        self.superadmin = make("root", AuthorityType.SUPERADMIN)
        self.lm = make("storeadmin", AuthorityType.ADMIN)
        self.other_superadmin = make("root2", AuthorityType.SUPERADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")

    def _url(self, name: str, user: User) -> str:
        return reverse(f"v1:auth:{name}", args=[user.id])

    def test_read_managed_account(self) -> None:
        resp = self.client.get(self._url("user-detail", self.lm))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["data"]["username"], "storeadmin")

    def test_out_of_tier_is_404(self) -> None:
        # nobody manages a superadmin through the API — recovery is the
        # deployment commands, not an endpoint
        resp = self.client.get(self._url("user-detail", self.other_superadmin))
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.USER_NOT_FOUND)

    def test_update_profile(self) -> None:
        resp = self.client.patch(self._url("user-detail", self.lm), {"display_name": "Renamed"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.lm.refresh_from_db()
        self.assertEqual(self.lm.display_name, "Renamed")

    def test_block_revokes_sessions(self) -> None:
        services.issue_session(user=self.lm, device_id="d1")
        resp = self.client.post(self._url("user-block", self.lm), {"reason": "policy"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.lm.refresh_from_db()
        self.assertFalse(self.lm.is_active)
        self.assertEqual(AuthSession.objects.filter(user=self.lm, is_active=True).count(), 0)

    def test_restore(self) -> None:
        services.block_account(actor=self.superadmin, target=self.lm)
        resp = self.client.post(self._url("user-restore", self.lm))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.lm.refresh_from_db()
        self.assertTrue(self.lm.is_active)

    def test_reset_password_returns_temp_and_revokes(self) -> None:
        services.issue_session(user=self.lm, device_id="d1")
        resp = self.client.post(self._url("user-reset-password", self.lm))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("temporary_password", resp.data["data"])
        self.lm.refresh_from_db()
        self.assertTrue(self.lm.security_state.must_change_password)
        self.assertEqual(AuthSession.objects.filter(user=self.lm, is_active=True).count(), 0)

    def test_reset_mfa(self) -> None:
        from django_otp.plugins.otp_totp.models import TOTPDevice

        TOTPDevice.objects.create(user=self.lm, name="default", confirmed=True)
        resp = self.client.post(self._url("user-reset-mfa", self.lm))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(has_confirmed_mfa(self.lm))

    def test_list_and_revoke_target_sessions(self) -> None:
        services.issue_session(user=self.lm, device_id="d1")
        services.issue_session(user=self.lm, device_id="d2")
        listing = self.client.get(self._url("user-session-list", self.lm))
        self.assertEqual(len(listing.data["data"]), 2)
        revoke = self.client.post(self._url("user-session-revoke", self.lm))
        self.assertEqual(revoke.data["data"]["revoked"], 2)

    def test_events_review(self) -> None:
        services.record_auth_event(
            event_type="login_success", subject=self.lm, subject_username=self.lm.username, success=True
        )
        resp = self.client.get(self._url("user-events", self.lm))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(resp.data["data"]), 1)


class TestAdminIsRefusedEveryAccountRoute(APITestCase):
    """An admin gets one answer on every `users/*` route: 403 before any lookup.

    Before 2026-09-26 an admin got 403 on `users/` and 404 `AUTH_USER_NOT_FOUND`
    on `users/<id>/*`, so the error depended on the route. The existence of the
    target must not change the answer either, or the 404/403 split becomes a way
    to find out which account ids exist.
    """

    def setUp(self) -> None:
        self.admin = make("adm-gate", AuthorityType.ADMIN)
        self.other = make("adm-other", AuthorityType.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def test_detail_routes_are_403_permission_denied_for_real_and_absent_targets(self) -> None:
        absent = "00000000-0000-4000-8000-000000000000"
        for target in (str(self.other.id), absent):
            with self.subTest(target=target):
                resp = self.client.get(reverse("v1:auth:user-detail", args=[target]))
                self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(resp.data["error"]["code"], "PERMISSION_DENIED")
                self.assertFalse(resp.data["success"])

    def test_write_route_is_refused_before_validation(self) -> None:
        resp = self.client.post(
            reverse("v1:auth:user-block", args=[self.other.id]), {"reason": "x" * 999}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.other.refresh_from_db()
        self.assertTrue(self.other.is_active)


class TestBlockMetadataOnAccountReads(APITestCase):
    """`blocked_at`/`blocked_reason` are on the management reads, not on `me`."""

    def setUp(self) -> None:
        self.superadmin = make("root-blk", AuthorityType.SUPERADMIN)
        self.target = make("adm-blk", AuthorityType.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")

    def test_active_account_has_null_block_fields(self) -> None:
        resp = self.client.get(reverse("v1:auth:user-detail", args=[self.target.id]))
        self.assertIsNone(resp.data["data"]["blocked_at"])
        self.assertIsNone(resp.data["data"]["blocked_reason"])

    def test_blocked_account_carries_the_full_reason_on_detail_and_list(self) -> None:
        reason = "Shared the login with a courier. " * 5  # longer than the 100-char event copy
        services.block_account(actor=self.superadmin, target=self.target, reason=reason)
        detail = self.client.get(reverse("v1:auth:user-detail", args=[self.target.id]))
        self.assertEqual(detail.data["data"]["blocked_reason"], reason)
        self.assertIsNotNone(detail.data["data"]["blocked_at"])
        listing = self.client.get(reverse("v1:auth:user-list"))
        row = next(r for r in listing.data["data"] if r["id"] == str(self.target.id))
        self.assertEqual(row["blocked_reason"], reason)

    def test_restore_clears_the_block_fields(self) -> None:
        services.block_account(actor=self.superadmin, target=self.target, reason="temp")
        services.restore_account(actor=self.superadmin, target=self.target)
        resp = self.client.get(reverse("v1:auth:user-detail", args=[self.target.id]))
        self.assertIsNone(resp.data["data"]["blocked_at"])
        self.assertIsNone(resp.data["data"]["blocked_reason"])

    def test_me_does_not_expose_block_fields(self) -> None:
        resp = self.client.get(reverse("v1:auth:me"))
        self.assertNotIn("blocked_at", resp.data["data"])
        self.assertNotIn("blocked_reason", resp.data["data"])


class TestEditOwnProfile(APITestCase):
    """`PATCH /me/`: anyone may edit their own details; email needs the password."""

    def setUp(self) -> None:
        self.user = make("root-self", AuthorityType.SUPERADMIN)
        self.user.email = "old@example.com"
        self.user.save(update_fields=["email"])
        self.url = reverse("v1:auth:me")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.user)}")

    def test_superadmin_edits_names_and_phone_without_a_password(self) -> None:
        resp = self.client.patch(
            self.url, {"display_name": "Owner", "full_name": "Ram Bahadur", "phone": "9800000000"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)
        self.assertEqual(resp.data["data"]["display_name"], "Owner")
        self.user.refresh_from_db()
        self.assertEqual((self.user.full_name, self.user.phone), ("Ram Bahadur", "9800000000"))
        event = AuthEvent.objects.filter(subject=self.user, event_type="account_updated").latest("created_at")
        self.assertTrue(event.success)
        self.assertEqual(event.actor_id, self.user.id)

    def test_admin_can_edit_their_own_profile(self) -> None:
        admin = make("adm-self", AuthorityType.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(admin)}")
        resp = self.client.patch(self.url, {"display_name": "Counter 1"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        admin.refresh_from_db()
        self.assertEqual(admin.display_name, "Counter 1")

    def test_email_change_without_password_is_refused_and_logged(self) -> None:
        resp = self.client.patch(self.url, {"email": "new@example.com"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)
        self.assertIn("current_password", resp.data["error"]["details"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "old@example.com")
        # The failed attempt survives the error (the service is deliberately not atomic).
        self.assertTrue(
            AuthEvent.objects.filter(subject=self.user, event_type="account_updated", success=False).exists()
        )

    def test_email_change_with_wrong_password_is_refused(self) -> None:
        resp = self.client.patch(
            self.url, {"email": "new@example.com", "current_password": "wrong-password"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.PASSWORD_INCORRECT)

    def test_email_change_with_correct_password_succeeds(self) -> None:
        # Since ROADMAP.md §17 Phase 2 a new address waits as pending until its
        # owner opens the verification link; the current one is not replaced.
        resp = self.client.patch(self.url, {"email": "New@Example.com", "current_password": STRONG_PW}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)
        self.assertEqual(resp.data["data"]["email"], "old@example.com")
        self.assertEqual(resp.data["data"]["pending_email"], "new@example.com")
        self.assertFalse(resp.data["data"]["email_verified"])

    def test_resending_the_same_email_needs_no_password(self) -> None:
        resp = self.client.patch(self.url, {"email": "old@example.com", "display_name": "Same"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_username_and_authority_cannot_be_changed(self) -> None:
        resp = self.client.patch(self.url, {"username": "hijack", "authority_type": "admin"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.authority_type), ("root-self", AuthorityType.SUPERADMIN))

    def test_invalid_email_is_a_validation_error(self) -> None:
        resp = self.client.patch(self.url, {"email": "not-an-email", "current_password": STRONG_PW}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("email", resp.data["error"]["details"])

    def test_anonymous_is_401(self) -> None:
        self.client.credentials()
        resp = self.client.patch(self.url, {"display_name": "x"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(resp.data["success"])


class TestAccountListQueryCount(APITestCase):
    """The MFA fields must not cost per-row device queries (2026-08-17 audit, P2)."""

    def setUp(self) -> None:
        self.superadmin = make("root-qc", AuthorityType.SUPERADMIN)
        self.url = reverse("v1:auth:user-list")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")

    def _populate(self, count: int, offset: int = 0) -> None:
        for index in range(count):
            user = make(f"adm-qc-{offset + index}", AuthorityType.ADMIN)
            # Every second account has a confirmed device, so both values of
            # the annotated flag are exercised on the same page.
            if index % 2:
                TOTPDevice.objects.create(user=user, name="default", confirmed=True)

    def test_query_count_does_not_grow_with_the_number_of_accounts(self) -> None:
        self._populate(2)
        with CaptureQueriesContext(connection) as small:
            first = self.client.get(self.url, {"page_size": 100})

        self._populate(6, offset=2)
        with CaptureQueriesContext(connection) as large:
            second = self.client.get(self.url, {"page_size": 100})

        self.assertEqual(len(first.data["data"]), 2)
        self.assertEqual(len(second.data["data"]), 8)
        self.assertTrue(any(row["mfa_enabled"] for row in second.data["data"]))
        self.assertTrue(any(not row["mfa_enabled"] for row in second.data["data"]))
        self.assertEqual(len(large.captured_queries), len(small.captured_queries))


def _standalone_queries(captured: CaptureQueriesContext, table: str) -> list[str]:
    """Queries that read ``table`` on their own, not as a subquery of another read.

    The authenticator's session query carries the MFA flag as an ``EXISTS``
    subquery on the device table; that one is free. A query *starting* on the
    table is a separate round trip.
    """
    prefixes = (f'SELECT "{table}".', f'SELECT 1 AS "a" FROM "{table}"')
    return [q["sql"] for q in captured.captured_queries if q["sql"].startswith(prefixes)]


class TestCurrentUserShapeQueryCount(APITestCase):
    """Regression (2026-09-27): the `User` read shape re-queried what was already loaded.

    `CurrentUserSerializer` asked `has_confirmed_mfa` twice (once for
    `mfa_enabled`, again through `mfa_enrollment_required`) and lazily loaded
    `security_state`: three extra queries on `me/` and on `login/`, although the
    authenticator (and the login service) already held both answers.
    """

    def setUp(self) -> None:
        self.root = make("root-me", AuthorityType.SUPERADMIN)  # enrolled: has a confirmed device

    def test_me_reads_no_device_or_security_state_row_of_its_own(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.root)}")
        with CaptureQueriesContext(connection) as captured:
            resp = self.client.get(reverse("v1:auth:me"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            (resp.data["data"]["mfa_enabled"], resp.data["data"]["mfa_enrollment_required"]), (True, False)
        )
        self.assertEqual(resp.data["data"]["must_change_password"], False)
        self.assertEqual(_standalone_queries(captured, "otp_totp_totpdevice"), [])
        self.assertEqual(_standalone_queries(captured, "authenticate_usersecuritystate"), [])

    def test_login_asks_about_the_authenticator_once(self) -> None:
        unenrolled = services.create_account(
            username="root-new",
            password=STRONG_PW,
            authority_type=AuthorityType.SUPERADMIN,
            provisioned_via="admin_created",
            must_change_password=False,
            display_name="R",
        )
        with CaptureQueriesContext(connection) as captured:
            resp = self.client.post(
                reverse("v1:auth:login"),
                {"username": unenrolled.username, "password": STRONG_PW, "device_id": "d1"},
                format="json",
            )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)
        self.assertTrue(resp.data["data"]["mfa_enrollment_required"])
        self.assertEqual(resp.data["data"]["user"]["mfa_enabled"], False)
        self.assertEqual(resp.data["data"]["user"]["mfa_enrollment_required"], True)
        self.assertEqual(len(_standalone_queries(captured, "otp_totp_totpdevice")), 1)
        self.assertEqual(len(_standalone_queries(captured, "authenticate_usersecuritystate")), 1)


class TestOwnSessions(APITestCase):
    def setUp(self) -> None:
        self.user = make("storeadmin", AuthorityType.ADMIN)
        self.session, _ = services.issue_session(user=self.user, device_id="current")
        self.access = services.build_access_token(self.user, self.session, must_change_password=False)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access}")

    def test_list_own_sessions(self) -> None:
        services.issue_session(user=self.user, device_id="other")
        resp = self.client.get(reverse("v1:auth:session-list"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data["data"]), 2)

    def test_list_leaves_out_expired_sessions(self) -> None:
        """Regression (2026-09-27): an expired session is still ``is_active``
        until something revokes it, and the list showed it as signed in."""
        past = timezone.now() - timedelta(minutes=1)
        idle, _ = services.issue_session(user=self.user, device_id="idle")
        absolute, _ = services.issue_session(user=self.user, device_id="absolute")
        AuthSession.objects.filter(pk=idle.pk).update(idle_expires_at=past)
        AuthSession.objects.filter(pk=absolute.pk).update(expires_at=past)
        resp = self.client.get(reverse("v1:auth:session-list"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual([row["id"] for row in resp.data["data"]], [str(self.session.id)])

    def test_superadmin_session_list_leaves_out_expired_sessions(self) -> None:
        root = make("root", AuthorityType.SUPERADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(root)}")
        stale, _ = services.issue_session(user=self.user, device_id="stale")
        AuthSession.objects.filter(pk=stale.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        resp = self.client.get(reverse("v1:auth:user-session-list", args=[self.user.id]))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual([row["id"] for row in resp.data["data"]], [str(self.session.id)])

    def test_revoke_others_keeps_current(self) -> None:
        services.issue_session(user=self.user, device_id="other")
        resp = self.client.post(reverse("v1:auth:session-revoke"), {"others_only": True}, format="json")
        self.assertEqual(resp.data["data"]["revoked"], 1)
        self.session.refresh_from_db()
        self.assertTrue(self.session.is_active)  # current survived

    def _revoke(self, body: dict):
        with override_settings(AUTH_REFRESH_COOKIE_ENABLED=True):
            return self.client.post(reverse("v1:auth:session-revoke"), body, format="json")

    def _cookie_cleared(self, resp) -> bool:
        cookie = resp.cookies.get("microworld_refresh")
        return cookie is not None and str(cookie["max-age"]) == "0"

    def test_revoking_other_sessions_keeps_the_refresh_cookie(self) -> None:
        """Regression (2026-09-27): the view cleared the refresh cookie on every
        revoke, so ``others_only`` left the surviving device unable to refresh."""
        services.issue_session(user=self.user, device_id="other")
        resp = self._revoke({"others_only": True})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(self._cookie_cleared(resp))

    def test_revoking_one_other_session_keeps_the_refresh_cookie(self) -> None:
        other, _ = services.issue_session(user=self.user, device_id="other")
        resp = self._revoke({"session_id": str(other.id)})
        self.assertEqual(resp.data["data"]["revoked"], 1)
        self.assertFalse(self._cookie_cleared(resp))

    def test_revoking_the_current_session_clears_the_refresh_cookie(self) -> None:
        resp = self._revoke({"session_id": str(self.session.id)})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(self._cookie_cleared(resp))

    def test_revoking_all_sessions_clears_the_refresh_cookie(self) -> None:
        services.issue_session(user=self.user, device_id="other")
        resp = self._revoke({})
        self.assertEqual(resp.data["data"]["revoked"], 2)
        self.assertTrue(self._cookie_cleared(resp))

    def test_self_revocation_is_audited(self) -> None:
        """Regression (2026-09-27): the admin variant wrote ``session_revoked``;
        the self-service one wrote nothing."""
        services.issue_session(user=self.user, device_id="other")
        self._revoke({"others_only": True})
        event = AuthEvent.objects.get(event_type=AuthEventType.SESSION_REVOKED)
        self.assertEqual((event.actor, event.subject, event.success), (self.user, self.user, True))
        self.assertEqual(event.reason, "self_revoked")
        self.assertEqual(event.metadata, {"count": 1, "scope": "others"})

    def test_revoke_foreign_session_404(self) -> None:
        other_user = make("someone", AuthorityType.ADMIN)
        foreign, _ = services.issue_session(user=other_user, device_id="x")
        resp = self.client.post(reverse("v1:auth:session-revoke"), {"session_id": str(foreign.id)}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.SESSION_NOT_FOUND)
