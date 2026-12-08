"""Shared access checks used by more than one app (§2).

The project's interim §9 pattern is an `is_authenticated` + `is_staff` check,
declared on each staff view as the `IsStaff` permission class (customer
self-service views declare `IsCustomer`). Since the `staff` authority tier was removed on
2026-08-18, `is_staff` is true for every account, so that check now means only
"a signed-in staff-surface user" and cannot express the one distinction the
store does need: a small set of actions reserved to the owner.

`require_superadmin` is that distinction, and deliberately nothing more. It is
not a permission engine — there are no roles, no grants, and no per-key
resolution. It is one authority comparison applied to a short, enumerated list
of endpoints, each of which also declares `requires_superadmin` in its app's
`registry.py` so the restriction is discoverable from the exported registry and
OpenAPI without reading source.

The declaration and the enforcement are two separate things that must agree, and
nothing about writing them makes them agree. `core/policy_engine/tests/
test_superadmin_enforcement.py` is what holds them together: it reads every
endpoint the registry marks `requires_superadmin` and asserts an admin is
actually refused by the live URL. A declaration with no gate fails there.
"""

from __future__ import annotations

from typing import Any

from authenticate.constants import AuthorityType
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.permissions import BasePermission


class IsStaff(BasePermission):
    """The interim §9.3 gate as a DRF permission class: a signed-in staff user.

    It replaced a ``_require_staff(request)`` helper copied into nine apps and
    called by hand as the first line of every staff handler (ROADMAP.md §4
    item 4). Declared once on the view, it cannot be forgotten by one method.
    It raises rather than returning False, so the 401/403 split and the
    messages stay exactly what the inline check produced: anonymous → 401
    ``AUTHENTICATION_REQUIRED``, signed in but not staff → 403
    ``PERMISSION_DENIED`` with ``message``.
    """

    message = "Staff access required."

    def has_permission(self, request: Any, view: Any) -> bool:
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            raise NotAuthenticated("Authentication required.")
        if not user.is_staff:
            raise PermissionDenied(self.message)
        return True


class IsCustomer(BasePermission):
    """The customer self-service gate: the request carries a customer session.

    Customers are told apart by the ``is_customer`` marker their model sets,
    so this module needs nothing from the customers app (§2). Anything else —
    no token, or a staff user — is 401 ``AUTHENTICATION_REQUIRED``, as the
    per-handler ``_require_customer`` it replaced answered.
    """

    def has_permission(self, request: Any, view: Any) -> bool:
        if getattr(getattr(request, "user", None), "is_customer", False) is not True:
            raise NotAuthenticated("Customer authentication required.")
        return True


def require_superadmin(request: Any) -> None:
    """Refuse anyone who is not the superadmin authority.

    Raises `NotAuthenticated` (401) for an anonymous caller and `PermissionDenied`
    (403) for a signed-in one, matching the ordering every other gate in the
    project uses — an anonymous caller is told to authenticate, not told they are
    forbidden, so the two failures stay distinguishable to a client.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if getattr(user, "authority_type", None) != AuthorityType.SUPERADMIN:
        raise PermissionDenied("Superadmin access required.")
