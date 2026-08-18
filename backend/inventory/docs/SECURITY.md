# Security — Inventory

**Owner app:** `inventory`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial security decisions for the inventory rebuild |

---

## §1 Two surfaces, one app

Inventory deliberately carries both portals: staff admin endpoints and the public storefront. The split is per-endpoint, not per-app. Admin surfaces use the interim §9 gate (`is_authenticated` + `is_staff`); public surfaces are explicitly `AllowAny` and are the **only** unauthenticated API surface in the project. A public endpoint never serializes: `cost_price`, raw `stock_cached` (only the derived `in_stock`/`low_stock`/`out_of_stock` signal), draft/archived products, inactive variants/brands/departments, `created_by`, or the admin-only coordinates internals. The public serializers are separate classes, not filtered admin serializers — a field added to an admin serializer cannot leak into the storefront by default.

Note: the `staff` authority tier does **not** carry Django `is_staff`, so under the interim gate store staff have no inventory admin access. Widening that is an authorization change (§28 item 5) awaiting the owner's per-app authority design — recorded in the project-level `INTEGRATION.md` §10.

## §2 Image handling

The legacy system validated uploads by filename extension (accepted PDFs on ImageFields) and stored raw HTML spec sheets that rendered unsanitized on the public product page (stored XSS). The rebuild:

- validates every upload by **decoding it with Pillow** (`validators.validate_image_upload`) — format allowlist JPEG/PNG/WEBP, size caps (5 MB product images, 2 MB logos) enforced before decode;
- stores files under server-generated UUID names (`product_image_path`) — the client's filename never touches the filesystem;
- keeps specifications as structured plain-text rows; no HTML is accepted or emitted anywhere in this app;
- never web-serves `MEDIA_ROOT`. Public image bytes leave only through the two registered streaming endpoints (`inventory.productimage.file`, `inventory.brand.logo`), which refuse unpublished products' images and inactive brands' logos with 404. The volume itself stays unmapped (guarded by `core/tests/test_media_is_not_served.py`).

## §3 Public throttling

Storefront endpoints replace the default anon throttle (100/hour would break a shopper mid-browse) with scoped per-IP rates: `storefront_read` 120/minute (navigation, listing, detail, media) and `storefront_search` 60/minute (autocomplete — debounce the search box). Rates live in `core/settings/base.py` `DEFAULT_THROTTLE_RATES`. The throttle identity honors `NUM_PROXIES` like every other limit in the project.

## §4 Stock integrity

Stock is an append-only ledger; the mutation path takes a row lock on the variant and refuses to drive the balance below zero, so overselling is excluded at the service layer rather than by client discipline. The HTTP endpoint additionally refuses the order-reserved reasons (`sale`, `cancellation_return`) — those rows can only be written by the orders app through `consume_stock_for_sale`/`restore_stock`, keeping order references honest. `stock_cached` is derived state; `rebuild_stock_cache` re-derives it from the ledger.

## §5 Enumeration posture

Public product lookups are by slug and return 404 for anything not published — a draft, an archived product, and a nonexistent slug are indistinguishable to the storefront. Admin lookups are UUID-based; malformed UUIDs 404 rather than 500. Sequential integer ids are never exposed (legacy exposed them for every entity).
