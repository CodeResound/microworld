"""Core Policy Engine endpoint declarations for the promotions app (§35)."""

from typing import Any

_CATEGORY = {"category_key": "promotions", "category_display_name": "Promotions"}
_STOREFRONT = {"category_key": "storefront", "category_display_name": "Public Storefront"}

_REASON = (
    "First registration of the promotions app (ROADMAP.md §20, Phase 1; storefront request PRO-1): "
    "campaigns with hand-picked deal prices per concepts/promotions.txt, approved by the owner on "
    "2026-12-08. New endpoints, no prior consumers, no compatibility impact (§22)."
)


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
    change_reason: str = _REASON,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "promotions",
        "app_display_name": "Promotions",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"promotions.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"promotions.views.{view}",
        "risk_level": risk_level,
        "version": "1.0.0",
        "is_internal": False,
        "change_summary": f"Initial registration: {display_name}.",
        "change_reason": change_reason,
        **category,
    }
    if requires:
        entry["dependencies"] = [
            {
                "target_permission_key": requires,
                "direction": "forward",
                "dependency_type": "requires",
                "enforcement_mode": "strict",
                "reason": f"Meaningful only for a caller who can already use {requires}.",
            }
        ]
    else:
        entry["is_dependency_root"] = True
        entry["dependencies"] = []
    return entry


_CAMPAIGNS = "/api/v1/promotions/admin/campaigns/"
_CAMPAIGN = "/api/v1/promotions/admin/campaigns/<pk>/"
_ITEMS = "/api/v1/promotions/admin/campaigns/<pk>/items/"
_ITEM = "/api/v1/promotions/admin/campaigns/<pk>/items/<item_pk>/"

POLICY_ENDPOINTS: list[dict[str, Any]] = [
    _entry(
        model_key="campaign",
        model_display_name="Campaign",
        endpoint_key="admin-campaign-list",
        action="list",
        operation_type="list",
        display_name="List Campaigns",
        description="Every campaign with its derived state and item count, newest start first; ?state=, ?q= (staff).",
        http_method="GET",
        route_pattern=_CAMPAIGNS,
        view="CampaignAdminView",
        risk_level="low",
        category=_CATEGORY,
    ),
    _entry(
        model_key="campaign",
        model_display_name="Campaign",
        endpoint_key="admin-campaign-create",
        action="create",
        operation_type="create",
        display_name="Create Campaign",
        description=(
            "Create a time-boxed sale (name, unique ASCII code, headline, window in Nepal time, at most 90 days). "
            "Created with no variants; audited."
        ),
        http_method="POST",
        route_pattern=_CAMPAIGNS,
        view="CampaignAdminView",
        risk_level="medium",
        category=_CATEGORY,
        requires="promotions.campaign.list",
    ),
    _entry(
        model_key="campaign",
        model_display_name="Campaign",
        endpoint_key="admin-campaign-read",
        action="read",
        operation_type="read",
        display_name="Read Campaign",
        description="One campaign with its derived state and item count (staff).",
        http_method="GET",
        route_pattern=_CAMPAIGN,
        view="CampaignAdminDetailView",
        risk_level="low",
        category=_CATEGORY,
        requires="promotions.campaign.list",
    ),
    _entry(
        model_key="campaign",
        model_display_name="Campaign",
        endpoint_key="admin-campaign-update",
        action="update",
        operation_type="update",
        display_name="Update Campaign",
        description=(
            "Partial update, including publishing and the window, which decide what shoppers are charged. "
            "Publishing or moving a published window re-checks overlaps; the code freezes once published. Audited."
        ),
        http_method="PATCH",
        route_pattern=_CAMPAIGN,
        view="CampaignAdminDetailView",
        risk_level="high",
        category=_CATEGORY,
        requires="promotions.campaign.read",
    ),
    _entry(
        model_key="campaign",
        model_display_name="Campaign",
        endpoint_key="admin-campaign-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Campaign",
        description="Delete a campaign that was never published, with its items; refused (409) once published. Audited.",
        http_method="DELETE",
        route_pattern=_CAMPAIGN,
        view="CampaignAdminDetailView",
        risk_level="medium",
        category=_CATEGORY,
        requires="promotions.campaign.read",
    ),
    _entry(
        model_key="campaign_item",
        model_display_name="Campaign Item",
        endpoint_key="admin-campaign-item-list",
        action="list",
        operation_type="list",
        display_name="List Campaign Variants",
        description="A campaign's variants with regular and deal prices, in the order added (staff).",
        http_method="GET",
        route_pattern=_ITEMS,
        view="CampaignItemAdminView",
        risk_level="low",
        category=_CATEGORY,
        requires="promotions.campaign.read",
    ),
    _entry(
        model_key="campaign_item",
        model_display_name="Campaign Item",
        endpoint_key="admin-campaign-item-create",
        action="create",
        operation_type="create",
        display_name="Add Variant to Campaign",
        description=(
            "Add an active variant at a deal price below its regular price. Refused when the variant is already in "
            "another published campaign over overlapping dates. Sets what shoppers pay while live; audited."
        ),
        http_method="POST",
        route_pattern=_ITEMS,
        view="CampaignItemAdminView",
        risk_level="high",
        category=_CATEGORY,
        requires="promotions.campaign_item.list",
    ),
    _entry(
        model_key="campaign_item",
        model_display_name="Campaign Item",
        endpoint_key="admin-campaign-item-update",
        action="update",
        operation_type="update",
        display_name="Change Deal Price",
        description="Change a campaign variant's deal price (still below the regular price); audited.",
        http_method="PATCH",
        route_pattern=_ITEM,
        view="CampaignItemAdminDetailView",
        risk_level="high",
        category=_CATEGORY,
        requires="promotions.campaign_item.list",
    ),
    _entry(
        model_key="campaign_item",
        model_display_name="Campaign Item",
        endpoint_key="admin-campaign-item-delete",
        action="delete",
        operation_type="delete",
        display_name="Remove Variant from Campaign",
        description="Remove a variant from a campaign; it returns to its regular price at once if live. Audited.",
        http_method="DELETE",
        route_pattern=_ITEM,
        view="CampaignItemAdminDetailView",
        risk_level="medium",
        category=_CATEGORY,
        requires="promotions.campaign_item.list",
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-campaign-list",
        action="campaigns",
        operation_type="list",
        display_name="Live Campaigns",
        description=(
            "PUBLIC. The live campaigns with at least one storefront-visible product: name, code, headline, "
            "start, end (with BS) and product count, soonest-ending first."
        ),
        http_method="GET",
        route_pattern="/api/v1/promotions/public/campaigns/",
        view="LiveCampaignListPublicView",
        risk_level="low",
        category=_STOREFRONT,
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-campaign-products",
        action="campaign_products",
        operation_type="list",
        display_name="Live Campaign Products",
        description=(
            "PUBLIC. A live campaign's storefront-visible products as inventory ProductCards (each with its deal), "
            "paginated, in the order added. 404 unless the campaign is live."
        ),
        http_method="GET",
        route_pattern="/api/v1/promotions/public/campaigns/<code>/products/",
        view="LiveCampaignProductsPublicView",
        risk_level="low",
        category=_STOREFRONT,
    ),
]

_COUPON_REASON = (
    "Promotions Phase 2 (ROADMAP.md §20; storefront request PRO-2): coupons per concepts/promotions.txt pricing "
    "rules 3-8, approved by the owner on 2026-12-08 (a coupon skips deal-priced lines; reports count revenue net "
    "of coupons). New endpoints, no prior consumers, no compatibility impact (§22)."
)
_COUPONS = "/api/v1/promotions/admin/coupons/"
_COUPON = "/api/v1/promotions/admin/coupons/<pk>/"

POLICY_ENDPOINTS += [
    _entry(
        model_key="coupon",
        model_display_name="Coupon",
        endpoint_key="admin-coupon-list",
        action="list",
        operation_type="list",
        display_name="List Coupons",
        description="Every coupon with its derived state, net uses and discount given, newest first; ?state=, ?q= (staff).",
        http_method="GET",
        route_pattern=_COUPONS,
        view="CouponAdminView",
        risk_level="low",
        category=_CATEGORY,
        change_reason=_COUPON_REASON,
    ),
    _entry(
        model_key="coupon",
        model_display_name="Coupon",
        endpoint_key="admin-coupon-create",
        action="create",
        operation_type="create",
        display_name="Create Coupon",
        description=(
            "Create a checkout code: percentage (with an optional rupee cap) or fixed amount, optional minimum "
            "spend, window and total limit, a per-customer limit. Once published, shoppers can take money off "
            "with it. Audited."
        ),
        http_method="POST",
        route_pattern=_COUPONS,
        view="CouponAdminView",
        risk_level="high",
        category=_CATEGORY,
        requires="promotions.coupon.list",
        change_reason=_COUPON_REASON,
    ),
    _entry(
        model_key="coupon",
        model_display_name="Coupon",
        endpoint_key="admin-coupon-read",
        action="read",
        operation_type="read",
        display_name="Read Coupon",
        description="One coupon with its derived state, net uses and discount given (staff).",
        http_method="GET",
        route_pattern=_COUPON,
        view="CouponAdminDetailView",
        risk_level="low",
        category=_CATEGORY,
        requires="promotions.coupon.list",
        change_reason=_COUPON_REASON,
    ),
    _entry(
        model_key="coupon",
        model_display_name="Coupon",
        endpoint_key="admin-coupon-update",
        action="update",
        operation_type="update",
        display_name="Update Coupon",
        description=(
            "Partial update, including publishing, the value and the limits, which decide what shoppers are "
            "charged; carts re-evaluate on their next read. The code freezes once published. Audited."
        ),
        http_method="PATCH",
        route_pattern=_COUPON,
        view="CouponAdminDetailView",
        risk_level="high",
        category=_CATEGORY,
        requires="promotions.coupon.read",
        change_reason=_COUPON_REASON,
    ),
    _entry(
        model_key="coupon",
        model_display_name="Coupon",
        endpoint_key="admin-coupon-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Coupon",
        description="Delete a coupon that was never used; refused (409) once it has a redemption. Audited.",
        http_method="DELETE",
        route_pattern=_COUPON,
        view="CouponAdminDetailView",
        risk_level="medium",
        category=_CATEGORY,
        requires="promotions.coupon.read",
        change_reason=_COUPON_REASON,
    ),
    _entry(
        model_key="coupon_redemption",
        model_display_name="Coupon Redemption",
        endpoint_key="admin-coupon-redemptions",
        action="list",
        operation_type="list",
        display_name="List Coupon Redemptions",
        description=(
            "A coupon's append-only use ledger, newest first: each redemption and reversal with the customer, "
            "the order and the amount (staff)."
        ),
        http_method="GET",
        route_pattern="/api/v1/promotions/admin/coupons/<pk>/redemptions/",
        view="CouponRedemptionAdminView",
        risk_level="medium",
        category=_CATEGORY,
        requires="promotions.coupon.read",
        change_reason=_COUPON_REASON,
    ),
]

_MEDIA_REASON = (
    "Campaign description and image (owner request 2026-12-12): the storefront's promotion surfaces need a "
    "picture and a longer text. Additive: two optional fields on writes and two new response fields; one new "
    "public image stream (§22)."
)
POLICY_ENDPOINTS += [
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="campaign-image",
        action="campaign_image",
        operation_type="read",
        display_name="Campaign Image",
        description=(
            "PUBLIC while the campaign is live; a staff token may preview it otherwise. Streams the campaign's "
            "image (versioned URL in image_url, cacheable for a day)."
        ),
        http_method="GET",
        route_pattern="/api/v1/promotions/campaigns/<pk>/image/",
        view="CampaignImageFileView",
        risk_level="low",
        category=_STOREFRONT,
        change_reason=_MEDIA_REASON,
    ),
]
_MEDIA_REVISIONS: dict[str, tuple[str, str]] = {
    "promotions.campaign.list": ("1.1.0", "Each row carries description and image_url."),
    "promotions.campaign.read": ("1.1.0", "Carries description and image_url."),
    "promotions.campaign.create": (
        "1.1.0",
        "Accepts description (plain text, up to 2000 characters) and image (JPEG, PNG or WEBP up to 5 MB, as "
        "multipart/form-data); answers with description and image_url.",
    ),
    "promotions.campaign.update": (
        "1.1.0",
        "Accepts description and image; image null clears it. A replaced or cleared file is deleted after commit.",
    ),
    "promotions.storefront.campaigns": ("1.1.0", "Each live campaign carries description and image_url."),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _MEDIA_REVISIONS:
        _version, _summary = _MEDIA_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_MEDIA_REASON)
