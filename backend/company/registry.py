"""Core Policy Engine endpoint declarations for the company app (§35)."""

from typing import Any

_CATEGORY = {"category_key": "store_profile", "category_display_name": "Store Profile"}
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
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "company",
        "app_display_name": "Company",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"company.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"company.views.{view}",
        "risk_level": risk_level,
        "version": "1.0.0",
        "is_internal": False,
        "change_summary": "Initial registration (company rebuild).",
        "change_reason": (
            "First registration of the rebuilt company app per concepts/company.txt; "
            "no prior consumers, no compatibility impact (§22)."
        ),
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


POLICY_ENDPOINTS: list[dict[str, Any]] = [
    _entry(
        model_key="profile",
        model_display_name="Store Profile",
        endpoint_key="public-profile",
        action="read_public",
        operation_type="read",
        display_name="Store Profile (Public)",
        description="PUBLIC. Profile + weekly hours + is_open_now (derived in NPT).",
        http_method="GET",
        route_pattern="/api/v1/company/public/profile/",
        view="CompanyPublicView",
        risk_level="low",
        category=_STOREFRONT,
    ),
    _entry(
        model_key="profile",
        model_display_name="Store Profile",
        endpoint_key="admin-profile-read",
        action="read",
        operation_type="read",
        display_name="Store Profile (Admin)",
        description="Full profile including PAN and media fields (staff).",
        http_method="GET",
        route_pattern="/api/v1/company/admin/profile/",
        view="CompanyAdminView",
        risk_level="low",
        category=_CATEGORY,
    ),
    _entry(
        model_key="profile",
        model_display_name="Store Profile",
        endpoint_key="admin-profile-update",
        action="update",
        operation_type="update",
        display_name="Update Store Profile",
        description="Partial update incl. logo/hero uploads (Pillow-validated); audited.",
        http_method="PATCH",
        route_pattern="/api/v1/company/admin/profile/",
        view="CompanyAdminView",
        risk_level="medium",
        category=_CATEGORY,
        requires="company.profile.read",
    ),
    _entry(
        model_key="business_hour",
        model_display_name="Business Hours",
        endpoint_key="admin-hours-set",
        action="set",
        operation_type="update",
        display_name="Set Business Hours",
        description="Replace the weekly hours wholesale (exactly 7 rows, weekday-validated); audited.",
        http_method="PUT",
        route_pattern="/api/v1/company/admin/hours/",
        view="BusinessHoursAdminView",
        risk_level="medium",
        category=_CATEGORY,
        requires="company.profile.read",
    ),
    _entry(
        model_key="profile",
        model_display_name="Store Profile",
        endpoint_key="media",
        action="media",
        operation_type="custom",
        display_name="Store Media File",
        description="PUBLIC. Streams logo_light / logo_dark / hero_image bytes (cacheable, 1 day).",
        http_method="GET",
        route_pattern="/api/v1/company/media/<field>/",
        view="CompanyMediaView",
        risk_level="low",
        category=_STOREFRONT,
    ),
]

# Phase 7 of the email and recovery track (ROADMAP.md §17): documented gaps closed.
_P7_REASON = (
    "Email and recovery track Phase 7 (ROADMAP.md §17): documented gaps closed. Additive; "
    "no field removed or renamed, no error code changed (§22)."
)
_P7_REVISIONS: dict[str, tuple[str, str]] = {
    "company.profile.read_public": (
        "1.1.0",
        "Successful responses carry Cache-Control: public, max-age=60.",
    ),
    "company.profile.update": (
        "1.1.0",
        "logo_light, logo_dark and hero_image accept null to clear the image; a cleared or replaced file is deleted from storage after commit.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _P7_REVISIONS:
        _version, _summary = _P7_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_P7_REASON)

# Storefront requests Phase 1 (ROADMAP.md §18): contract fixes the storefront reported.
_SF1_REASON = "Storefront requests Phase 1 (ROADMAP.md §18): the public profile refused a customer token with 401 and returned a partial shape before the first save. Relaxes auth; adds fields to the empty response only (§22)."
_SF1_REVISIONS: dict[str, tuple[str, str]] = {
    "company.profile.read_public": (
        "1.2.0",
        'A bearer token sent to this public route is ignored instead of refused with 401. Before the profile is first saved, every documented field is returned with its default (name "Microworld", other text empty, coordinates and media null) instead of only hours and is_open_now; the read never creates the row.',
    ),
    "company.profile.media": (
        "1.1.0",
        "A bearer token sent to this public route is ignored instead of refused with 401.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _SF1_REVISIONS:
        _version, _summary = _SF1_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_SF1_REASON)

# Storefront requests Phase 7 (ROADMAP.md §18): the store's contact fields.
_SF7_REASON = (
    "Storefront requests Phase 7 (ROADMAP.md §18, requests 7.1, 7.3, 7.4): the storefront had no WhatsApp number, "
    "map place link or VAT status, and the owner made the PAN public (§18.1). Additive (§22)."
)
_SF7_REVISIONS: dict[str, tuple[str, str]] = {
    "company.profile.read_public": (
        "1.3.0",
        "Carries whatsapp_number (international form), map_url (https), vat_registered and pan_number; the PAN was admin-only before.",
    ),
    "company.profile.read": ("1.1.0", "Carries whatsapp_number, map_url and vat_registered."),
    "company.profile.update": (
        "1.2.0",
        "Accepts whatsapp_number (+ then 8–15 digits; spaces and dashes are dropped), map_url (https only) and "
        "vat_registered.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _SF7_REVISIONS:
        _version, _summary = _SF7_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_SF7_REASON)

# Remaining 2026-09-27 audit fixes.
_AUDIT_REST_REASON = "Remaining 2026-09-27 audit fixes (owner-approved, incl. owner decisions: 7-day return window, required expected_total, refund cap, revert-link lifetime). Globally, recorded once here: malformed bodies answer MALFORMED_REQUEST, unsupported media UNSUPPORTED_MEDIA_TYPE, unacceptable Accept NOT_ACCEPTABLE (were the undocumented code ERROR); ?fiscal_year= must name consecutive years. Pre-release, taken in place on /api/v1/."
_AUDIT_REST_REVISIONS: dict[str, tuple[str, str]] = {
    "company.profile.update": ("1.2.1", "Row-locked; only the sent fields are written."),
    "company.business_hour.set": ("1.0.1", "Row-locked; concurrent replacements no longer 500."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _AUDIT_REST_REVISIONS:
        _version, _summary = _AUDIT_REST_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_AUDIT_REST_REASON)
