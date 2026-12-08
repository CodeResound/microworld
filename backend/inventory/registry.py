"""Core Policy Engine endpoint declarations for the inventory app (§35).

Run ``python manage.py sync_policy_registry`` after editing, then
``python manage.py validate_policy_engine``. Entries are built through the
``_entry`` helper — every endpoint still yields one complete, explicit
declaration dict in ``POLICY_ENDPOINTS``.
"""

from typing import Any

_CATALOGUE = {"category_key": "catalogue_management", "category_display_name": "Catalogue Management"}
_STOCK = {"category_key": "stock_management", "category_display_name": "Stock Management"}

_ADMIN_PORTAL_READS = (
    "Admin-portal requests 3.1-3.4 (ROADMAP.md §16): reading one record meant fetching a whole list, "
    "and finding a SKU meant a product search plus a detail read per match. Additive read; no "
    "compatibility impact."
)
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
    requires_superadmin: bool = False,
    change_summary: str = "Initial registration (inventory rebuild).",
    change_reason: str = (
        "First registration of the rebuilt inventory app per concepts/inventory.txt; "
        "no prior consumers, no compatibility impact (§22)."
    ),
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "inventory",
        "app_display_name": "Inventory",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"inventory.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"inventory.views.{view}",
        "risk_level": risk_level,
        "version": "1.0.0",
        "is_internal": False,
        "requires_superadmin": requires_superadmin,
        "change_summary": change_summary,
        "change_reason": change_reason,
        **category,
    }
    if is_dependency_root:
        entry["is_dependency_root"] = True
        entry["dependencies"] = []
    elif requires:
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


def _crud(
    *,
    model_key: str,
    model_display_name: str,
    base_route: str,
    view_prefix: str,
    list_desc: str,
    delete_risk: str = "high",
) -> list[dict[str, Any]]:
    """The five uniform admin CRUD registrations for one taxonomy resource."""
    list_key = f"inventory.{model_key}.list"
    return [
        _entry(
            model_key=model_key,
            model_display_name=model_display_name,
            endpoint_key=f"{model_key.replace('_', '-')}-list",
            action="list",
            operation_type="list",
            display_name=f"List {model_display_name}s",
            description=list_desc,
            http_method="GET",
            route_pattern=base_route,
            view=f"{view_prefix}View",
            risk_level="low",
            category=_CATALOGUE,
            is_dependency_root=True,
        ),
        _entry(
            model_key=model_key,
            model_display_name=model_display_name,
            endpoint_key=f"{model_key.replace('_', '-')}-read",
            action="read",
            operation_type="read",
            display_name=f"View {model_display_name}",
            description=f"Retrieve one {model_display_name.lower()} with the same fields as the list (staff).",
            http_method="GET",
            route_pattern=f"{base_route}<pk>/",
            view=f"{view_prefix}DetailView",
            risk_level="low",
            category=_CATALOGUE,
            requires=list_key,
            change_summary=f"Initial registration of the {model_display_name.lower()} detail read.",
            change_reason=_ADMIN_PORTAL_READS,
        ),
        _entry(
            model_key=model_key,
            model_display_name=model_display_name,
            endpoint_key=f"{model_key.replace('_', '-')}-create",
            action="create",
            operation_type="create",
            display_name=f"Create {model_display_name}",
            description=f"Create a {model_display_name.lower()} (staff).",
            http_method="POST",
            route_pattern=base_route,
            view=f"{view_prefix}View",
            risk_level="medium",
            category=_CATALOGUE,
            requires=list_key,
        ),
        _entry(
            model_key=model_key,
            model_display_name=model_display_name,
            endpoint_key=f"{model_key.replace('_', '-')}-update",
            action="update",
            operation_type="update",
            display_name=f"Update {model_display_name}",
            description=f"Update a {model_display_name.lower()} (staff).",
            http_method="PATCH",
            route_pattern=f"{base_route}<pk>/",
            view=f"{view_prefix}DetailView",
            risk_level="medium",
            category=_CATALOGUE,
            requires=list_key,
        ),
        _entry(
            model_key=model_key,
            model_display_name=model_display_name,
            endpoint_key=f"{model_key.replace('_', '-')}-delete",
            action="delete",
            operation_type="delete",
            display_name=f"Delete {model_display_name}",
            description=(
                f"Delete a {model_display_name.lower()} (SUPERADMIN ONLY). "
                "Refused with 409 while referenced (PROTECT)."
            ),
            http_method="DELETE",
            route_pattern=f"{base_route}<pk>/",
            view=f"{view_prefix}DetailView",
            risk_level=delete_risk,
            category=_CATALOGUE,
            requires=list_key,
            requires_superadmin=True,
        ),
    ]


POLICY_ENDPOINTS: list[dict[str, Any]] = [
    # ---------------------------------------------------------------- taxonomy
    *_crud(
        model_key="department",
        model_display_name="Department",
        base_route="/api/v1/inventory/departments/",
        view_prefix="DepartmentAdmin",
        list_desc="List all departments, active and inactive (staff).",
    ),
    *_crud(
        model_key="category",
        model_display_name="Category",
        base_route="/api/v1/inventory/categories/",
        view_prefix="CategoryAdmin",
        list_desc="List the full category tree, active and inactive (staff).",
    ),
    *_crud(
        model_key="brand",
        model_display_name="Brand",
        base_route="/api/v1/inventory/brands/",
        view_prefix="BrandAdmin",
        list_desc="List all brands, active and inactive (staff).",
    ),
    *_crud(
        model_key="product_type",
        model_display_name="Product Type",
        base_route="/api/v1/inventory/product-types/",
        view_prefix="ProductTypeAdmin",
        list_desc="List product types with their attribute sets (staff).",
    ),
    *_crud(
        model_key="attribute",
        model_display_name="Attribute",
        base_route="/api/v1/inventory/attributes/",
        view_prefix="AttributeAdmin",
        list_desc="List attributes, filterable by ?product_type= (staff).",
    ),
    *_crud(
        model_key="attribute_value",
        model_display_name="Attribute Value",
        base_route="/api/v1/inventory/attribute-values/",
        view_prefix="AttributeValueAdmin",
        list_desc="List attribute values, filterable by ?attribute= (staff).",
    ),
    # ---------------------------------------------------------------- products
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-list",
        action="list",
        operation_type="list",
        display_name="List Products (Admin)",
        description="Paginated admin catalogue: all statuses, filters (status/category/brand/q/featured).",
        http_method="GET",
        route_pattern="/api/v1/inventory/products/",
        view="ProductAdminView",
        risk_level="low",
        category=_CATALOGUE,
        is_dependency_root=True,
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-create",
        action="create",
        operation_type="create",
        display_name="Create Product",
        description="Create a draft product in a leaf category (staff).",
        http_method="POST",
        route_pattern="/api/v1/inventory/products/",
        view="ProductAdminView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.list",
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-read",
        action="read",
        operation_type="read",
        display_name="View Product (Admin)",
        description="Full admin product detail: variants, images, specs, attribute links, related.",
        http_method="GET",
        route_pattern="/api/v1/inventory/products/<pk>/",
        view="ProductAdminDetailView",
        risk_level="low",
        category=_CATALOGUE,
        requires="inventory.product.list",
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-update",
        action="update",
        operation_type="update",
        display_name="Update Product",
        description="Update product basics/SEO/tags; category moves are type-guarded (staff).",
        http_method="PATCH",
        route_pattern="/api/v1/inventory/products/<pk>/",
        view="ProductAdminDetailView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Draft Product",
        description=(
            "Hard-delete a never-published draft with no stock history (SUPERADMIN ONLY); anything else archives."
        ),
        http_method="DELETE",
        route_pattern="/api/v1/inventory/products/<pk>/",
        view="ProductAdminDetailView",
        risk_level="high",
        category=_CATALOGUE,
        requires="inventory.product.read",
        requires_superadmin=True,
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-publish",
        action="publish",
        operation_type="custom",
        display_name="Publish Product",
        description="draft/archived → published; requires ≥1 active variant and ≥1 image.",
        http_method="POST",
        route_pattern="/api/v1/inventory/products/<pk>/publish/",
        view="ProductPublishView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-archive",
        action="archive",
        operation_type="custom",
        display_name="Archive Product",
        description="published → archived (leaves the storefront, stays order-referencable).",
        http_method="POST",
        route_pattern="/api/v1/inventory/products/<pk>/archive/",
        view="ProductArchiveView",
        risk_level="high",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-set-specifications",
        action="set_specifications",
        operation_type="custom",
        display_name="Set Product Specifications",
        description="Replace the structured spec sheet wholesale (staff).",
        http_method="PUT",
        route_pattern="/api/v1/inventory/products/<pk>/specifications/",
        view="ProductSpecificationSetView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="product",
        model_display_name="Product",
        endpoint_key="product-set-attributes",
        action="set_attributes",
        operation_type="custom",
        display_name="Set Product Attribute Links",
        description="Replace the product-level (non-variant-axis) attribute values wholesale (staff).",
        http_method="PUT",
        route_pattern="/api/v1/inventory/products/<pk>/attributes/",
        view="ProductAttributeSetView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    # ---------------------------------------------------------------- related links
    _entry(
        model_key="related_product",
        model_display_name="Related Product Link",
        endpoint_key="related-create",
        action="create",
        operation_type="create",
        display_name="Link Related Product",
        description="Create a one-directional cross-sell link (accessory/similar).",
        http_method="POST",
        route_pattern="/api/v1/inventory/products/<pk>/related/",
        view="RelatedProductView",
        risk_level="low",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="related_product",
        model_display_name="Related Product Link",
        endpoint_key="related-delete",
        action="delete",
        operation_type="delete",
        display_name="Unlink Related Product",
        description="Remove a cross-sell link.",
        http_method="DELETE",
        route_pattern="/api/v1/inventory/related/<pk>/",
        view="RelatedProductDetailView",
        risk_level="low",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    # ---------------------------------------------------------------- variants
    _entry(
        model_key="variant",
        model_display_name="Product Variant",
        endpoint_key="variant-create",
        action="create",
        operation_type="create",
        display_name="Create Variant",
        description="Add a SKU-bearing variant (price, coordinates) to a product (staff).",
        http_method="POST",
        route_pattern="/api/v1/inventory/products/<pk>/variants/",
        view="VariantCreateView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="variant",
        model_display_name="Product Variant",
        endpoint_key="variant-list",
        action="list",
        operation_type="list",
        display_name="List Variants",
        description=(
            "Every variant across the catalogue, paginated, with its product id and name. "
            "Filters: q (SKU or product name), active, product_status, on_offer (staff)."
        ),
        http_method="GET",
        route_pattern="/api/v1/inventory/variants/",
        view="VariantListView",
        risk_level="low",
        category=_CATALOGUE,
        is_dependency_root=True,
        change_summary="Initial registration of the catalogue-wide variant list.",
        change_reason=_ADMIN_PORTAL_READS,
    ),
    _entry(
        model_key="variant",
        model_display_name="Product Variant",
        endpoint_key="variant-read",
        action="read",
        operation_type="read",
        display_name="View Variant",
        description="Retrieve one variant with its coordinates, product id and name (staff).",
        http_method="GET",
        route_pattern="/api/v1/inventory/variants/<pk>/",
        view="VariantDetailView",
        risk_level="low",
        category=_CATALOGUE,
        requires="inventory.variant.list",
        change_summary="Initial registration of the variant detail read.",
        change_reason=_ADMIN_PORTAL_READS,
    ),
    _entry(
        model_key="variant",
        model_display_name="Product Variant",
        endpoint_key="variant-update",
        action="update",
        operation_type="update",
        display_name="Update Variant",
        description="Update variant price/coordinates/flags (staff).",
        http_method="PATCH",
        route_pattern="/api/v1/inventory/variants/<pk>/",
        view="VariantDetailView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="variant",
        model_display_name="Product Variant",
        endpoint_key="variant-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Variant",
        description=("Hard-delete a variant with no stock/order history (SUPERADMIN ONLY); otherwise deactivate."),
        http_method="DELETE",
        route_pattern="/api/v1/inventory/variants/<pk>/",
        view="VariantDetailView",
        risk_level="high",
        category=_CATALOGUE,
        requires="inventory.product.read",
        requires_superadmin=True,
    ),
    # ---------------------------------------------------------------- images
    _entry(
        model_key="image",
        model_display_name="Product Image",
        endpoint_key="image-create",
        action="create",
        operation_type="create",
        display_name="Upload Product Image",
        description="Upload a gallery image (content-validated; first becomes primary).",
        http_method="POST",
        route_pattern="/api/v1/inventory/products/<pk>/images/",
        view="ProductImageView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="image",
        model_display_name="Product Image",
        endpoint_key="image-update",
        action="update",
        operation_type="update",
        display_name="Update Product Image",
        description="Update image metadata (alt text, order, primary flag) — the file is immutable.",
        http_method="PATCH",
        route_pattern="/api/v1/inventory/images/<pk>/",
        view="ProductImageDetailView",
        risk_level="low",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    _entry(
        model_key="image",
        model_display_name="Product Image",
        endpoint_key="image-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Product Image",
        description="Delete an image (bytes removed); a published product keeps its last image.",
        http_method="DELETE",
        route_pattern="/api/v1/inventory/images/<pk>/",
        view="ProductImageDetailView",
        risk_level="medium",
        category=_CATALOGUE,
        requires="inventory.product.read",
    ),
    # ---------------------------------------------------------------- stock
    _entry(
        model_key="stock_movement",
        model_display_name="Stock Movement",
        endpoint_key="stock-movement-list",
        action="list",
        operation_type="list",
        display_name="List Stock Movements",
        description="Per-variant append-only ledger, newest first, paginated (staff).",
        http_method="GET",
        route_pattern="/api/v1/inventory/variants/<pk>/stock-movements/",
        view="StockMovementView",
        risk_level="low",
        category=_STOCK,
        is_dependency_root=True,
    ),
    _entry(
        model_key="stock_movement",
        model_display_name="Stock Movement",
        endpoint_key="stock-movement-create",
        action="create",
        operation_type="create",
        display_name="Record Stock Movement",
        description=(
            "Append a ledger row (goods_received/correction/damage/initial); oversell-guarded. "
            "sale/cancellation_return rows are order-driven and rejected here."
        ),
        http_method="POST",
        route_pattern="/api/v1/inventory/variants/<pk>/stock-movements/",
        view="StockMovementView",
        risk_level="high",
        category=_STOCK,
        requires="inventory.stock_movement.list",
    ),
    _entry(
        model_key="variant",
        model_display_name="Product Variant",
        endpoint_key="variant-low-stock",
        action="low_stock",
        operation_type="custom",
        display_name="Low-Stock Variants",
        description="Active published variants at/below their low-stock threshold (staff dashboard).",
        http_method="GET",
        route_pattern="/api/v1/inventory/variants/low-stock/",
        view="LowStockView",
        risk_level="low",
        category=_STOCK,
        is_dependency_root=True,
    ),
    # ---------------------------------------------------------------- public storefront
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-navigation",
        action="navigation",
        operation_type="read",
        display_name="Storefront Navigation",
        description="PUBLIC. Active departments with their active category trees.",
        http_method="GET",
        route_pattern="/api/v1/inventory/public/navigation/",
        view="StorefrontNavView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-brand-list",
        action="brands",
        operation_type="list",
        display_name="Storefront Brands",
        description="PUBLIC. Active brands with logo links.",
        http_method="GET",
        route_pattern="/api/v1/inventory/public/brands/",
        view="BrandListPublicView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-product-list",
        action="browse",
        operation_type="list",
        display_name="Storefront Product Listing",
        description=(
            "PUBLIC. Published products with the full filter set: category tree, brands, price "
            "range, availability, attribute values, search (?q=), ordering, optional facets."
        ),
        http_method="GET",
        route_pattern="/api/v1/inventory/public/products/",
        view="ProductListPublicView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-product-detail",
        action="detail",
        operation_type="read",
        display_name="Storefront Product Detail",
        description="PUBLIC. One published product by slug: variants, gallery, specs, related.",
        http_method="GET",
        route_pattern="/api/v1/inventory/public/products/<slug>/",
        view="ProductDetailPublicView",
        risk_level="low",
        category=_STOREFRONT,
        requires="inventory.storefront.browse",
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-autocomplete",
        action="autocomplete",
        operation_type="custom",
        display_name="Search Autocomplete",
        description="PUBLIC. Bounded (10) name suggestions for the search box; ≥2 characters.",
        http_method="GET",
        route_pattern="/api/v1/inventory/public/search/autocomplete/",
        view="SearchAutocompleteView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="image",
        model_display_name="Product Image",
        endpoint_key="image-file",
        action="file",
        operation_type="custom",
        display_name="Product Image File",
        description="PUBLIC. Streams one published product's image bytes (cacheable, 1 day).",
        http_method="GET",
        route_pattern="/api/v1/inventory/images/<pk>/file/",
        view="ProductImageFileView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="brand",
        model_display_name="Brand",
        endpoint_key="brand-logo",
        action="logo",
        operation_type="custom",
        display_name="Brand Logo File",
        description="PUBLIC. Streams an active brand's logo bytes (cacheable, 1 day).",
        http_method="GET",
        route_pattern="/api/v1/inventory/brands/<pk>/logo/",
        view="BrandLogoFileView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-product-view",
        action="record_view",
        operation_type="custom",
        display_name="Record Product View",
        description=(
            "PUBLIC. Counts one open of a published product's page toward today's (Nepal time) "
            "per-product total. Identity-free: no visitor, session or device is stored."
        ),
        http_method="POST",
        route_pattern="/api/v1/inventory/public/products/<slug>/view/",
        view="ProductViewBeaconView",
        risk_level="low",
        category=_STOREFRONT,
        requires="inventory.storefront.detail",
        change_summary="Initial registration of the anonymous product-view counter.",
        change_reason=(
            "The trading report's product views counted only signed-in shoppers (ROADMAP.md §16.3); "
            "the owner chose an identity-free daily count. Additive; no compatibility impact (§22)."
        ),
    ),
    _entry(
        model_key="storefront",
        model_display_name="Storefront",
        endpoint_key="public-brand-detail",
        action="brand_detail",
        operation_type="read",
        display_name="Storefront Brand",
        description="PUBLIC. One active brand by slug, with its description: the header of a brand's filtered listing.",
        http_method="GET",
        route_pattern="/api/v1/inventory/public/brands/<slug>/",
        view="BrandDetailPublicView",
        risk_level="low",
        category=_STOREFRONT,
        requires="inventory.storefront.brands",
        change_summary="Initial registration of the public brand detail.",
        change_reason=(
            "Storefront requests Phase 2 (ROADMAP.md §18, request 2.12): a filtered listing had only the "
            "brand's name for its header. Additive; no compatibility impact (§22)."
        ),
    ),
    _entry(
        model_key="category",
        model_display_name="Category",
        endpoint_key="category-image",
        action="image",
        operation_type="custom",
        display_name="Category Image File",
        description="PUBLIC. Streams an active category's header image bytes (cacheable, 1 day).",
        http_method="GET",
        route_pattern="/api/v1/inventory/categories/<pk>/image/",
        view="CategoryImageFileView",
        risk_level="low",
        category=_STOREFRONT,
        is_dependency_root=True,
        change_summary="Initial registration of the category image stream.",
        change_reason=(
            "Storefront requests Phase 7 (ROADMAP.md §18, request 2.12): a filtered listing's header had no image. "
            "Additive; no compatibility impact (§22)."
        ),
    ),
]

# Phase 7 of the email and recovery track (ROADMAP.md §17): documented gaps closed.
_P7_REASON = (
    "Email and recovery track Phase 7 (ROADMAP.md §17): documented gaps closed. Additive; "
    "no field removed or renamed, no error code changed (§22)."
)
_P7_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.storefront.navigation": (
        "1.1.0",
        "Successful responses carry Cache-Control: public, max-age=60.",
    ),
    "inventory.storefront.brands": (
        "1.1.0",
        "Successful responses carry Cache-Control: public, max-age=60.",
    ),
    "inventory.storefront.browse": (
        "1.1.0",
        "Numeric attribute ranges ?attr.<code>_min= / ?attr.<code>_max= (inclusive; VALIDATION_ERROR on a non-numeric bound, min > max, an unknown or non-numeric attribute, or more than 10 ranges). Successful responses carry Cache-Control: public, max-age=60.",
    ),
    "inventory.storefront.detail": (
        "1.1.0",
        "Successful responses carry Cache-Control: public, max-age=60.",
    ),
    "inventory.storefront.autocomplete": (
        "1.1.0",
        "Successful responses carry Cache-Control: public, max-age=60.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _P7_REVISIONS:
        _version, _summary = _P7_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_P7_REASON)

# Storefront requests Phase 1 (ROADMAP.md §18): contract fixes the storefront reported.
_SF1_REASON = "Storefront requests Phase 1 (ROADMAP.md §18): public reads refused a customer token with 401, listed products under inactive brands and categories, and promised typo-tolerant search that was a substring match. Relaxes auth and narrows results; no field removed or renamed, no error code changed (§22)."
_SF1_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.storefront.navigation": (
        "1.2.0",
        "A bearer token sent to this public route is ignored instead of refused with 401.",
    ),
    "inventory.storefront.brands": (
        "1.2.0",
        "A bearer token sent to this public route is ignored instead of refused with 401.",
    ),
    "inventory.storefront.browse": (
        "1.2.0",
        "A bearer token sent to this public route is ignored instead of refused with 401. Lists only products under an active brand and an active category. A search whose substring match finds nothing falls back to a typo-tolerant trigram match on product and brand names, ranked by similarity unless ?ordering= is given.",
    ),
    "inventory.storefront.detail": (
        "1.2.0",
        "A bearer token sent to this public route is ignored instead of refused with 401. A product under an inactive brand or category is 404; related products follow the same rule.",
    ),
    "inventory.storefront.autocomplete": (
        "1.2.0",
        "A bearer token sent to this public route is ignored instead of refused with 401. Lists only products under an active brand and an active category. With no substring match, suggests the closest names by trigram similarity.",
    ),
    "inventory.storefront.record_view": (
        "1.1.0",
        "A bearer token sent to this public route is ignored instead of refused with 401. A product under an inactive brand or category is 404.",
    ),
    "inventory.image.file": (
        "1.1.0",
        "A token that is not a valid staff session is ignored instead of refused with 401; a staff session still previews draft and archived products' images.",
    ),
    "inventory.brand.logo": (
        "1.1.0",
        "A token that is not a valid staff session is ignored instead of refused with 401; a staff session still previews inactive brands' logos.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _SF1_REVISIONS:
        _version, _summary = _SF1_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_SF1_REASON)

# Storefront requests Phase 2 (ROADMAP.md §18): product cards and detail.
_SF2_REASON = (
    "Storefront requests Phase 2 (ROADMAP.md §18, requests 2.1, 2.2, 2.3, 2.10, 2.11, 2.12): cards could "
    "not add to cart, showed a price the sort did not use, and had no rating; related products and "
    "autocomplete suggestions could not link or show a picture. Additive except the autocomplete data "
    "shape (owner-approved in place, nothing released; CHANGELOG Changed)."
)
_SF2_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.storefront.navigation": ("1.3.0", "Each category carries its description."),
    "inventory.storefront.brands": ("1.3.0", "Each brand carries its description."),
    "inventory.storefront.browse": (
        "1.3.0",
        "ProductCard gains default_variant, price_min, price_max, rating_average and rating_count (additive).",
    ),
    "inventory.storefront.detail": (
        "1.3.0",
        "ProductCard gains default_variant, price_min, price_max, rating_average and rating_count (additive). Each variant carries is_default. Each related entry is a full ProductCard plus product_id and relation.",
    ),
    "inventory.storefront.autocomplete": (
        "2.0.0",
        "data is an object: products (id, name, slug, category_slug, primary_image, price), categories and brands (name, slug). It was a bare list of product names.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _SF2_REVISIONS:
        _version, _summary = _SF2_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_SF2_REASON)

# Storefront requests Phase 3 (ROADMAP.md §18): listing filters, sorts and facets.
_SF3_REASON = (
    "Storefront requests Phase 3 (ROADMAP.md §18, requests 2.4–2.9, 2.15): the listing could not filter by "
    "department, sale or release year, sort by rating or popularity, or keep sibling facet options; facets "
    "needed a category. New optional params and facet keys; facet counts become disjunctive (§22: additive "
    "in shape, counts change meaning, recorded in CHANGELOG)."
)
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] == "inventory.storefront.browse":
        _decl.update(
            version="1.4.0",
            change_summary=(
                "New params ?department=<slug>, ?on_sale=true, ?release_year=, ?release_year_min=; ?ordering=rating "
                "and ?ordering=popular (views over 30 Nepal-time days). Facets are disjunctive (each group counted "
                "without its own filter; price bounds ignore the price filter), numeric attribute facets carry "
                "min/max, and a listing without ?category= gets attribute facets when every result shares a type."
            ),
            change_reason=_SF3_REASON,
        )

# Storefront requests Phase 7 (ROADMAP.md §18): landing content, video, image widths.
_SF7_REASON = (
    "Storefront requests Phase 7 (ROADMAP.md §18, requests 2.12, 2.13, 2.14): listing headers had no image or "
    "SEO text, the product page had no video, and every image was served full size. Additive (§22)."
)
_SF7_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.category.create": (
        "1.1.0",
        "Categories carry image (multipart upload, JPEG/PNG/WEBP up to 5 MB; null removes it and the replaced or removed file is purged) with a versioned image_url, and meta_title / meta_description.",
    ),
    "inventory.category.update": (
        "1.1.0",
        "Categories carry image (multipart upload, JPEG/PNG/WEBP up to 5 MB; null removes it and the replaced or removed file is purged) with a versioned image_url, and meta_title / meta_description.",
    ),
    "inventory.category.list": (
        "1.1.0",
        "Categories carry image (multipart upload, JPEG/PNG/WEBP up to 5 MB; null removes it and the replaced or removed file is purged) with a versioned image_url, and meta_title / meta_description.",
    ),
    "inventory.category.read": (
        "1.1.0",
        "Categories carry image (multipart upload, JPEG/PNG/WEBP up to 5 MB; null removes it and the replaced or removed file is purged) with a versioned image_url, and meta_title / meta_description.",
    ),
    "inventory.brand.create": ("1.1.0", "Brands carry meta_title / meta_description."),
    "inventory.brand.update": ("1.1.0", "Brands carry meta_title / meta_description."),
    "inventory.brand.list": ("1.1.0", "Brands carry meta_title / meta_description."),
    "inventory.brand.read": ("1.1.0", "Brands carry meta_title / meta_description."),
    "inventory.product.create": ("1.1.0", "Products carry video_url (an https:// link, or empty)."),
    "inventory.product.update": ("1.1.0", "Products carry video_url (an https:// link, or empty)."),
    "inventory.product.read": ("1.1.0", "Products carry video_url (an https:// link, or empty)."),
    "inventory.storefront.navigation": ("1.4.0", "Each category carries image_url, meta_title and meta_description."),
    "inventory.storefront.brands": ("1.4.0", "Brands carry meta_title / meta_description."),
    "inventory.storefront.brand_detail": ("1.1.0", "Brands carry meta_title / meta_description."),
    "inventory.storefront.detail": ("1.4.0", "Products carry video_url (an https:// link, or empty)."),
    "inventory.image.file": (
        "1.2.0",
        "?w=320|640|1024 serves a WebP copy of that width (the original when it is narrower or the copy is not "
        "built yet); any other w is VALIDATION_ERROR.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _SF7_REVISIONS:
        _version, _summary = _SF7_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_SF7_REASON)

# Security and correctness hardening (2026-09-27 audit, Batch A).
_HARDEN_REASON = "Security and correctness hardening (2026-09-27 audit, Batch A): fixes defects found by a code audit; no response shape, route or error-code change except where stated (§22: new input bounds replace 500s with the documented 400)."
_HARDEN_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.storefront.browse": (
        "1.5.0",
        "Attribute-value filters use one EXISTS per attribute (no join multiplication); values is capped at 50 ids, q at 200 characters, NUL characters and non-finite or out-of-range price/attribute bounds answer 400 VALIDATION_ERROR (were 500s); products under an inactive department are hidden.",
    ),
    "inventory.storefront.autocomplete": (
        "2.1.0",
        "q over 200 characters or containing NUL answers 400 VALIDATION_ERROR (was a 500); products under an inactive department are hidden.",
    ),
    "inventory.storefront.detail": ("1.4.1", "A product under an inactive department answers 404."),
    "inventory.storefront.record_view": ("1.1.1", "A product under an inactive department answers 404."),
    "inventory.image.file": (
        "1.2.1",
        "Anonymous callers get 404 unless the storefront shows the product (brand, category and department active); staff preview unchanged.",
    ),
    "inventory.image.create": (
        "1.0.1",
        "Images over 40 megapixels are refused with 400 before decoding (decompression-bomb guard).",
    ),
    "inventory.brand.create": ("1.1.1", "Logos over 40 megapixels are refused with 400 before decoding."),
    "inventory.brand.update": ("1.1.1", "Logos over 40 megapixels are refused with 400 before decoding."),
    "inventory.category.create": ("1.1.1", "Images over 40 megapixels are refused with 400 before decoding."),
    "inventory.category.update": ("1.1.1", "Images over 40 megapixels are refused with 400 before decoding."),
    "inventory.variant.create": (
        "1.0.1",
        "A SKU differing only in case from an existing one answers 400 (was a 500); a second variant without coordinates answers INVENTORY_VARIANT_COORDINATES_TAKEN (was a 500); a variant with coordinates beside a bare one now succeeds.",
    ),
    "inventory.variant.update": (
        "1.0.1",
        "A SKU differing only in case from an existing one answers 400 instead of a 500.",
    ),
    "inventory.product.list": ("1.0.1", "A malformed UUID filter (brand, product_type) answers 400 instead of a 500."),
    "inventory.attribute.list": ("1.0.1", "A malformed UUID filter answers 400 instead of a 500."),
    "inventory.attribute_value.list": ("1.0.1", "A malformed UUID filter answers 400 instead of a 500."),
    "inventory.product.set_attributes": (
        "1.0.1",
        "A non-UUID attribute_value_ids element answers 400 instead of a 500.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _HARDEN_REVISIONS:
        _version, _summary = _HARDEN_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_HARDEN_REASON)

# Remaining 2026-09-27 audit fixes.
_AUDIT_REST_REASON = "Remaining 2026-09-27 audit fixes (owner-approved, incl. owner decisions: 7-day return window, required expected_total, refund cap, revert-link lifetime). Globally, recorded once here: malformed bodies answer MALFORMED_REQUEST, unsupported media UNSUPPORTED_MEDIA_TYPE, unacceptable Accept NOT_ACCEPTABLE (were the undocumented code ERROR); ?fiscal_year= must name consecutive years. Pre-release, taken in place on /api/v1/."
_AUDIT_REST_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.category.create": (
        "1.1.2",
        "The image is stripped of metadata and stored under a generated name with its detected extension.",
    ),
    "inventory.category.update": (
        "1.1.2",
        "Subtree depth counted; a category with children cannot change department; image stripped and renamed.",
    ),
    "inventory.brand.create": (
        "1.1.2",
        "The logo is stripped of metadata and stored under a generated name with its detected extension.",
    ),
    "inventory.brand.update": (
        "1.1.2",
        "The logo is stripped of metadata and stored under a generated name with its detected extension.",
    ),
    "inventory.attribute.update": (
        "1.0.1",
        "product_type and is_variant_axis cannot change while in use (409 INVENTORY_ATTRIBUTE_IN_USE).",
    ),
    "inventory.attribute_value.update": (
        "1.0.1",
        "Validated against the attribute it ends on; moving a value in use answers 409 INVENTORY_ATTRIBUTE_VALUE_IN_USE.",
    ),
    "inventory.product.list": ("1.0.2", "q, status and featured validated (400 on NUL or an unknown flag)."),
    "inventory.product.update": (
        "1.1.1",
        "A product-type change removes product-level attribute links of the old type.",
    ),
    "inventory.product.delete": (
        "1.0.1",
        "A protected draft answers INVENTORY_PRODUCT_DELETE_BLOCKED (was a 500); files removed after commit.",
    ),
    "inventory.product.set_attributes": ("1.0.2", "A non-object body answers 400."),
    "inventory.related_product.create": (
        "1.0.1",
        "A missing or malformed to_product answers 400 (was 404); relation validated against its choices.",
    ),
    "inventory.variant.create": (
        "1.0.2",
        "Runs under the product lock; a concurrent SKU or coordinates collision answers the documented 400.",
    ),
    "inventory.variant.update": (
        "1.0.2",
        "Deactivating the last active variant of a published product answers INVENTORY_PRODUCT_PUBLISH_BLOCKED; the default moves off a deactivated variant.",
    ),
    "inventory.variant.delete": (
        "1.0.1",
        "Removes the variant's images with their files and reassigns the primary; refused when a published product would be left without an active variant or image.",
    ),
    "inventory.variant.list": ("1.0.1", "q is checked for NUL characters."),
    "inventory.image.create": (
        "1.0.2",
        "Stripped of metadata and stored with its detected extension; runs under the product lock.",
    ),
    "inventory.image.delete": ("1.0.1", "Files removed after commit; the last-image rule holds under concurrency."),
    "inventory.storefront.browse": (
        "1.6.0",
        "Listing requests with q also spend the storefront_search budget; tags match only real tag text; unknown boolean flags answer 400.",
    ),
    "inventory.image.file": (
        "1.2.2",
        "Own storefront_media throttle scope; staff previews of hidden products are sent private, no-store.",
    ),
    "inventory.brand.logo": (
        "1.1.1",
        "Own storefront_media throttle scope; previews of inactive brands are sent private, no-store.",
    ),
    "inventory.category.image": (
        "1.0.1",
        "Own storefront_media throttle scope; previews of inactive categories are sent private, no-store.",
    ),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _AUDIT_REST_REVISIONS:
        _version, _summary = _AUDIT_REST_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_AUDIT_REST_REASON)

# Storefront requests, round 2, Phase 1 (ROADMAP.md §19): swatches, sale, years, units.
_R2_REASON = (
    "Storefront requests round 2, Phase 1 (ROADMAP.md §19, INV-3, INV-5, INV-9, INV-13): cards could not show "
    "colour swatches, on_sale returned cards with no visible discount, there was no discount sort, no "
    "multi-year filter or year facet, and variant coordinates had no unit. Additive except on_sale, whose "
    "rule changes in place (owner, 2026-12-08; nothing released; CHANGELOG Changed)."
)
_R2_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.storefront.browse": (
        "1.7.0",
        "?on_sale=true now means the card's own variant (the default, else the first active) is discounted and in stock. New ?ordering=discount (largest percentage off on the card's variant first, undiscounted last) and ?release_years=YYYY,YYYY (OR, at most 10). meta.facets gains release_years [{year, product_count}], counted without any release-year filter. ProductCard gains swatches [{id, code, value, swatch_hex}] (at most 6). Attribute facets gain display_as, and each facet value swatch_hex.",
    ),
    "inventory.storefront.detail": (
        "1.5.0",
        'ProductCard fields gain swatches. Each variant coordinate gains unit, display_as and swatch_hex ("" unless the attribute displays as a swatch). Related cards carry swatches.',
    ),
    "inventory.attribute.list": ("1.1.0", "Each attribute carries display_as (text | swatch)."),
    "inventory.attribute.read": ("1.1.0", "The attribute carries display_as (text | swatch)."),
    "inventory.attribute.create": ("1.1.0", "Optional display_as (text | swatch, default text)."),
    "inventory.attribute.update": ("1.1.0", "display_as is writable (text | swatch)."),
    "inventory.attribute_value.list": ("1.1.0", 'Each value carries swatch_hex (#RRGGBB, or "" when unset).'),
    "inventory.attribute_value.read": ("1.1.0", 'The value carries swatch_hex (#RRGGBB, or "" when unset).'),
    "inventory.attribute_value.create": (
        "1.1.0",
        "Optional swatch_hex: #RRGGBB in either case, stored uppercase; anything else is VALIDATION_ERROR.",
    ),
    "inventory.attribute_value.update": (
        "1.1.0",
        'swatch_hex is writable: #RRGGBB in either case, stored uppercase, or "" to clear.',
    ),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _R2_REVISIONS:
        _version, _summary = _R2_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_R2_REASON)

# Promotions Phase 1 (ROADMAP.md §20, PRO-1): deals on cards and variants.
_PROMO1_REASON = (
    "Promotions Phase 1 (ROADMAP.md §20, storefront request PRO-1): the storefront's countdown and deal strip had "
    "no data. Cards and variants carry the live deal promotions registers through inventory's deal provider. "
    "Additive (§22); price, price filters and price ordering keep the regular price."
)
_PROMO1_REVISIONS: dict[str, tuple[str, str]] = {
    "inventory.storefront.browse": (
        "1.8.0",
        "ProductCard gains deal: the live deal on the card's variant ({campaign, code, price, ends_at, ends_at_bs}) or null (additive).",
    ),
    "inventory.storefront.detail": (
        "1.6.0",
        "ProductCard gains deal: the live deal on the card's variant ({campaign, code, price, ends_at, ends_at_bs}) or null (additive). Each variant and each related card carries deal too.",
    ),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _PROMO1_REVISIONS:
        _version, _summary = _PROMO1_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_PROMO1_REASON)

# Content Phase 4 (ROADMAP.md §20, CON-1): the listing scoped to a collection.
_CON1_REASON = (
    "Content Phase 4 (ROADMAP.md §20, storefront request CON-1): a collection page shows its hand-picked products "
    "with the catalogue's own filters, sorts and facets. The content app registers a collection provider, so "
    "inventory never imports content. New optional parameter and ordering value; additive (§22)."
)
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] == "inventory.storefront.browse":
        _rev_entry.update(
            version="1.9.0",
            change_summary=(
                "New ?collection=<slug>: only the products of that live collection (unknown or not live is "
                "VALIDATION_ERROR on collection); facets are scoped to it too. New ?ordering=curated, the "
                "collection's own order: the default with ?collection= and valid only with it."
            ),
            change_reason=_CON1_REASON,
        )
