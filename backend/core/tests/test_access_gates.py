"""Every routed API view declares its access gate (ROADMAP.md §4 item 4).

Staff views declare ``IsStaff`` and customer self-service views ``IsCustomer``
(``core/permissions.py``). Before 2026-12-08 each handler called a copied
``_require_staff`` / ``_require_customer`` helper by hand as its first line, so
a handler that forgot the line was silently public and no test failed. This
test is that missing failure: a view open to anonymous callers (``AllowAny``),
or gated only by ``IsAuthenticated``, must be named below, with the reason it
is so. Adding a public endpoint means adding it here on purpose.
"""

from __future__ import annotations

from types import SimpleNamespace

from django.test import SimpleTestCase
from django.urls import URLResolver, get_resolver
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated

from core.permissions import IsCustomer, IsStaff

# Documented public (CLAUDE.md §9.1): sign-in, recovery and emailed-link
# endpoints, the storefront's catalogue reads, media streams and the
# unsubscribe link. Each is listed as public in its app's docs/API.md.
PUBLIC_VIEWS = {
    "authenticate.views.EmailRevertView",
    "authenticate.views.EmailVerifyView",
    "authenticate.views.LoginView",
    "authenticate.views.PasswordResetConfirmView",
    "authenticate.views.PasswordResetRequestView",
    "authenticate.views.RefreshView",
    "company.views.CompanyMediaView",
    "company.views.CompanyPublicView",
    "content.views.BlogCoverFileView",
    "content.views.BlogListPublicView",
    "content.views.BlogPostPublicView",
    "content.views.CollectionImageFileView",
    "content.views.CollectionListPublicView",
    "content.views.CollectionPublicView",
    "content.views.FaqPublicView",
    "content.views.HeroPublicView",
    "content.views.HomeSectionsPublicView",
    "content.views.PageListPublicView",
    "content.views.PagePublicView",
    "customers.views.EmailRevertView",
    "customers.views.LoginResendView",
    "customers.views.LoginVerifyView",
    "customers.views.LoginView",
    "customers.views.PasswordResetConfirmView",
    "customers.views.PasswordResetView",
    "customers.views.ProductReviewsPublicView",
    "customers.views.RefreshView",
    "customers.views.RegisterView",
    "customers.views.VerifyEmailView",
    "inventory.views.BrandDetailPublicView",
    "inventory.views.BrandListPublicView",
    "inventory.views.BrandLogoFileView",
    "inventory.views.CategoryImageFileView",
    "inventory.views.ProductDetailPublicView",
    "inventory.views.ProductImageFileView",
    "inventory.views.ProductListPublicView",
    "inventory.views.ProductViewBeaconView",
    "inventory.views.SearchAutocompleteView",
    "inventory.views.StorefrontNavView",
    "notifications.views.UnsubscribeView",
    "orders.views.BestsellersPublicView",
    "promotions.views.CampaignImageFileView",
    "promotions.views.LiveCampaignListPublicView",
    "promotions.views.LiveCampaignProductsPublicView",
}

# Signed-in staff acting on their own account, and the superadmin-only surface,
# whose handlers call core.permissions.require_superadmin (held to the registry
# by core/policy_engine/tests/test_superadmin_enforcement.py).
SIGNED_IN_VIEWS = {
    "authenticate.views.AccountBlockView",
    "authenticate.views.AccountDetailView",
    "authenticate.views.AccountEventsView",
    "authenticate.views.AccountListCreateView",
    "authenticate.views.AccountResetMfaView",
    "authenticate.views.AccountResetPasswordView",
    "authenticate.views.AccountRestoreView",
    "authenticate.views.AccountSessionListView",
    "authenticate.views.AccountSessionRevokeView",
    "authenticate.views.BackupCodesView",
    "authenticate.views.CurrentUserView",
    "authenticate.views.EmailVerifyResendView",
    "authenticate.views.LogoutView",
    "authenticate.views.MfaDisableView",
    "authenticate.views.MfaEnrollView",
    "authenticate.views.MfaVerifyView",
    "authenticate.views.OwnSessionListView",
    "authenticate.views.OwnSessionRevokeView",
    "authenticate.views.PasswordChangeView",
    "notifications.views.TestEmailView",
}


def _api_views() -> dict[str, type]:
    views: dict[str, type] = {}

    def walk(resolver: URLResolver, prefix: str) -> None:
        for pattern in resolver.url_patterns:
            route = prefix + str(pattern.pattern)
            if isinstance(pattern, URLResolver):
                walk(pattern, route)
                continue
            cls = getattr(pattern.callback, "view_class", None) or getattr(pattern.callback, "cls", None)
            if cls is not None and route.startswith("api/v1/"):
                views[f"{cls.__module__}.{cls.__qualname__}"] = cls

    walk(get_resolver(), "")
    return views


class EveryViewDeclaresItsGateTests(SimpleTestCase):
    def test_each_view_is_staff_customer_or_listed(self) -> None:
        undeclared = []
        for name, cls in _api_views().items():
            permissions = list(getattr(cls, "permission_classes", []))
            if any(issubclass(p, (IsStaff, IsCustomer)) for p in permissions):
                continue
            if permissions == [AllowAny] and name in PUBLIC_VIEWS:
                continue
            if permissions == [IsAuthenticated] and name in SIGNED_IN_VIEWS:
                continue
            undeclared.append(f"{name} {[p.__name__ for p in permissions]}")
        self.assertEqual(undeclared, [], "views without a declared gate")

    def test_the_lists_name_only_routed_views(self) -> None:
        routed = set(_api_views())
        self.assertEqual((PUBLIC_VIEWS | SIGNED_IN_VIEWS) - routed, set())


class GateBehaviourTests(SimpleTestCase):
    """The classes keep the inline checks' 401/403 split and messages."""

    @staticmethod
    def _request(user: object) -> SimpleNamespace:
        return SimpleNamespace(user=user)

    def test_staff_gate(self) -> None:
        anonymous = SimpleNamespace(is_authenticated=False, is_staff=False)
        customer = SimpleNamespace(is_authenticated=True, is_staff=False, is_customer=True)
        staff = SimpleNamespace(is_authenticated=True, is_staff=True)
        with self.assertRaisesMessage(NotAuthenticated, "Authentication required."):
            IsStaff().has_permission(self._request(anonymous), None)
        with self.assertRaisesMessage(PermissionDenied, "Staff access required."):
            IsStaff().has_permission(self._request(customer), None)
        self.assertTrue(IsStaff().has_permission(self._request(staff), None))

    def test_customer_gate(self) -> None:
        staff = SimpleNamespace(is_authenticated=True, is_staff=True)
        customer = SimpleNamespace(is_authenticated=True, is_staff=False, is_customer=True)
        for user in (SimpleNamespace(is_authenticated=False), staff):
            with self.assertRaisesMessage(NotAuthenticated, "Customer authentication required."):
                IsCustomer().has_permission(self._request(user), None)
        self.assertTrue(IsCustomer().has_permission(self._request(customer), None))
