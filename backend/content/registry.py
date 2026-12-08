"""Core Policy Engine endpoint declarations for the content app (§35)."""

from typing import Any

_CATEGORY = {"category_key": "content", "category_display_name": "Content"}
_STOREFRONT = {"category_key": "storefront", "category_display_name": "Public Storefront"}

_REASON = (
    "First registration of the content app (ROADMAP.md §20, Phase 3; storefront request CON-2): policy "
    "pages per concepts/content.txt, approved by the owner on 2026-12-08. New endpoints, no prior "
    "consumers, no compatibility impact (§22)."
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
        "app_key": "content",
        "app_display_name": "Content",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"content.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"content.views.{view}",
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


_PAGES = "/api/v1/content/admin/pages/"
_PAGE = "/api/v1/content/admin/pages/<pk>/"
_PAGE_FIELDS = {"model_key": "page", "model_display_name": "Page", "category": _CATEGORY}
_PUBLIC = {"model_key": "storefront", "model_display_name": "Storefront", "category": _STOREFRONT}

POLICY_ENDPOINTS: list[dict[str, Any]] = [
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-list",
        action="list",
        operation_type="list",
        display_name="List Pages",
        description="Every page, published or not, by title, without its body; ?q= matches title or slug (staff).",
        http_method="GET",
        route_pattern=_PAGES,
        view="PageAdminView",
        risk_level="low",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-create",
        action="create",
        operation_type="create",
        display_name="Create Page",
        description=(
            "Create a policy page: slug, title, Markdown body (HTML tags and unsafe link schemes refused), "
            "SEO title and description, published flag. Published, it is public at once (staff)."
        ),
        http_method="POST",
        route_pattern=_PAGES,
        view="PageAdminView",
        risk_level="medium",
        requires="content.page.list",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-read",
        action="read",
        operation_type="read",
        display_name="Read Page",
        description="One page with its body, published or not: the editor and its preview (staff).",
        http_method="GET",
        route_pattern=_PAGE,
        view="PageAdminDetailView",
        risk_level="low",
        requires="content.page.list",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-update",
        action="update",
        operation_type="update",
        display_name="Update Page",
        description=(
            "Partial update, including publishing and unpublishing. A title or body change moves the "
            "page's public last-updated date (staff)."
        ),
        http_method="PATCH",
        route_pattern=_PAGE,
        view="PageAdminDetailView",
        risk_level="medium",
        requires="content.page.read",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Page",
        description="Delete a page; a published one disappears from the storefront at once (staff).",
        http_method="DELETE",
        route_pattern=_PAGE,
        view="PageAdminDetailView",
        risk_level="medium",
        requires="content.page.read",
    ),
    _entry(
        **_PUBLIC,
        endpoint_key="public-page-list",
        action="pages",
        operation_type="list",
        display_name="Published Pages",
        description="PUBLIC. The published pages' slugs and titles, by title, unpaginated: the storefront footer.",
        http_method="GET",
        route_pattern="/api/v1/content/public/pages/",
        view="PageListPublicView",
        risk_level="low",
    ),
    _entry(
        **_PUBLIC,
        endpoint_key="public-page-read",
        action="page",
        operation_type="read",
        display_name="Published Page",
        description=(
            "PUBLIC. One published page by slug: title, Markdown body, SEO fields and last-updated date (with "
            "BS). 404 unless published."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/public/pages/<slug>/",
        view="PagePublicView",
        risk_level="low",
    ),
]
