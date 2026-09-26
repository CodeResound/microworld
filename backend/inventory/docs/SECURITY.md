# Security — Inventory

**Owner app:** `inventory`
**Version:** 1.4.0
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial security decisions for the inventory rebuild |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | §1 stale `staff`-tier note replaced; §3 public JSON caching |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | §1 public views run no authentication (a sent token is ignored, never refused); the media routes' optional staff authenticator |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §3 the `storefront_view` scope; §6 the public product-view beacon, the only unauthenticated write in the app |
| 1.4.0 | 2026-09-27 | AI (Claude Opus 5.5) | §2 the category image stream, the WebP copies behind `?w=`, and `video_url` (https only, never fetched) |

---

## §1 Two surfaces, one app

Inventory deliberately carries both portals: staff admin endpoints and the public storefront. The split is per-endpoint, not per-app. Admin surfaces use the interim §9 gate (`is_authenticated` + `is_staff`); public surfaces are explicitly `AllowAny` and are the **only** unauthenticated API surface in the project. They also declare `authentication_classes = []`: a header is never read, so a shopper's customer token (or garbage) cannot turn a public read into a 401, and no public response depends on who asked. The three media routes are the exception: they use `authenticate.authentication.OptionalStaffJWTAuthentication`, which recognises a valid staff session (to preview unpublished images) and treats every other token as anonymous. A token that fails there gets the public answer, never an error that would reveal why it failed. A public endpoint never serializes: `cost_price`, raw `stock_cached` (only the derived `in_stock`/`low_stock`/`out_of_stock` signal), draft/archived products, inactive variants/brands/departments, `created_by`, or the admin-only coordinates internals. The public serializers are separate classes, not filtered admin serializers — a field added to an admin serializer cannot leak into the storefront by default.

Both staff tiers (`superadmin`, `admin`) carry Django `is_staff` and pass the interim gate; the eight structural deletes are additionally superadmin-only. (A third `staff` tier, which lacked `is_staff`, was removed on 2026-08-18.) Finer per-key access is an authorization change (§28 item 5) awaiting the owner's authority design.

## §2 Image handling

The legacy system validated uploads by filename extension (accepted PDFs on ImageFields) and stored raw HTML spec sheets that rendered unsanitized on the public product page (stored XSS). The rebuild:

- validates every upload by **decoding it with Pillow** (`validators.validate_image_upload`) — format allowlist JPEG/PNG/WEBP, size caps (5 MB product and category images, 2 MB logos) enforced before decode;
- stores files under server-generated UUID names (`product_image_path`) — the client's filename never touches the filesystem;
- keeps specifications as structured plain-text rows; no HTML is accepted or emitted anywhere in this app;
- never web-serves `MEDIA_ROOT`. Public image bytes leave only through the three registered streaming endpoints (`inventory.image.file`, `inventory.brand.logo`, `inventory.category.image`), which refuse unpublished products' images and inactive brands' logos and categories' images with 404. `?w=` selects one of three server-written WebP copies by a fixed width list; no client value ever reaches a file path or a resize size.
- decodes a product image a second time to write its WebP copies (after commit, from staff uploads only). Pillow's decompression-bomb limit (`Image.MAX_IMAGE_PIXELS`) stays at its default, and a decode or resize failure is logged and ends the attempt without affecting the upload.
- accepts `Product.video_url` only as an `https://` link and never fetches it. The storefront must still embed it safely (an allow-listed player domain, or a plain link), since the URL is staff-entered text. The volume itself stays unmapped (guarded by `core/tests/test_media_is_not_served.py`).

## §3 Public throttling

Storefront endpoints replace the default anon throttle (100/hour would break a shopper mid-browse) with scoped per-IP rates: `storefront_read` 120/minute (navigation, listing, detail, media) `storefront_search` 60/minute (autocomplete — debounce the search box) and `storefront_view` 30/minute (the product-view beacon, §6). Rates live in `core/settings/base.py` `DEFAULT_THROTTLE_RATES`. The throttle identity honors `NUM_PROXIES` like every other limit in the project.

Successful public JSON reads carry `Cache-Control: public, max-age=60` so a CDN can absorb browsing load. It is safe because none of those responses depends on the caller: they never read the request user, and the mixin that adds the header never touches an error, a 429 or a non-GET.

## §4 Stock integrity

Stock is an append-only ledger; the mutation path takes a row lock on the variant and refuses to drive the balance below zero, so overselling is excluded at the service layer rather than by client discipline. The HTTP endpoint additionally refuses the order-reserved reasons (`sale`, `cancellation_return`) — those rows can only be written by the orders app through `consume_stock_for_sale`/`restore_stock`, keeping order references honest. `stock_cached` is derived state; `rebuild_stock_cache` re-derives it from the ledger.

## §5 Enumeration posture

Public product lookups are by slug and return 404 for anything not published — a draft, an archived product, and a nonexistent slug are indistinguishable to the storefront. Admin lookups are UUID-based; malformed UUIDs 404 rather than 500. Sequential integer ids are never exposed (legacy exposed them for every entity).

## §6 The product-view beacon

`POST public/products/<slug>/view/` is the app's only unauthenticated **write**. Its design keeps both the privacy and the abuse surface small:

- **Identity-free (owner decision, 2026-09-26).** The count row holds the product, the Nepal-time day and a number, nothing else. The view never reads `request.user`, cookies, the IP (beyond the throttle's cache key, which is never persisted) or the user agent. Adding any visitor field is a change of that decision, not an implementation detail.
- **Bounded inflation.** A caller can only add to a published product's count, one per request, within 30/minute per IP. The figure is an operational signal on the admin Today board, never money, stock or anything a decision is automated on, so the residual risk of an inflated count is accepted.
- **No enumeration gain.** It answers 404 for exactly the slugs the public detail endpoint already 404s (§5), and a 404 or 429 writes nothing.
- **Concurrency.** The increment is one `UPDATE … SET count = count + 1`; the day's first views race on the `(product, day)` unique constraint and the loser falls back to the update, so no view is lost or double-counted (PostgreSQL race test).

