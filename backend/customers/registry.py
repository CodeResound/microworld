"""Core Policy Engine endpoint declarations for the customers app (§35).

Run ``python manage.py sync_policy_registry`` after editing, then
``python manage.py validate_policy_engine``. Entries are built through the
``_entry`` helper — every endpoint still yields one complete declaration dict.
"""

from typing import Any

_ACCOUNT = {"category_key": "customer_account", "category_display_name": "Customer Account"}
_SHOPPING = {"category_key": "customer_shopping", "category_display_name": "Customer Shopping"}
_OVERSIGHT = {"category_key": "customer_oversight", "category_display_name": "Customer Oversight"}
_STOREFRONT = {"category_key": "storefront", "category_display_name": "Public Storefront"}


def _entry(
    *,
    model_key: str,
    model_display_name: str,
    endpoint_key: str,
    action: str,
    operation_type: str,
    display_name: str,
    description: str,
    http_method: str,
    route_pattern: str,
    view: str,
    risk_level: str,
    category: dict[str, str],
    requires: str | None = None,
    is_dependency_root: bool = False,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "customers",
        "app_display_name": "Customers",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"customers.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"customers.views.{view}",
        "risk_level": risk_level,
        "version": "1.0.0",
        "is_internal": False,
        "change_summary": "Initial registration (customers rebuild).",
        "change_reason": (
            "First registration of the rebuilt customers app per concepts/customers.txt; "
            "no prior consumers, no compatibility impact (§22)."
        ),
        **category,
    }
    if is_dependency_root or not requires:
        entry["is_dependency_root"] = True
        entry["dependencies"] = []
    else:
        entry["dependencies"] = [
            {
                "target_permission_key": requires,
                "direction": "forward",
                "dependency_type": "requires",
                "enforcement_mode": "strict",
                "reason": f"Meaningful only for a caller who can already use {requires}.",
            }
        ]
    return entry


POLICY_ENDPOINTS: list[dict[str, Any]] = [
    # ------------------------------------------------------------ public account
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="register",
        action="register",
        operation_type="create",
        display_name="Register Customer",
        description="PUBLIC. Self-service account creation (email + password); throttled 10/hour/IP.",
        http_method="POST",
        route_pattern="/api/v1/customers/register/",
        view="RegisterView",
        risk_level="medium",
        category=_ACCOUNT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="login",
        action="login",
        operation_type="create",
        display_name="Customer Login",
        description="PUBLIC. Email + password + device_id; lockout after 5 failures; throttled 20/min/IP.",
        http_method="POST",
        route_pattern="/api/v1/customers/login/",
        view="LoginView",
        risk_level="high",
        category=_ACCOUNT,
        requires="customers.customer.register",
    ),
    _entry(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="refresh",
        action="refresh",
        operation_type="custom",
        display_name="Refresh Customer Session",
        description="PUBLIC. Rotates the opaque refresh token; reuse revokes the session family.",
        http_method="POST",
        route_pattern="/api/v1/customers/refresh/",
        view="RefreshView",
        risk_level="high",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    _entry(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="logout",
        action="logout",
        operation_type="custom",
        display_name="Customer Logout",
        description="Revokes the calling customer's current session server-side.",
        http_method="POST",
        route_pattern="/api/v1/customers/logout/",
        view="LogoutView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    # ------------------------------------------------------------ self-service
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="me-read",
        action="me",
        operation_type="read",
        display_name="My Profile",
        description="The calling customer's own profile and consents.",
        http_method="GET",
        route_pattern="/api/v1/customers/me/",
        view="MeView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="me-update",
        action="update_me",
        operation_type="update",
        display_name="Update My Profile",
        description="Profile + consent updates; every consent change is logged (provable opt-in).",
        http_method="PATCH",
        route_pattern="/api/v1/customers/me/",
        view="MeView",
        risk_level="medium",
        category=_ACCOUNT,
        requires="customers.customer.me",
    ),
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="password-change",
        action="change_password",
        operation_type="custom",
        display_name="Change My Password",
        description="Requires the current password; revokes every session on success.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/password/",
        view="PasswordChangeView",
        risk_level="high",
        category=_ACCOUNT,
        requires="customers.customer.me",
    ),
    _entry(
        model_key="address",
        model_display_name="Address",
        endpoint_key="address-list",
        action="list",
        operation_type="list",
        display_name="My Addresses",
        description="The calling customer's address book (ownership-scoped).",
        http_method="GET",
        route_pattern="/api/v1/customers/me/addresses/",
        view="AddressView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    _entry(
        model_key="address",
        model_display_name="Address",
        endpoint_key="address-create",
        action="create",
        operation_type="create",
        display_name="Add Address",
        description="Adds an address (max 10); the first becomes both defaults.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/addresses/",
        view="AddressView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.address.list",
    ),
    _entry(
        model_key="address",
        model_display_name="Address",
        endpoint_key="address-update",
        action="update",
        operation_type="update",
        display_name="Update Address",
        description="Edits an own address; default flags move atomically.",
        http_method="PATCH",
        route_pattern="/api/v1/customers/me/addresses/<pk>/",
        view="AddressDetailView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.address.list",
    ),
    _entry(
        model_key="address",
        model_display_name="Address",
        endpoint_key="address-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Address",
        description="Removes an own address (orders keep snapshots, not references).",
        http_method="DELETE",
        route_pattern="/api/v1/customers/me/addresses/<pk>/",
        view="AddressDetailView",
        risk_level="medium",
        category=_ACCOUNT,
        requires="customers.address.list",
    ),
    _entry(
        model_key="wishlist_item",
        model_display_name="Wishlist Item",
        endpoint_key="wishlist-list",
        action="list",
        operation_type="list",
        display_name="My Wishlist",
        description="The calling customer's wishlist with product cards.",
        http_method="GET",
        route_pattern="/api/v1/customers/me/wishlist/",
        view="WishlistView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.session.login",
    ),
    _entry(
        model_key="wishlist_item",
        model_display_name="Wishlist Item",
        endpoint_key="wishlist-add",
        action="create",
        operation_type="create",
        display_name="Add to Wishlist",
        description="Bookmarks a published product; duplicates rejected; logged to activity.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/wishlist/",
        view="WishlistView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.wishlist_item.list",
    ),
    _entry(
        model_key="wishlist_item",
        model_display_name="Wishlist Item",
        endpoint_key="wishlist-remove",
        action="delete",
        operation_type="delete",
        display_name="Remove from Wishlist",
        description="Removes an own wishlist row; logged to activity.",
        http_method="DELETE",
        route_pattern="/api/v1/customers/me/wishlist/<pk>/",
        view="WishlistDetailView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.wishlist_item.list",
    ),
    _entry(
        model_key="review",
        model_display_name="Review",
        endpoint_key="my-reviews",
        action="list_own",
        operation_type="list",
        display_name="My Reviews",
        description="The calling customer's reviews with moderation status.",
        http_method="GET",
        route_pattern="/api/v1/customers/me/reviews/",
        view="MyReviewsView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.session.login",
    ),
    _entry(
        model_key="review",
        model_display_name="Review",
        endpoint_key="review-create",
        action="create",
        operation_type="create",
        display_name="Submit Review",
        description="One review per product per customer; enters the moderation queue as pending.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/reviews/",
        view="MyReviewsView",
        risk_level="medium",
        category=_SHOPPING,
        requires="customers.review.list_own",
    ),
    _entry(
        model_key="review",
        model_display_name="Review",
        endpoint_key="review-update",
        action="update",
        operation_type="update",
        display_name="Edit My Review",
        description="Edits an own review; resets it to pending for re-moderation.",
        http_method="PATCH",
        route_pattern="/api/v1/customers/me/reviews/<pk>/",
        view="MyReviewDetailView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.review.list_own",
    ),
    _entry(
        model_key="review",
        model_display_name="Review",
        endpoint_key="review-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete My Review",
        description="Hard-deletes an own review (frees the one-per-product slot).",
        http_method="DELETE",
        route_pattern="/api/v1/customers/me/reviews/<pk>/",
        view="MyReviewDetailView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.review.list_own",
    ),
    _entry(
        model_key="activity_event",
        model_display_name="Activity Event",
        endpoint_key="activity-track",
        action="track",
        operation_type="create",
        display_name="Track Activity",
        description="Client-reported product_viewed / product_searched events; throttled 120/min.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/activity/",
        view="ActivityTrackView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.session.login",
    ),
    _entry(
        model_key="activity_event",
        model_display_name="Activity Event",
        endpoint_key="recently-viewed",
        action="recently_viewed",
        operation_type="list",
        display_name="Recently Viewed",
        description="The calling customer's last distinct viewed products (max 20).",
        http_method="GET",
        route_pattern="/api/v1/customers/me/recently-viewed/",
        view="RecentlyViewedView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.activity_event.track",
    ),
    # ------------------------------------------------------------ public reviews
    _entry(
        model_key="review",
        model_display_name="Review",
        endpoint_key="public-reviews",
        action="list_public",
        operation_type="list",
        display_name="Product Reviews (Public)",
        description="PUBLIC. Published reviews of one product (?product=), paginated; rating aggregate in meta.",
        http_method="GET",
        route_pattern="/api/v1/customers/public/reviews/",
        view="ProductReviewsPublicView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
    ),
    # ------------------------------------------------------------ admin oversight
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="admin-list",
        action="list",
        operation_type="list",
        display_name="List Customers (Admin)",
        description="Paginated, searchable (name/email/phone) customer directory; ?status= filter.",
        http_method="GET",
        route_pattern="/api/v1/customers/admin/",
        view="CustomerAdminListView",
        risk_level="medium",
        category=_OVERSIGHT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="admin-detail",
        action="read",
        operation_type="read",
        display_name="View Customer (Admin)",
        description="One customer's profile, consents, and address book.",
        http_method="GET",
        route_pattern="/api/v1/customers/admin/<pk>/",
        view="CustomerAdminDetailView",
        risk_level="medium",
        category=_OVERSIGHT,
        requires="customers.customer.list",
    ),
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="admin-block",
        action="block",
        operation_type="custom",
        display_name="Block Customer",
        description="Blocks the account with a reason, revokes all sessions; audited.",
        http_method="POST",
        route_pattern="/api/v1/customers/admin/<pk>/block/",
        view="CustomerBlockView",
        risk_level="high",
        category=_OVERSIGHT,
        requires="customers.customer.read",
    ),
    _entry(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="admin-restore",
        action="restore",
        operation_type="custom",
        display_name="Restore Customer",
        description="Reverses a block and clears the lockout state; audited.",
        http_method="POST",
        route_pattern="/api/v1/customers/admin/<pk>/restore/",
        view="CustomerRestoreView",
        risk_level="high",
        category=_OVERSIGHT,
        requires="customers.customer.read",
    ),
    _entry(
        model_key="activity_event",
        model_display_name="Activity Event",
        endpoint_key="admin-activity",
        action="list",
        operation_type="list",
        display_name="Customer Activity (Admin)",
        description="One customer's full activity timeline, paginated, newest first.",
        http_method="GET",
        route_pattern="/api/v1/customers/admin/<pk>/activity/",
        view="CustomerActivityAdminView",
        risk_level="medium",
        category=_OVERSIGHT,
        requires="customers.customer.read",
    ),
    _entry(
        model_key="review",
        model_display_name="Review",
        endpoint_key="moderation-queue",
        action="moderation_queue",
        operation_type="list",
        display_name="Review Moderation Queue",
        description="Reviews by status (?status=, default pending), oldest first, paginated.",
        http_method="GET",
        route_pattern="/api/v1/customers/admin/reviews/",
        view="ReviewModerationQueueView",
        risk_level="low",
        category=_OVERSIGHT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="review",
        model_display_name="Review",
        endpoint_key="review-moderate",
        action="moderate",
        operation_type="custom",
        display_name="Moderate Review",
        description="Approves (publishes) or rejects a pending review, with a note; audited.",
        http_method="POST",
        route_pattern="/api/v1/customers/admin/reviews/<pk>/moderate/",
        view="ReviewModerateView",
        risk_level="medium",
        category=_OVERSIGHT,
        requires="customers.review.moderation_queue",
    ),
]


# --- Email security (ROADMAP.md §17, Phase 3) --------------------------------
_P3_REASON = (
    "Email and recovery track Phase 3 (ROADMAP.md §17; concepts/customers.txt, revision "
    "2026-09-26): non-revealing registration, email verification before checkout, login codes on "
    "untrusted devices, password reset, confirmed email change, and account deletion. "
    "Owner-approved (§28 items 4 and 9)."
)


def _p3(**fields: Any) -> dict[str, Any]:
    entry = _entry(**fields)
    entry["change_summary"] = f"Initial registration of {fields['display_name'].lower()}."
    entry["change_reason"] = _P3_REASON
    return entry


POLICY_ENDPOINTS += [
    _p3(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="login-verify",
        action="verify_code",
        operation_type="custom",
        display_name="Confirm Login Code",
        description="PUBLIC. Finish a login with its emailed 6-digit code; optionally trust the device for 90 days.",
        http_method="POST",
        route_pattern="/api/v1/customers/login/verify/",
        view="LoginVerifyView",
        risk_level="high",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    _p3(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="login-resend",
        action="resend_code",
        operation_type="custom",
        display_name="Resend Login Code",
        description="PUBLIC. Email a fresh code for a live login challenge; the attempt count is kept.",
        http_method="POST",
        route_pattern="/api/v1/customers/login/resend/",
        view="LoginResendView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="verify-email",
        action="verify_email",
        operation_type="custom",
        display_name="Verify Email",
        description="PUBLIC. Confirm an address from its emailed link; a pending address becomes current.",
        http_method="POST",
        route_pattern="/api/v1/customers/verify-email/",
        view="VerifyEmailView",
        risk_level="medium",
        category=_ACCOUNT,
        is_dependency_root=True,
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="verify-email-resend",
        action="resend_verification",
        operation_type="custom",
        display_name="Resend Verification Email",
        description="Send another verification link to the pending or unverified address.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/verify-email/resend/",
        view="VerifyEmailResendView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.customer.me",
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="password-reset",
        action="reset_password_request",
        operation_type="custom",
        display_name="Request Password Reset",
        description="PUBLIC. Always 202; an active account with that email is sent a 30-minute link.",
        http_method="POST",
        route_pattern="/api/v1/customers/password/reset/",
        view="PasswordResetView",
        risk_level="medium",
        category=_ACCOUNT,
        is_dependency_root=True,
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="password-reset-confirm",
        action="reset_password_confirm",
        operation_type="custom",
        display_name="Confirm Password Reset",
        description="PUBLIC. Set a new password from the link; signs out every device and verifies the email.",
        http_method="POST",
        route_pattern="/api/v1/customers/password/reset/confirm/",
        view="PasswordResetConfirmView",
        risk_level="high",
        category=_ACCOUNT,
        requires="customers.customer.reset_password_request",
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="email-revert",
        action="revert_email",
        operation_type="custom",
        display_name="Revert Email Change",
        description=(
            "PUBLIC. 'This wasn't me' from the previous address: restores it, signs out every device "
            "and voids the password so the owner resets it."
        ),
        http_method="POST",
        route_pattern="/api/v1/customers/email/revert/",
        view="EmailRevertView",
        risk_level="high",
        category=_ACCOUNT,
        is_dependency_root=True,
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="email-change",
        action="change_email",
        operation_type="custom",
        display_name="Change My Email",
        description="Propose a new address (current password required); it applies once verified.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/email/",
        view="EmailChangeView",
        risk_level="high",
        category=_ACCOUNT,
        requires="customers.customer.me",
    ),
    _p3(
        model_key="trusted_device",
        model_display_name="Trusted Device",
        endpoint_key="device-list",
        action="list",
        operation_type="list",
        display_name="My Trusted Devices",
        description="Devices that may skip the login code, with when they were last seen.",
        http_method="GET",
        route_pattern="/api/v1/customers/me/devices/",
        view="TrustedDeviceListView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    _p3(
        model_key="trusted_device",
        model_display_name="Trusted Device",
        endpoint_key="device-forget",
        action="delete",
        operation_type="delete",
        display_name="Forget Trusted Device",
        description="Stop trusting one device; its next login asks for a code.",
        http_method="DELETE",
        route_pattern="/api/v1/customers/me/devices/<pk>/",
        view="TrustedDeviceDetailView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.trusted_device.list",
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="otp-setting",
        action="request_otp_setting",
        operation_type="custom",
        display_name="Change Sign-in Code Setting",
        description="Start switching 'always ask for a code'; emails a code to confirm.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/security/otp/",
        view="OtpSettingView",
        risk_level="medium",
        category=_ACCOUNT,
        requires="customers.customer.me",
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="otp-setting-confirm",
        action="confirm_otp_setting",
        operation_type="custom",
        display_name="Confirm Sign-in Code Setting",
        description="Apply the setting change with its emailed code.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/security/otp/confirm/",
        view="OtpSettingConfirmView",
        risk_level="medium",
        category=_ACCOUNT,
        requires="customers.customer.request_otp_setting",
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="delete-account",
        action="request_deletion",
        operation_type="custom",
        display_name="Delete My Account",
        description="Start deleting the account (password); refused while an order is open or money is owed.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/delete/",
        view="DeleteAccountView",
        risk_level="critical",
        category=_ACCOUNT,
        requires="customers.customer.me",
    ),
    _p3(
        model_key="customer",
        model_display_name="Customer",
        endpoint_key="delete-account-confirm",
        action="confirm_deletion",
        operation_type="custom",
        display_name="Confirm Account Deletion",
        description="Anonymize the account with its emailed code; orders and reviews stay, anonymized.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/delete/confirm/",
        view="DeleteAccountConfirmView",
        risk_level="critical",
        category=_ACCOUNT,
        requires="customers.customer.request_deletion",
    ),
    _p3(
        model_key="wishlist_item",
        model_display_name="Wishlist Item",
        endpoint_key="admin-wishlist",
        action="list_admin",
        operation_type="list",
        display_name="Customer Wishlist (staff)",
        description="One customer's wishlist, for staff.",
        http_method="GET",
        route_pattern="/api/v1/customers/admin/<pk>/wishlist/",
        view="CustomerWishlistAdminView",
        risk_level="low",
        category=_OVERSIGHT,
        requires="customers.customer.read",
    ),
]

# Existing endpoints whose behavior or response changed in Phase 3.
_P3_REVISIONS: dict[str, str] = {
    "customers.customer.register": (
        "Contract change: always 202 with empty data, whether or not the address has an account "
        "(was 201 with the profile, or 400 CUSTOMERS_EMAIL_TAKEN). A new account is sent a "
        "verification link; an existing one a 'you already have an account' email."
    ),
    "customers.session.login": (
        "An untrusted device, or an account set to always ask, is sent a code and answered "
        "401 CUSTOMERS_OTP_REQUIRED with details.challenge_id. In staging/production the refresh "
        "token is a cookie, not in the body; trust_token (development) accepted."
    ),
    "customers.session.refresh": (
        "Staging/production read the refresh cookie and require an allowed Origin "
        "(CUSTOMERS_ORIGIN_NOT_ALLOWED, 403); a session older than a password change is refused."
    ),
    "customers.session.logout": "Clears the refresh cookie; checks Origin in staging/production.",
    "customers.customer.me": "Adds email_verified, pending_email and always_require_otp. Additive.",
    "customers.customer.update_me": "Consent changes record the IP and consent wording version.",
    "customers.customer.change_password": "Also forgets trusted devices, kills links and codes, and emails a notice.",
    "customers.activity_event.recently_viewed": "Only products still published are listed.",
    "customers.review.list_public": "Reviews of a product that is no longer published are not shown.",
    "customers.customer.list": "Rows gain email_verified and deleted_at. Additive.",
    "customers.customer.read": "Adds email_verified and deleted_at. Additive.",
    "customers.customer.block": "Refuses a deleted account (CUSTOMERS_CUSTOMER_DELETED); kills links and devices.",
    "customers.customer.restore": "Refuses a deleted account (CUSTOMERS_CUSTOMER_DELETED).",
}
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] in _P3_REVISIONS:
        _entry_dict.update(
            version="1.1.0",
            change_summary=_P3_REVISIONS[_entry_dict["permission_key"]],
            change_reason=_P3_REASON,
        )

# Phase 7 of the email and recovery track (ROADMAP.md §17): documented gaps closed.
_P7_REASON = (
    "Email and recovery track Phase 7 (ROADMAP.md §17): documented gaps closed. Additive; "
    "no field removed or renamed, no error code changed (§22)."
)
_P7_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.review.list_public": (
        "1.2.0",
        "Successful responses carry Cache-Control: public, max-age=60.",
    ),
}
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] in _P7_REVISIONS:
        _version, _summary = _P7_REVISIONS[_entry_dict["permission_key"]]
        _entry_dict.update(version=_version, change_summary=_summary, change_reason=_P7_REASON)

# Storefront requests Phase 1 (ROADMAP.md §18): contract fixes the storefront reported.
_SF1_REASON = "Storefront requests Phase 1 (ROADMAP.md §18): the public review list refused a customer token with 401, and the wishlist and recently-viewed reads showed products the storefront no longer lists. Relaxes auth and narrows results; no field removed or renamed (§22)."
_SF1_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.review.list_public": (
        "1.3.0",
        "A bearer token sent to this public route is ignored instead of refused with 401.",
    ),
    "customers.wishlist_item.list": (
        "1.1.0",
        "Hides items whose product is no longer on the storefront (unpublished, or under an inactive brand or category); they are kept and reappear if it returns. The staff read still lists every item.",
    ),
    "customers.activity_event.recently_viewed": (
        "1.2.0",
        "Shows only products under an active brand and an active category.",
    ),
}
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] in _SF1_REVISIONS:
        _version, _summary = _SF1_REVISIONS[_entry_dict["permission_key"]]
        _entry_dict.update(version=_version, change_summary=_summary, change_reason=_SF1_REASON)

# Storefront requests Phase 2 (ROADMAP.md §18): the rating copy and richer cards.
_SF2_REASON = (
    "Storefront requests Phase 2 (ROADMAP.md §18, requests 2.1–2.3): product cards gained fields, and "
    "inventory now keeps a copy of each product's published-review summary that this app writes. Additive."
)
_SF2_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.wishlist_item.list": (
        "1.2.0",
        "Embedded ProductCard gains default_variant, price_min, price_max, rating_average and rating_count (additive).",
    ),
    "customers.wishlist_item.list_admin": (
        "1.1.0",
        "Embedded ProductCard gains default_variant, price_min, price_max, rating_average and rating_count (additive).",
    ),
    "customers.activity_event.recently_viewed": (
        "1.3.0",
        "Embedded ProductCard gains default_variant, price_min, price_max, rating_average and rating_count (additive).",
    ),
    "customers.review.list_public": (
        "1.4.0",
        "meta.rating.average rounds halves up to one place, the same rule as the product card's rating_average.",
    ),
    "customers.review.update": (
        "1.1.0",
        "Updates the product's rating copy in inventory (the edited review leaves the published set).",
    ),
    "customers.review.delete": ("1.1.0", "Updates the product's rating copy in inventory."),
    "customers.review.moderate": ("1.1.0", "Updates the product's rating copy in inventory."),
}
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] in _SF2_REVISIONS:
        _version, _summary = _SF2_REVISIONS[_entry_dict["permission_key"]]
        _entry_dict.update(version=_version, change_summary=_summary, change_reason=_SF2_REASON)

# Storefront requests Phase 5 (ROADMAP.md §18): account sessions, review
# filters and verified buyers, the wishlist per variant, the lock's end time.
_SF5_REASON = (
    "Storefront requests Phase 5 (ROADMAP.md §18, requests 1.2, 1.6, 6.1–6.6): a shopper could not see or end "
    "their sessions, learn when a lock ends, sort or filter reviews, tell buyers from others, look up one "
    "product in their reviews or wishlist, or save a variant. Additive (§22)."
)


def _sf5(**fields: Any) -> dict[str, Any]:
    entry = _entry(**fields)
    entry["change_summary"] = f"Initial registration of {fields['display_name'].lower()}."
    entry["change_reason"] = _SF5_REASON
    return entry


POLICY_ENDPOINTS += [
    _sf5(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="session-list",
        action="list",
        operation_type="list",
        display_name="My Sessions",
        description="Where the caller is signed in: device name, sign-in and last-use times, which one is this one.",
        http_method="GET",
        route_pattern="/api/v1/customers/me/sessions/",
        view="SessionListView",
        risk_level="low",
        category=_ACCOUNT,
        requires="customers.session.login",
    ),
    _sf5(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="session-sign-out",
        action="sign_out",
        operation_type="delete",
        display_name="Sign Out a Session",
        description="Ends one of the caller's sessions (any device, this one included).",
        http_method="DELETE",
        route_pattern="/api/v1/customers/me/sessions/<pk>/",
        view="SessionDetailView",
        risk_level="medium",
        category=_ACCOUNT,
        requires="customers.session.list",
    ),
    _sf5(
        model_key="session",
        model_display_name="Customer Session",
        endpoint_key="session-revoke-others",
        action="sign_out_others",
        operation_type="custom",
        display_name="Sign Out Everywhere Else",
        description="Ends every session of the caller except the one making the request.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/sessions/revoke-others/",
        view="SessionRevokeOthersView",
        risk_level="medium",
        category=_ACCOUNT,
        requires="customers.session.list",
    ),
]

_SF5_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.session.login": (
        "1.2.0",
        "CUSTOMERS_ACCOUNT_LOCKED carries error.details.locked_until (when the lock ends).",
    ),
    "customers.session.verify_code": (
        "1.1.0",
        "CUSTOMERS_ACCOUNT_LOCKED carries error.details.locked_until (when the lock ends).",
    ),
    "customers.review.list_public": (
        "1.5.0",
        "?ordering=newest|highest|lowest and ?rating=1-5; each review carries is_verified_purchase (a delivered "
        'order holds the product); meta.rating carries breakdown {"5": n … "1": n}.',
    ),
    "customers.review.list_own": ("1.1.0", "?product=<uuid> narrows to one product."),
    "customers.wishlist_item.list": ("1.3.0", "?product=<uuid> narrows to one product; each item carries variant."),
    "customers.wishlist_item.list_admin": ("1.2.0", "Each item carries variant."),
    "customers.wishlist_item.create": (
        "1.1.0",
        "Optional variant (a variant of the product, on sale): saved as its own entry "
        "(CUSTOMERS_WISHLIST_VARIANT_INVALID otherwise).",
    ),
}
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] in _SF5_REVISIONS:
        _version, _summary = _SF5_REVISIONS[_entry_dict["permission_key"]]
        _entry_dict.update(version=_version, change_summary=_summary, change_reason=_SF5_REASON)

# Storefront requests Phase 6 (ROADMAP.md §18): back-in-stock alerts.
_SF6_REASON = (
    "Storefront requests Phase 6 (ROADMAP.md §18, request 6.7): an out-of-stock variant offered nothing but "
    '"out of stock". Additive; new endpoints only (§22).'
)


def _sf6(**fields: Any) -> dict[str, Any]:
    entry = _entry(**fields)
    entry["change_summary"] = f"Initial registration of {fields['display_name'].lower()}."
    entry["change_reason"] = _SF6_REASON
    return entry


POLICY_ENDPOINTS += [
    _sf6(
        model_key="stock_alert",
        model_display_name="Stock Alert",
        endpoint_key="stock-alert-list",
        action="list",
        operation_type="list",
        display_name="My Stock Alerts",
        description="The caller's back-in-stock alerts, pending and notified.",
        http_method="GET",
        route_pattern="/api/v1/customers/me/stock-alerts/",
        view="StockAlertListView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.session.login",
    ),
    _sf6(
        model_key="stock_alert",
        model_display_name="Stock Alert",
        endpoint_key="stock-alert-create",
        action="create",
        operation_type="create",
        display_name="Ask for a Stock Alert",
        description="Asks to be emailed once when an out-of-stock variant is back; needs a verified email.",
        http_method="POST",
        route_pattern="/api/v1/customers/me/stock-alerts/",
        view="StockAlertListView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.stock_alert.list",
    ),
    _sf6(
        model_key="stock_alert",
        model_display_name="Stock Alert",
        endpoint_key="stock-alert-delete",
        action="delete",
        operation_type="delete",
        display_name="Remove a Stock Alert",
        description="Cancels a pending alert or clears a notified one.",
        http_method="DELETE",
        route_pattern="/api/v1/customers/me/stock-alerts/<pk>/",
        view="StockAlertDetailView",
        risk_level="low",
        category=_SHOPPING,
        requires="customers.stock_alert.list",
    ),
]
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] == "customers.customer.confirm_deletion":
        _entry_dict.update(
            version="1.1.0",
            change_summary="Also deletes the account's back-in-stock alerts.",
            change_reason=_SF6_REASON,
        )

# Security and correctness hardening (2026-09-27 audit, Batch A).
_HARDEN_REASON = "Security and correctness hardening (2026-09-27 audit, Batch A): fixes defects found by a code audit; no response shape, route or error-code change except where stated (§22: new input bounds replace 500s with the documented 400)."
_HARDEN_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.session.refresh": (
        "1.1.1",
        "The 7-day absolute session limit counts from sign-in; a refresh no longer restarts it.",
    ),
    "customers.wishlist_item.create": (
        "1.1.1",
        "A concurrent duplicate save answers CUSTOMERS_WISHLIST_DUPLICATE instead of a 500.",
    ),
    "customers.review.create": (
        "1.0.1",
        "A concurrent duplicate review answers CUSTOMERS_REVIEW_DUPLICATE instead of a 500.",
    ),
    "customers.customer.reset_password_request": (
        "1.0.1",
        "A non-object body answers 400 VALIDATION_ERROR instead of a 500.",
    ),
    "customers.wishlist_item.list": (
        "1.3.1",
        "Products under an inactive department are hidden, like the storefront (inventory's visibility rule).",
    ),
    "customers.activity_event.recently_viewed": (
        "1.3.1",
        "Products under an inactive department are hidden, like the storefront (inventory's visibility rule).",
    ),
}
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] in _HARDEN_REVISIONS:
        _version, _summary = _HARDEN_REVISIONS[_entry_dict["permission_key"]]
        _entry_dict.update(version=_version, change_summary=_summary, change_reason=_HARDEN_REASON)

# Auth hardening (2026-09-27 audit, Batch B).
_AUTH_HARDEN_REASON = "Auth hardening (2026-09-27 audit, Batch B; owner-approved): shopper login enumeration closed, code resends capped, password re-checks throttled."
_AUTH_HARDEN_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.session.login": (
        "1.2.1",
        "An email with no account locks after the same failures, with the same 429 CUSTOMERS_ACCOUNT_LOCKED and the same work, so neither the answer nor its timing tells whether the address has an account.",
    ),
    "customers.session.resend_code": (
        "1.1.0",
        "At most 3 resends per code, each counted against the 5 codes an hour; beyond either, 429 CUSTOMERS_OTP_RATE_LIMITED.",
    ),
    "customers.customer.change_password": ("1.1.1", "Per-customer customer_password_check throttle (10/hour)."),
    "customers.customer.change_email": (
        "1.0.1",
        "Per-customer customer_password_check and customer_email_change (5/hour) throttles.",
    ),
    "customers.customer.request_deletion": ("1.0.1", "Per-customer customer_password_check throttle."),
}
for _entry_dict in POLICY_ENDPOINTS:
    if _entry_dict["permission_key"] in _AUTH_HARDEN_REVISIONS:
        _version, _summary = _AUTH_HARDEN_REVISIONS[_entry_dict["permission_key"]]
        _entry_dict.update(version=_version, change_summary=_summary, change_reason=_AUTH_HARDEN_REASON)

# Remaining 2026-09-27 audit fixes.
_AUDIT_REST_REASON = "Remaining 2026-09-27 audit fixes (owner-approved, incl. owner decisions: 7-day return window, required expected_total, refund cap, revert-link lifetime). Globally, recorded once here: malformed bodies answer MALFORMED_REQUEST, unsupported media UNSUPPORTED_MEDIA_TYPE, unacceptable Accept NOT_ACCEPTABLE (were the undocumented code ERROR); ?fiscal_year= must name consecutive years. Pre-release, taken in place on /api/v1/."
_AUDIT_REST_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.review.moderate": (
        "2.0.0",
        "Requires expected_updated_at (the review's updated_at as the queue showed it); a review edited since answers 409 CUSTOMERS_REVIEW_CHANGED.",
    ),
    "customers.session.login": (
        "2.0.0",
        "JSON bodies only (form-encoded answers 415 UNSUPPORTED_MEDIA_TYPE); Origin checked in staging/production (403 CUSTOMERS_ORIGIN_NOT_ALLOWED); a racing same-device sign-in may answer 409 CUSTOMERS_SESSION_CONFLICT.",
    ),
    "customers.session.verify_code": (
        "2.0.0",
        "JSON bodies only (415 otherwise); Origin checked in staging/production (403 CUSTOMERS_ORIGIN_NOT_ALLOWED).",
    ),
    "customers.review.moderation_queue": (
        "1.1.0",
        "Rows carry updated_at, echoed as expected_updated_at when moderating.",
    ),
    "customers.session.refresh": (
        "1.2.0",
        "Only a rotated token counts as reuse (REFRESH_REUSED); a logged-out, evicted or expired one is REFRESH_INVALID.",
    ),
    "customers.customer.revert_email": (
        "1.1.0",
        "The revert link lapses once the new address is verified and the password has been changed since.",
    ),
    "customers.wishlist_item.create": (
        "1.1.2",
        "A non-object body answers 400; the storefront visibility rule applies.",
    ),
    "customers.review.create": ("1.0.2", "A non-object body answers 400; the storefront visibility rule applies."),
    "customers.stock_alert.create": (
        "1.0.1",
        "A non-object body answers 400; the storefront visibility rule applies.",
    ),
    "customers.activity_event.track": ("1.0.1", "The storefront visibility rule applies."),
    "customers.customer.restore": ("1.1.1", "reason is validated (at most 255 characters) and normalized."),
    "customers.customer.list": ("1.1.1", "The blocked filter excludes deleted accounts."),
    "customers.customer.update_me": ("1.1.1", "Only the changed fields are written."),
    "customers.address.create": (
        "1.0.1",
        "Concurrent creates respect the address limit and a single default (no 500).",
    ),
    "customers.address.update": ("1.0.1", "Concurrent updates keep a single default (no 500)."),
    "customers.customer.confirm_deletion": (
        "1.1.1",
        "Open obligations are re-checked under the customer row lock checkout also takes.",
    ),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _AUDIT_REST_REVISIONS:
        _version, _summary = _AUDIT_REST_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_AUDIT_REST_REASON)

# Storefront requests, round 2, Phase 1 (ROADMAP.md §19): inventory's ProductCard gained swatches.
_R2_REASON = (
    "Storefront requests round 2, Phase 1 (ROADMAP.md §19, INV-3): inventory's ProductCard gained swatches "
    "[{id, code, value, swatch_hex}]. Every card embedded here carries it. Additive."
)
_R2_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.wishlist_item.list": ("1.4.0", "Each entry's product card carries swatches."),
    "customers.wishlist_item.create": ("1.2.0", "The returned entry's product card carries swatches."),
    "customers.wishlist_item.list_admin": ("1.3.0", "Each entry's product card carries swatches."),
    "customers.activity_event.recently_viewed": ("1.4.0", "Each product card carries swatches."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _R2_REVISIONS:
        _version, _summary = _R2_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_R2_REASON)

# Promotions Phase 1 (ROADMAP.md §20): inventory's ProductCard gained deal.
_PROMO1_REASON = (
    "Promotions Phase 1 (ROADMAP.md §20, PRO-1): inventory's ProductCard gained deal, the live deal on the card's "
    "variant or null. Additive (§22); no change in this app."
)
_PROMO1_REVISIONS: dict[str, tuple[str, str]] = {
    "customers.wishlist_item.list": ("1.5.0", "Each entry's product card carries deal."),
    "customers.wishlist_item.create": ("1.3.0", "The returned entry's product card carries deal."),
    "customers.wishlist_item.list_admin": ("1.4.0", "Each entry's product card carries deal."),
    "customers.activity_event.recently_viewed": ("1.5.0", "Each product card carries deal."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _PROMO1_REVISIONS:
        _version, _summary = _PROMO1_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_PROMO1_REASON)
