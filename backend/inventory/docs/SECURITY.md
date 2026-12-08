# Security — Inventory

**Owner app:** `inventory`
**Version:** 1.6.1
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
| 1.5.0 | 2026-09-27 | AI (Claude Opus 5.5) | §1 the visibility rule includes the department, and the product image stream uses it; §2 a 40-megapixel cap read from the header (decompression bombs); new §7 public input bounds |
| 1.6.0 | 2026-09-27 | AI (Claude Opus 5.5) | §2 uploads re-encoded without metadata under UUID names with the detected extension; the derivative build applies the pixel cap; staff previews never publicly cached. §3 the `storefront_media` scope and the search scope on listing searches. §7 staff list params and boolean flags. New §8 the Django admin is read-only where services own the rules |
| 1.6.1 | 2026-12-08 | AI (Claude Opus 5.5) | §2: the image validator now lives in `core.media`, shared with company and content. No behaviour change |

---

## §1 Two surfaces, one app

Inventory deliberately carries both portals: staff admin endpoints and the public storefront. The split is per-endpoint, not per-app. Admin surfaces use the interim §9 gate (`is_authenticated` + `is_staff`); public surfaces are explicitly `AllowAny` and are the **only** unauthenticated API surface in the project. They also declare `authentication_classes = []`: a header is never read, so a shopper's customer token (or garbage) cannot turn a public read into a 401, and no public response depends on who asked. The three media routes are the exception: they use `authenticate.authentication.OptionalStaffJWTAuthentication`, which recognises a valid staff session (to preview unpublished images) and treats every other token as anonymous. A token that fails there gets the public answer, never an error that would reveal why it failed. A public endpoint never serializes: `cost_price`, raw `stock_cached` (only the derived `in_stock`/`low_stock`/`out_of_stock` signal), draft/archived products, inactive variants/brands/departments, `created_by`, or the admin-only coordinates internals. Product visibility is one rule, `selectors.publicly_visible_q`: published, under an active brand, an active category and an active department. The listing, detail, beacon, autocomplete, facets, related products and the product image stream all apply it, and so do the customers and notifications apps. The department check was missing until 2026-09-27, as was the image stream's use of the rule (`DEBUG_HISTORY.md`). The public serializers are separate classes, not filtered admin serializers — a field added to an admin serializer cannot leak into the storefront by default.

Both staff tiers (`superadmin`, `admin`) carry Django `is_staff` and pass the interim gate; the eight structural deletes are additionally superadmin-only. (A third `staff` tier, which lacked `is_staff`, was removed on 2026-08-18.) Finer per-key access is an authorization change (§28 item 5) awaiting the owner's authority design.

## §2 Image handling

The legacy system validated uploads by filename extension (accepted PDFs on ImageFields) and stored raw HTML spec sheets that rendered unsanitized on the public product page (stored XSS). The rebuild:

- validates every upload by **decoding it with Pillow** (`core.media.validate_image_upload`, shared with company and content since 2026-12-08) — format allowlist JPEG/PNG/WEBP, size caps (5 MB product and category images, 2 MB logos) enforced before decode, and a 40-megapixel cap (`IMAGE_MAX_PIXELS`) on width × height read from the header before any pixel is decoded. A small, highly compressed file that declares a huge canvas (a decompression bomb) is refused at upload. Pillow's `DecompressionBombWarning` is escalated to the same rejection;
- stores every upload (product images, brand logos, category images) **re-encoded without metadata** (`validators.sanitized_image_upload`): the pixels are decoded (inside the pixel cap), the EXIF orientation applied, and the image saved again in its own format, so EXIF (a phone photo's GPS position, camera serial, time taken), XMP, comments and PNG text chunks never reach storage or the public stream. Only the ICC colour profile is kept. Files stored before 2026-09-27 were streamed byte for byte and are not rewritten; replace them to strip them;
- stores files under server-generated UUID names with the extension of the **detected** format — the client's filename and extension never touch the filesystem (product images, and since 2026-09-27 brand logos and category images, which used to keep the uploaded filename);
- keeps specifications as structured plain-text rows; no HTML is accepted or emitted anywhere in this app;
- never web-serves `MEDIA_ROOT`. Public image bytes leave only through the three registered streaming endpoints (`inventory.image.file`, `inventory.brand.logo`, `inventory.category.image`), which refuse with 404 the images of products the storefront does not show (§1), and inactive brands' logos and categories' images. A staff preview of such an image is sent `Cache-Control: private, no-store`: before 2026-09-27 it carried the public day-long header, so a shared cache (CDN, proxy) could keep a draft's image and serve it to anyone after the preview. `?w=` selects one of three server-written WebP copies by a fixed width list; no client value ever reaches a file path or a resize size.
- decodes a product image a second time to write its WebP copies (after commit, from staff uploads only). The derivative build applies the same 40-megapixel cap to the stored file before decoding it (`services._open_within_pixel_cap`), so a file stored before the cap existed, or restored from elsewhere, is skipped and reported by `build_image_derivatives`, never decoded. Pillow's own `Image.MAX_IMAGE_PIXELS` stays at its default, and a decode or resize failure is logged and ends the attempt without affecting the upload.
- accepts `Product.video_url` only as an `https://` link and never fetches it. The storefront must still embed it safely (an allow-listed player domain, or a plain link), since the URL is staff-entered text. The volume itself stays unmapped (guarded by `core/tests/test_media_is_not_served.py`).

## §3 Public throttling

Storefront endpoints replace the default anon throttle (100/hour would break a shopper mid-browse) with scoped per-IP rates: `storefront_read` 120/minute (navigation, brands, listing, detail), `storefront_search` 60/minute (autocomplete — debounce the search box — and every listing request with `q`, on top of `storefront_read`: a search runs the substring match, possibly the trigram fallback and facets over it, so it costs what autocomplete does), `storefront_media` 600/minute (the three media streams: a 100-card page loads 100 images, and shoppers behind one carrier-grade NAT address share the limit) and `storefront_view` 30/minute (the product-view beacon, §6). Rates live in `core/settings/base.py` `DEFAULT_THROTTLE_RATES`. The throttle identity honors `NUM_PROXIES` like every other limit in the project.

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

## §7 Public input bounds

Every public listing and autocomplete parameter is validated before it reaches a query, so no anonymous input can produce a 500 or an unbounded query:

- **No NUL characters** in `q`, `category`, `department` or `brands`. PostgreSQL refuses a NUL byte in a text value with a `DataError`.
- **`q` at most 200 characters** (`PUBLIC_QUERY_MAX_LENGTH`), on the listing and on autocomplete.
- **Numeric bounds fit their column.** `price_min`/`price_max` must be finite, non-negative and at most 9999999999.99 (`ProductVariant.price`). `attr.<code>_min`/`_max` must be finite and at most 999999999.999 in magnitude (`AttributeValue.value_number`). `Infinity` used to raise Django's own `ValidationError`, and `1e999999` a numeric overflow.
- **`values` at most 50 ids** (`PUBLIC_VALUES_MAX`). Each attribute group is an `Exists()` subquery, so the outer listing query joins nothing per group. Until 2026-09-27 every group added a join set that multiplied rows.
- `attr.*` ranges were already capped at 10 codes.

Each violation is a 400 `VALIDATION_ERROR` naming the parameter. The regression tests are `inventory/tests/test_security_hardening.py`.

The staff lists follow the same rule since 2026-09-27: `q` on the admin product and variant lists is checked for NUL characters (a 500 on PostgreSQL before), the admin product `status` must be a known status, and every boolean parameter, public or staff, goes through one parser that accepts `true`/`false`/`1`/`0` and refuses anything else, where `featured=yes` used to mean false without a word (`inventory/tests/test_integrity_audit.py`).

## §8 The Django admin is an inspection surface

The API services own every rule that spans rows or files: the category tree, a product's status and category, variant defaults, activation, SKU case and coordinates, attribute shapes and numeric twins, and every uploaded file (validation, metadata stripping, WebP copies, purges). The Django admin used to edit those fields directly, and to upload or delete images and logos without validation or file purges. It now shows them read-only, cannot add or delete the rows the services guard (categories, products, variants, coordinates, images, attribute values; brands cannot be deleted there either, since that would orphan the logo), and cannot change coordinates at all. Text that no rule depends on stays editable (`inventory/admin.py`).
