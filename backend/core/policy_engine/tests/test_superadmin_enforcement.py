"""Every endpoint declared `requires_superadmin` must actually refuse an admin.

`requires_superadmin` on a registry declaration is metadata: it makes the
authority model discoverable from the exported registry and OpenAPI, so an admin
portal knows not to render an action its session cannot perform. Enforcement is a
separate thing, written by hand in the view via `core.permissions.
require_superadmin`. Nothing about writing the two makes them agree.

That gap is the exact shape of the failure logged in `.claude/FAILURE.md`:
`validate_policy_engine` checks every routed endpoint is *registered* and
`validate_integration_docs` checks every registered endpoint is *documented*, but
nothing checked that a declared access rule is *enforced*. A declaration with no
gate would read as protection while protecting nothing — worse than no
declaration, because it is believed.

So this test drives the live URL. It reads the registry for every endpoint
flagged `requires_superadmin`, resolves its route, and asserts a real admin token
is refused and a real superadmin token is not. Adding the flag without the gate
fails here; adding the gate without the flag fails the coverage assertion at the
bottom.
"""

from __future__ import annotations

import re
from typing import Any

from authenticate import services as auth_services
from authenticate.constants import AuthorityType
from django.core.management import call_command
from django.test import TestCase
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.test import APIClient

from core.policy_engine.models import PolicyEndpoint

STRONG_PW = "Str0ng-Passphrase-17"

# The owner's superadmin-only set (ROADMAP.md §1.1 and §16.1):
# - the eight structural catalogue deletes. Deleting a product image or unlinking
#   a related product is routine upkeep and deliberately stays with admin; if
#   either appears here, the decision changed without this list being revisited.
# - the eleven account-management endpoints, since an admin manages no one.
# - the notifications test email (ROADMAP.md §17): proving the mail configuration is the owner's job.
# - the database backup trigger and its history (ROADMAP.md §1.1, §21 Phase 7).
EXPECTED_SUPERADMIN_ONLY = {
    "backups.backup_run.create",
    "backups.backup_run.list",
    "backups.backup_run.read",
    "authenticate.user.block",
    "authenticate.user.create",
    "authenticate.user.list",
    "authenticate.user.list_events",
    "authenticate.user.list_sessions",
    "authenticate.user.read",
    "authenticate.user.reset_mfa",
    "authenticate.user.reset_password",
    "authenticate.user.restore",
    "authenticate.user.revoke_sessions",
    "authenticate.user.update",
    "inventory.attribute.delete",
    "inventory.attribute_value.delete",
    "inventory.brand.delete",
    "inventory.category.delete",
    "inventory.department.delete",
    "inventory.product.delete",
    "inventory.product_type.delete",
    "inventory.variant.delete",
    "notifications.outbound_email.send_test",
}

# A syntactically valid UUID that matches nothing. The gate must fire before the
# lookup, so a refused caller gets 403 rather than 404 — being told a record does
# not exist is itself information an unauthorized caller should not receive.
ABSENT_UUID = "00000000-0000-4000-8000-000000000000"

# Any `<name>` path parameter in a registered route_pattern (`<pk>`, `<user_id>`).
_PATH_PARAM = re.compile(r"<[^>]+>")


def _make(username: str, authority: str) -> Any:
    user = auth_services.create_account(
        username=username,
        password=STRONG_PW,
        authority_type=authority,
        provisioned_via="admin_created",
        must_change_password=False,
        display_name="U",
    )
    if authority == AuthorityType.SUPERADMIN:
        # An enrolled owner: the API holds a superadmin with no confirmed
        # authenticator at the MFA enrolment gate (authenticate SECURITY.md §9).
        TOTPDevice.objects.create(user=user, name="default", confirmed=True)
    return user


def _client_for(user: Any) -> APIClient:
    session, _ = auth_services.issue_session(user=user, device_id=f"t-{user.username}")
    token = auth_services.build_access_token(user, session, must_change_password=False)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


class SuperadminOnlyEndpointsAreEnforcedTests(TestCase):
    """Declaration and enforcement are held together here, not by convention."""

    @classmethod
    def setUpTestData(cls) -> None:
        # The registry lives in the database, populated by sync_policy_registry —
        # a test database starts empty. Without this every loop below iterates
        # nothing and passes vacuously, which is precisely the failure mode this
        # file exists to prevent; `_declared` therefore asserts non-emptiness too.
        call_command("sync_policy_registry", verbosity=0)

    def setUp(self) -> None:
        self.admin = _make("enf-admin", AuthorityType.ADMIN)
        self.superadmin = _make("enf-root", AuthorityType.SUPERADMIN)

    def _declared(self) -> list[PolicyEndpoint]:
        declared = list(PolicyEndpoint.objects.filter(requires_superadmin=True).order_by("permission_key"))
        self.assertTrue(declared, "no endpoint declares requires_superadmin — the flag is inert")
        return declared

    def _url_for(self, endpoint: PolicyEndpoint) -> str:
        """Turn a registered `route_pattern` into a callable URL."""
        return _PATH_PARAM.sub(ABSENT_UUID, endpoint.route_pattern)

    def _call(self, client: APIClient, endpoint: PolicyEndpoint) -> Any:
        """Call the endpoint with its registered method and an empty JSON body."""
        method = getattr(client, endpoint.http_method.lower())
        return method(self._url_for(endpoint), {}, format="json")

    def test_the_declared_set_is_exactly_what_was_agreed(self) -> None:
        declared = {endpoint.permission_key for endpoint in self._declared()}
        self.assertEqual(
            declared,
            EXPECTED_SUPERADMIN_ONLY,
            "the superadmin-only endpoint set drifted from the owner's decision "
            "(ROADMAP.md §1.1) — add or remove deliberately, not by accident",
        )

    def test_every_declared_endpoint_refuses_an_admin(self) -> None:
        declared = self._declared()
        client = _client_for(self.admin)
        for endpoint in declared:
            with self.subTest(permission_key=endpoint.permission_key):
                response = self._call(client, endpoint)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                    f"{endpoint.permission_key} declares requires_superadmin but an admin was not "
                    f"refused (got {response.status_code}) — the declaration is not enforced",
                )

    def test_every_declared_endpoint_admits_a_superadmin(self) -> None:
        """The gate must refuse the right tier, not simply refuse everyone.

        A superadmin gets past the authority check. On a record route it reaches
        the lookup, so the answer for the absent record is 404, never 403. A
        collection route (`users/`) has no record to miss, so it only has to not
        be a 403.
        """
        client = _client_for(self.superadmin)
        for endpoint in self._declared():
            with self.subTest(permission_key=endpoint.permission_key):
                response = self._call(client, endpoint)
                self.assertNotEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                    f"{endpoint.permission_key} refuses a superadmin — the gate is over-tight",
                )
                if _PATH_PARAM.search(endpoint.route_pattern):
                    self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_an_anonymous_caller_gets_401_not_403(self) -> None:
        """Unauthenticated and forbidden must stay distinguishable to a client."""
        client = APIClient()
        for endpoint in self._declared():
            with self.subTest(permission_key=endpoint.permission_key):
                response = self._call(client, endpoint)
                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unflagged_deletes_remain_available_to_an_admin(self) -> None:
        """The restriction is narrow on purpose.

        Image delete and related-product unlink are catalogue upkeep. If the gate
        were applied class-wide rather than per-handler these would be swept in,
        and an admin would have to call the owner to remove a bad photo.
        """
        for permission_key in ("inventory.image.delete", "inventory.related_product.delete"):
            endpoint = PolicyEndpoint.objects.get(permission_key=permission_key)
            self.assertFalse(
                endpoint.requires_superadmin,
                f"{permission_key} became superadmin-only; that was not the decision",
            )
            response = _client_for(self.admin).delete(self._url_for(endpoint))
            self.assertEqual(
                response.status_code,
                status.HTTP_404_NOT_FOUND,
                f"an admin was refused {permission_key}, which should be routine upkeep",
            )
