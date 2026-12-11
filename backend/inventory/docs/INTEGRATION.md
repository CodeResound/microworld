# Integration — Inventory

**Owner app:** `inventory`
**Version:** 1.16.2
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial integration contract — 51 endpoints: admin taxonomy/product/variant/image/stock surface + public storefront |
| 1.0.1 | 2026-08-18 | AI (Claude Fable 5) | §19.5 consumer-review fixes: throttle-replacement semantics and `Retry-After` stated; `is_staff`-vs-`staff`-tier terminology disambiguated; write statuses (201/200) and slug rules stated; `in_stock` semantics defined; staff draft-image preview and public `meta_title`/`meta_description` documented (code changed in the same commit); eight residual unknowns added to §9 |
| 1.1.0 | 2026-08-18 | AI (Claude Opus 5) | §3: the single-variant rule for `price_min`/`price_max`/`in_stock` stated, with the caveat that card `price` is the default variant's and may fall outside a filtered range |
| 1.2.0 | 2026-08-18 | AI (Claude Opus 5) | The eight structural deletes are superadmin-only: an admin gets 403 `PERMISSION_DENIED`. An admin portal should not render a delete control for taxonomy, products, or variants on an admin session — the endpoint's `requires_superadmin` flag in the exported registry and `x-requires-superadmin` in the OpenAPI doc say which |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | Admin-portal reads (ROADMAP.md §16, items 2.4 and 3.1–3.11), all additive: catalogue-wide variant list `GET variants/` and `GET variants/<id>/`; single-record GET on all six taxonomy resources; `product_count`(`_total`) on Category, `product_count` on Brand, `usage_count` on AttributeValue; `product_id`/`product_name` on VariantAdmin; `primary_image_url`/`price_min`/`price_max`/`stock_total` on ProductAdminRow; `?ordering=` on the admin product list; `?reason=`/`?date_from=`/`?date_to=` on stock movements; `logo: null` documented as removing a brand logo (the file is now purged) |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | StockMovement gains `balance_after`, the stock on hand right after the row, so a ledger page can show a balance column without a full walk (admin-portal request 3.7). Additive |
| 1.4.1 | 2026-09-26 | AI (Claude Opus 5.5) | §2 inbound note: orders is live and reads catalogue selectors for its sales reports. §9 now points sales figures at the orders report endpoints. No endpoint change |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | Brand logo URLs are versioned (`?v=`), and Brand (admin) gains `logo_url` (admin-portal request 5.3). Additive |
| 1.5.1 | 2026-09-26 | AI (Claude Opus 5.5) | Brands: a successful delete also removes the logo file |
| 1.5.2 | 2026-09-26 | AI (Claude Opus 5.5) | §2 inbound note: notifications reads published products for announcements. No endpoint change |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | The product-view beacon `POST public/products/<slug>/view/` (`inventory.storefront.record_view`, throttle `storefront_view` 30/min): an identity-free daily count of product-page opens for the trading report. §2 inbound note: orders reads the view count and the daily stock-at-risk snapshot. Additive |
| 1.7.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 7: numeric attribute ranges `?attr.<code>_min=`/`_max=` on the public listing; successful public JSON reads carry `Cache-Control: public, max-age=60`; the stale staff-tier note and the stale "declared codes never fire" gap removed; §9 gaps say why each stays open. Additive |
| 1.8.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1 (storefront 0.1, 0.2, 0.7): a Bearer token sent to a public route is ignored, never refused (it used to 401 a customer token); only products under an active brand and an active category are listed, shown, counted or suggested; `?q=` falls back to a typo-tolerant trigram match when its substring match finds nothing, ranked best match first unless `ordering` is given. No field renamed or removed |
| 1.9.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 2 (storefront 2.1–2.3, 2.10–2.12): ProductCard gains `default_variant`, `price_min`, `price_max`, `rating_average`, `rating_count`; VariantPublic gains `is_default`; `related` entries are full cards; categories and brands carry `description`; new `GET public/brands/<slug>/`; autocomplete `data` is `{ products, categories, brands }` (was a list of names — changed in place, nothing released). §2 inbound note: customers writes the rating copy. §9 autocomplete gap retired |
| 1.10.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 3 (storefront 2.4–2.9, 2.15): listing params `department`, `on_sale`, `release_year`, `release_year_min`; `ordering=rating`/`popular`; disjunctive facet counts; `min`/`max` on numeric attribute facets; attribute facets without `category` when results share a type. §9 facet gaps retired |
| 1.10.1 | 2026-09-26 | AI (Claude Opus 5.5) | §2 inbound note: orders reads `selectors.primary_image_ref` for cart and order line pictures. No endpoint change |
| 1.11.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 7 (storefront 2.12–2.14): categories gain `image` / `image_url`, `meta_title`, `meta_description` and a public image stream; brands gain `meta_title`, `meta_description`; products gain `video_url`; product images take `?w=320|640|1024` for WebP copies. §9 image-derivatives gap retired |
| 1.12.0 | 2026-09-27 | AI (Claude Opus 5.5) | Security hardening. The storefront also hides products under an **inactive department** (listing, detail, beacon, autocomplete, facets), and a product image streams publicly only for a product the storefront shows. New public input caps (§3): `values` ≤ 50 ids, `q` ≤ 200 characters (listing and autocomplete), no NUL character in `q`/`category`/`department`/`brands`, price bounds ≤ 9999999999.99, `attr.*` bounds ≤ 999999999.999 in magnitude — each a 400 `VALIDATION_ERROR` where some used to 500. Uploads over 40 megapixels are refused. Admin: a SKU is taken whatever its case; a second variant without coordinates is `INVENTORY_VARIANT_COORDINATES_TAKEN`; malformed `?brand=`/`?product_type=`/`?attribute=` UUIDs and non-UUID `attribute_value_ids` are `VALIDATION_ERROR`. No field renamed or removed |
| 1.13.0 | 2026-09-27 | AI (Claude Opus 5.5) | Integrity audit. Media streams have their own throttle (`storefront_media`, 600/minute) and staff previews are `Cache-Control: private, no-store`; a listing `q` also spends `storefront_search`; boolean params reject anything but `true`/`false`/`1`/`0` (400) on the listing and admin lists; admin `status`/`q` validated; tags match only tag text. Uploads are stripped of metadata and stored under UUID names. New refusals with existing codes: category moves that would push a subtree below depth 3 or change a parent's department (`INVENTORY_CATEGORY_TREE_INVALID`); attribute `product_type`/`is_variant_axis` changes and attribute-value moves while in use (409 `*_IN_USE`); deactivating or deleting a published product's last active variant, or a variant holding its last images (`INVENTORY_PRODUCT_PUBLISH_BLOCKED`); a protected draft delete (`INVENTORY_PRODUCT_DELETE_BLOCKED`). A related-link `to_product` that is missing or not a UUID is 400 (was 404). A variant's images go with it; the default stays on an active variant; a type-changing category move drops the old type's product links. No field renamed or removed |
| 1.13.1 | 2026-09-27 | AI (Claude Opus 5.5) | §2 inbound note: notifications reads announcement product cards through the new internal service `published_product_cards` (same ProductCard shape) instead of importing the serializer. No endpoint change |
| 1.14.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §19 Phase 1 (storefront INV-3, INV-5, INV-9, INV-13). **Changed in place (nothing released):** `?on_sale=true` means the card's own variant is discounted and in stock (it was any active variant, which returned cards with no strike-through). **Added:** `?ordering=discount`; `?release_years=` (OR list) and the `release_years` facet; ProductCard `swatches`; VariantPublic coordinates carry `unit`, `display_as`, `swatch_hex`; Attribute `display_as` and AttributeValue `swatch_hex` (admin read/write) |
| 1.14.1 | 2026-12-08 | AI (Claude Opus 5.5) | §19.5 consumer-review fixes. **Shape (unreleased, so in place):** card `swatches` items gain `id` and `code`; attribute facets gain `display_as` and each facet value `swatch_hex`. **Corrected:** ten public endpoints (not nine) and three media routes (not two); six cached JSON endpoints; `AUTHENTICATION_FAILED` beside `AUTHENTICATION_REQUIRED`; the `price_min`/`price_max` filters are per variant (§4 said otherwise); autocomplete returns three lists, never suggestion strings; price-facet basis. **Stated:** `on_sale` stock includes `low_stock`; `discount` tie-break; `release_years` bounds, blanks, repeats and AND with the single-year params; `release_year_min` inclusive; `display_as` edges; `swatch_hex` refusals; coordinate `value` and `unit` rendering. Worked examples made consistent; this table sorted; new §9 gaps |
| 1.14.2 | 2026-12-08 | AI (Claude Opus 5.5) | §2 inbound: the orders module's public bestsellers render through `services.published_product_cards` (ROADMAP.md §19 Phase 2, storefront INV-7). No change to this module's endpoints |
| 1.16.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 4 (storefront CON-1): the public listing takes `?collection=<slug>` (a live content collection's products, filters and facets within it) and `ordering=curated` (the collection's own order, its default there). The content module supplies the products through a provider registered with this module. Additive |
| 1.16.2 | 2026-12-11 | AI (Claude Opus 5.5) | §2 inbound: `content.HomeCategorySection` references `Category` (CASCADE); the content module's home Browse sections read a category's top products (`selectors.top_public_product_ids`: featured, then 30-day page views, then newest; subcategories included) and render them through `services.published_product_cards` and `services.public_category_summary`. No change to this module's endpoints |
| 1.16.1 | 2026-12-09 | AI (Claude Opus 5.5) | §2 inbound: the content module renders its home hero slides' product cards through `services.published_product_cards`, and `content.HeroSlide` references `Product` (CASCADE) (ROADMAP.md §21 Phase 6). No change to this module's endpoints |
| 1.15.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 1 (storefront PRO-1): ProductCard and VariantPublic gain `deal`, the live campaign deal on that variant (new **Deal** model) or null, supplied by the promotions module through a provider registered with this module. `price`, the price filters and price ordering keep the regular price. Additive |

---

## 1. Module

- **Name:** Inventory — Microworld's catalogue and stock backbone: classification (departments, category tree, brands, product types), the typed attribute system, products with SKU-bearing variants, images, structured specifications, cross-sell links, and the append-only stock ledger. Serves both the admin catalogue tooling and the public storefront browse/search/filter surface.
- **Base path:** `/api/v1/inventory/`
- **Auth:** Admin endpoints require a Bearer access token AND administrator authority (`is_staff`). The ten storefront endpoints (§7, marked **PUBLIC**: seven JSON routes and three media routes) require no auth at all — they are anonymous, throttled per IP. A Bearer token sent to them (a signed-in shopper's, or an expired one) is **ignored, never refused**, so a client may attach its token to every call. The three media routes still honour a valid staff session (§7 Media files).
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, pagination, global exception handler, throttle scopes (`storefront_read` 120/min, `storefront_search` 60/min, `storefront_media` 600/min, `storefront_view` 30/min), Unicode normalization of user-entered text | Responses lose the `{ success, message, data, meta }` shape; pagination meta and the 401/403/404/429 error codes disappear; public endpoints lose their rate limits |
| `authenticate` | framework | Supplies the request user for the staff gate (`is_authenticated` + `is_staff`), and an optional staff authenticator on the three media routes (a staff session previews unpublished images; any other token is ignored); FK target for `Product.created_by` and `StockMovement.created_by` | Every admin endpoint returns 401/403 for everyone; catalogue and ledger writes lose their author attribution |
| `audit` | service call | Every consequential staff mutation (taxonomy, product, variant, image, stock) emits one central audit event through the audit `record_event` service | Admin mutations fail (the emit is called synchronously inside the write path); the catalogue loses its change history |
| `Pillow` | framework | Content-validates image/logo uploads by decoding (never by filename extension) and re-encodes them without metadata | Image and logo uploads cannot be validated or accepted |

**Consumed by (inbound, service call — not a dependency of this app):** the `orders` app consumes and restores stock through inventory's internal stock services (`consume_stock_for_sale` / `restore_stock`), writing `sale` / `cancellation_return` ledger rows with the order as reference. Those reasons are rejected on the HTTP API by design. Orders also reads `selectors.get_variant_by_id` (staff placement), `selectors.get_product_by_id` (the product stats report) and, for the trading report, `selectors.count_stock_at_risk` (today's stock at risk), `selectors.get_stock_risk_snapshot` (yesterday's, from the daily `snapshot_stock_at_risk` command) and `selectors.count_product_views` (the per-day total the view beacon feeds). The `notifications` app checks and snapshots announced products through `services.published_product_cards` (the published products among the ids given, as plain ProductCard dicts, in the order given; unknown or unpublished ids left out) — it never imports this app's serializers; the snapshot means a later catalogue edit never alters an announcement already made. The `customers` app writes each product's rating copy (`rating_average`, `rating_count` on ProductCard) through `refresh_product_rating` after every review edit, deletion or moderation; inventory never reads reviews itself. The `orders` app reads `selectors.primary_image_ref` for the picture on cart and order lines, and renders its public bestsellers (`orders.bestseller.list`) through `services.published_product_cards` — so those cards are this module's ProductCard, unchanged. The `promotions` app registers a deal provider with `selectors.register_deal_provider` at start-up; `selectors.live_deals` asks it for the live deals that cards and variants show (one read per response), and the orders app prices cart lines, checkout and staff-placed orders through the same `live_deals` and `effective_price`, rendering a cart line's `deal` through `services.public_deal`. Inventory imports nothing from promotions, and without a registered provider every `deal` is null. The `content` app registers a collection provider with `selectors.register_collection_provider` at start-up; the public listing's `?collection=<slug>` asks it for a live collection's product ids in order (`selectors.collection_product_ids`). Inventory imports nothing from content; without a registered provider every `collection` is a `VALIDATION_ERROR`. `content.CollectionItem` and `content.HeroSlide` reference `Product` (CASCADE), and the content module renders its home hero's product cards through `services.published_product_cards` (the same ProductCard, unchanged). `content.HomeCategorySection` references `Category` (CASCADE): the content module's home Browse rows take a category's top products from `selectors.top_public_product_ids` (featured, then 30-day page views, then newest; subcategories included), the same visibility as the public listing, and render them with `services.published_product_cards` and the category header with `services.public_category_summary`.

## 3. Conventions

- **Response:** project envelope — `{ success: true, message, data, meta }`. `message` is often an empty string.
- **Error:** `{ success: false, error: { code, message, details }, meta }` — `details` carries per-field messages on validation failures.

```json
{ "success": true, "message": "", "data": [ { "…ProductCard…": "" } ], "meta": { "count": 42, "page": 1, "page_size": 20, "next": "https://api.example.com/api/v1/inventory/public/products/?page=2", "previous": null } }
```

```json
{ "success": false, "error": { "code": "INVENTORY_STOCK_INSUFFICIENT", "message": "Insufficient stock: 3 on hand, 5 requested.", "details": {} }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) — no or malformed token; `AUTHENTICATION_FAILED` (401) — a token presented but rejected (expired, revoked, stale session), with `error.details.reason` (refresh only on `token_not_valid` — `core/docs/INTEGRATION.md` §3); `PERMISSION_DENIED` (403) — authenticated but not an administrator. Public endpoints never return these, whatever token is sent.
- **Throttling:** the public endpoints **and the three media routes** are governed by their per-IP scopes alone (`storefront_read` 120/minute on navigation, brands, listing and detail; `storefront_search` 60/minute on autocomplete and, in addition to `storefront_read`, on every listing request with `q` — one shared bucket; `storefront_media` 600/minute on the media files; the view beacon `storefront_view` 30/minute) — the scoped throttle **replaces** the project's 100/hour anonymous default, which does not stack. A trip returns `RATE_LIMIT_EXCEEDED` (429) with a `Retry-After` header (seconds). Admin endpoints use the project default (1000/hour authenticated).
- **Who can call the admin surface:** every admin endpoint is gated on the Django `is_staff` flag, which both staff tiers (`superadmin` and `admin`) carry. Where this contract says "staff" it means either tier.
- **Write statuses:** every create returns **201** with the created resource in `data`; updates and the lifecycle/bulk-set actions return **200**; deletes return **200** with an empty `data` and a confirmation `message` (never 204). Slugs are client-supplied (never auto-generated from the name); a duplicate slug or SKU returns `VALIDATION_ERROR` (400) from the uniqueness validator, not a domain code.
- **Eight deletes are superadmin-only** — taxonomy (`department`, `category`, `brand`, `product_type`, `attribute`, `attribute_value`), `product`, and `variant`. An admin session gets `PERMISSION_DENIED` (403) on those and should not be shown the control at all; check `requires_superadmin` on the endpoint in the exported registry, or `x-requires-superadmin` in the OpenAPI doc, rather than hardcoding the list. Image delete and related-product unlink remain available to an admin.
- **`?in_stock=true` includes `low_stock`** — the filter is "any active variant with stock above zero", so low-stock products still appear. Boolean params accept exactly `true`/`1` and `false`/`0` (any case); on the public listing `false` means "no filter", never the inverse. Any other value (`yes`, `on`) is `VALIDATION_ERROR` (400) under that key, on the public listing and the admin lists alike.
- **`price_min`, `price_max` and `in_stock` are judged against a single variant**, not across a product's variants. A product with a 50,000 and a 500,000 variant does not match a 100,000–200,000 range, and "in stock under 60,000" is not satisfied by pairing a cheap out-of-stock variant with an expensive in-stock one. Card `price` still shows the **default** variant's price, which may sit outside the range you filtered by when a product has several variants — filter and display answer different questions.
- **Pagination:** exactly four endpoints paginate — admin product list, stock movement list, low-stock list, and the public product listing: `?page=` / `?page_size=` (default 20, max 100); paginated `data` is a **bare array** (not nested under `results`) with `meta` carrying `count`, `page`, `page_size`, `next`, `previous`. **Every other list endpoint returns an unpaginated bare array in `data`.**
- **Facets:** on the public product listing, passing `?include_facets=true` adds a `facets` object to `meta` (shape in §4) alongside the pagination keys.
- **IDs:** UUID strings. Public product detail is addressed by **slug**, not UUID; public listing filters use category/brand **slugs**.
- **Times:** ISO 8601 UTC. Money is NPR, serialized as decimal strings (`"215000.00"`).
- **Domain error statuses:** in-use/conflict codes (`*_IN_USE`, `INVENTORY_STOCK_INSUFFICIENT`, `INVENTORY_VARIANT_DELETE_BLOCKED`) return HTTP 409; every other `INVENTORY_*` code returns 400. Missing records return the generic `NOT_FOUND` (404).
- **Caching:** a successful GET on the six cached public JSON endpoints (navigation, brand list, brand, listing, detail, autocomplete) carries `Cache-Control: public, max-age=60` — a price or availability shown from a cache is at most a minute old; checkout always re-reads both. Errors, 429s, the view beacon and every admin response carry no public cache header.
- **File streaming:** the three media endpoints (product image file, brand logo, category image) return **raw file bytes** — not the JSON envelope — with `Cache-Control: public, max-age=86400`, or `private, no-store` when a staff session previews something the storefront does not show. Every image URL in a JSON response is a **relative path** to one of them (e.g. `/api/v1/inventory/images/<id>/file/`); prefix your API origin.
- **List/search/filter/order params:**
  - Admin product list: `?status=` (`draft`/`published`/`archived`), `?category=<uuid>` (includes descendants), `?brand=<uuid>`, `?q=` (name or variant SKU substring), `?featured=` (`true`/`false`), `?ordering=`:
    - accepted values: `name`, `-name`, `created_at`, `-created_at` (default, newest first), `updated_at`, `-updated_at`;
    - ties break on `id`, so pages are stable.
  - Admin variant list: `?q=` (SKU or product name substring), `?active=` (`true`/`false`), `?product_status=` (`draft`/`published`/`archived`), `?on_offer=` (`true`: only variants with a `compare_at_price`). Ordered by product name, then SKU.
  - Stock movements: `?reason=` (one StockMovement reason), `?date_from=`/`?date_to=` (`YYYY-MM-DD`, inclusive, read as Nepal-time days).
  - A malformed admin filter (unknown `ordering`/`status`/`reason`/`product_status`, a non-boolean flag, a NUL character in `q`, an unparseable or inverted date) returns `VALIDATION_ERROR` (400) with per-field messages.
  - Admin attribute list: `?product_type=<uuid>`. Admin attribute-value list: `?attribute=<uuid>`. A malformed UUID in these or in the admin product list's `?brand=` is `VALIDATION_ERROR` (400) under that key.
  - Public product listing: `?category=<slug>` (includes descendants), `?department=<slug>` (every category of that department), `?brands=<slug,slug>`, `?on_sale=` (`true`/`1` — the variant the card shows is discounted and in stock: the card's own `compare_at_price` is above its `price` and it has stock, `low_stock` included; a discount on any other variant does not qualify the product), `?release_year=` / `?release_year_min=` (a year 1900–2999; `release_year_min` is inclusive), `?collection=<slug>` (only the products of that **live** content collection — `content/docs/INTEGRATION.md`; an unknown slug, or a collection that is unpublished or outside its window, is a `VALIDATION_ERROR` on `collection`; every other filter, `q` and the facets then work within the collection), `?release_years=<year,year>` (any of the listed years, 1900–2999 each; at most 10 distinct; blank entries, spaces and repeats are ignored; combined with `release_year`/`release_year_min` by AND, like every other param), `?price_min=` / `?price_max=` (non-negative decimals, at most 9999999999.99), `?in_stock=` (`true`/`1`), `?featured=` (`true`/`1`), `?values=<uuid,uuid>` (attribute-value multiselect — OR within one attribute, AND across attributes; at most 50 ids), `?attr.<code>_min=` / `?attr.<code>_max=` (inclusive bounds on a numeric attribute, e.g. `?attr.ram_min=16`; finite, at most 999999999.999 in magnitude; met by one product-level value or one active variant's value; several codes AND; at most 10; `category` bound to a product type narrows the code to that type), `?q=` (at most 200 characters; a substring of the product, brand or category name or a tag — tags only when `q` has a letter or digit and no `"` or `\`, so `[` or `"` alone match nothing; when that matches nothing, a typo-tolerant match on product and brand names, so `thinkpda` finds ThinkPad), `?ordering=` (`newest` / `price_asc` / `price_desc` / `featured` / `name` / `rating` / `popular` / `discount`; absent means `newest` (publish time), except that typo-tolerant results come best match first; `rating` puts unrated products last; `popular` = page views over the last 30 Nepal-time days; `discount` = the largest percentage off on the card's variant first, undiscounted products last, newest first among equals; `curated` = the collection's own order, which is the default when `collection` is sent and a `VALIDATION_ERROR` on `ordering` without it), `?include_facets=` (`true`/`1`).
  - Autocomplete: `?q=` (minimum 2 characters; shorter returns all three lists empty, not an error; at most 200 characters).
  - No text parameter (`q`, `category`, `department`, `brands`) may contain a NUL character (`%00`); one that does is `VALIDATION_ERROR` (400) under its key, on the listing and on autocomplete.
  - A malformed public filter (unknown category or department slug, a boolean param other than `true`/`false`/`1`/`0`, a year outside 1900–2999 (in `release_years`: any entry, or more than 10 distinct years; key `release_years`), a price that is negative, not a finite number or above 9999999999.99, bad UUID in `values` or more than 50 ids, `q` over 200 characters, unknown `ordering`) returns `VALIDATION_ERROR` (400) with per-field messages — it does not 500. For ranges the keys are `attr.<code>_min`/`attr.<code>_max` (not a finite number, or beyond 999999999.999 in magnitude; min above max is reported on `_min`), `attr.<code>` (no numeric, filterable attribute has that code) and `attr` (more than 10 codes). A parameter that does not match `attr.<lowercase code>_min|_max` is ignored.

## 4. Models

**Department (admin)** — `{ id, name, slug, description, display_order, is_active, created_at, updated_at }`

**Category (admin)** — `{ id, department, parent?, product_type?, name, slug, description, image?, image_url?, meta_title, meta_description, display_order, is_active, product_count, product_count_total, created_at, updated_at }`
- `image` is the upload field (a bare storage path on read, `inventory/categories/<uuid>.<ext>` for uploads since 2026-09-27); render `image_url`, the versioned streaming path, or null. `image: null` on update removes it.
- `product_count` counts products placed directly in this category. `product_count_total` also counts every descendant's products, and equals the `meta.count` of `GET products/?category=<id>`. Both count every product status. Read-only.
- `parent` null on roots; `product_type` null on structural parents — only categories with a `product_type` ("leaves") can hold products.

**Brand (admin)** — `{ id, name, slug, logo?, logo_url?, description, meta_title, meta_description, is_active, product_count, created_at, updated_at }`
- `logo` is the upload field, and a bare storage path on read (a server-generated `<uuid>.<ext>` name, never the uploaded filename). Render `logo_url` instead: the versioned streaming path, or null when there is no logo. Sending `logo: null` on update removes it.
- `product_count`: products of this brand in any status. Read-only.

**ProductType** — `{ id, name, description, created_at, updated_at }`

**Attribute** — `{ id, product_type, name, code, value_type:[enum], unit, is_filterable, is_variant_axis, display_as:[enum], display_order, created_at, updated_at }`
- `display_as` (default `text`): `swatch` makes the storefront show each value as a colour dot from its `swatch_hex` — on cards (`swatches`) and in the variant picker (`coordinates`). Meaningful on a variant axis.

**AttributeValue** — `{ id, attribute, value_text, value_number?, swatch_hex, display_order, usage_count, created_at, updated_at }`
- `swatch_hex`: `#RRGGBB` (uppercase), or `""` when unset. Shown on the storefront only when the attribute's `display_as` is `swatch`.
- `value_number` is server-derived from `value_text` for `integer`/`decimal` attributes; read-only.
- `usage_count`: products (any status) using this value, through a product-level link or any variant's coordinates. Each product counts once. Read-only.

**ProductAdminRow** — `{ id, name, slug, brand, brand_name, category, category_name, status:[enum], is_featured, variant_count, primary_image_url?, price_min?, price_max?, stock_total, created_at, updated_at }`
- `primary_image_url`: relative path of the primary (else first) image, or null when there are no images.
- `price_min`/`price_max`: lowest and highest price among **active** variants, as decimal strings. Both are null when no variant is active.
- `stock_total`: the sum of `stock_cached` over **all** variants, inactive included, because their units are still on hand.
- Also present on ProductAdminDetail.

**ProductAdminDetail** — ProductAdminRow plus `{ product_type, short_description, description, tags:json, warranty_months?, warranty_note, release_year?, published_at?, meta_title, meta_description, video_url, variants:[VariantAdmin], images:[Image], specifications:[SpecificationRow], attribute_links:json, related:json }`
- `attribute_links` items: `{ attribute_id, attribute_name, value_id, value }`. `related` items: `{ link_id, product_id, name, slug, relation:[enum] }`.

**VariantAdmin** — `{ id, product_id, product_name, sku, name_suffix, price, compare_at_price?, cost_price?, stock_cached, low_stock_threshold, availability:[enum], is_default, is_active, barcode, weight_grams?, coordinates:json, created_at, updated_at }`
- `coordinates` items: `{ attribute_id, attribute_name, value_id, value }`. `availability` is derived (`stock_cached` vs `low_stock_threshold`), never stored.
- `product_id`/`product_name`: the owning product, so a variant row can link to and label its product without another read.

**Image** — `{ id, variant?, url, alt_text, display_order, is_primary }`
- `url` is the relative public streaming path; valid publicly only while the storefront shows the owning product (published, under an active brand, category and department).

**SpecificationRow** — `{ group, label, value, display_order }`

**StockMovement** — `{ id, quantity, balance_after, reason:[enum], reference, note, created_by_username?, created_at }`
- `balance_after`: the variant's stock on hand immediately after this row. It is correct on any page and under any filter, so no client-side walk from `stock_cached` is needed.
- `quantity` is signed; `created_by_username` null on order-driven (system) rows.

**RelatedLink (admin)** — `{ id, from_product, to_product, relation:[enum] }`

**NavDepartment (public)** — `{ id, name, slug, display_order, categories:json }`
- `categories` is the department's **flat** active-category list `{ id, name, slug, parent?, display_order, description, image_url?, meta_title, meta_description }`; rebuild the tree from `parent`. `description`, `meta_title` and `meta_description` are `""` when unset; `image_url` (the listing header image) is null without one. Together they are a filtered listing's header and page metadata.

**BrandPublic** — `{ id, name, slug, logo_url?, description, meta_title, meta_description }`
- `logo_url` is `/api/v1/inventory/brands/<id>/logo/?v=<version>`. The version changes whenever the brand is saved, so a replaced logo never comes back stale from the one-day cache. Keep `?v=` when requesting it.

**ProductCard (public)** — `{ id, name, slug, brand_name, category_slug, short_description, is_featured, default_variant?, price?, compare_at_price?, price_min?, price_max?, availability:[enum], primary_image?:json, rating_average?:number, rating_count, swatches:json, deal?:Deal }`
- `default_variant` is the id of the variant the card shows (null when no active variant) — send it as `variant` to the orders module's add-to-cart, no detail read needed.
- `price`/`compare_at_price` come from that default variant; `price_min`/`price_max` span every active variant, and `ordering=price_asc|price_desc` sorts by `price_min`, so show "from `price_min`" on a sorted grid. The `price_min`/`price_max` **filters** are judged per variant instead (§3). All null when no active variant.
- `availability` is the best across active variants; `primary_image` is `{ url, alt_text }` or null.
- `rating_average` is a JSON number to one decimal place (halves round up; null with no published review) and `rating_count` an integer — the same figures as the review list's `meta.rating` in the customers module.
- `swatches`: `[ { id, code, value, swatch_hex } ]`, the distinct values of the product's swatch-displayed variant axes (`Attribute.display_as = swatch`) across its active variants, in stock or not. Ordered by the attribute's display order, then the value's; at most 6, with no marker when more exist. `id` is the attribute value's id (feed it to `?values=`); `code` is the axis (`colour`), which keeps two swatch axes apart. `swatch_hex` is `#RRGGBB` (uppercase), or `""` when staff have not set the colour (draw a neutral dot or the name). `[]` when the product has no swatch axis.
- `deal` is the live deal on the card's own variant (the one `price` and `default_variant` describe), or null. When it is set, the shopper pays `deal.price`, not `price`: show `deal.price` as the price, `price` struck through, and a countdown to `deal.ends_at`. A deal takes the strike-through slot `compare_at_price` uses otherwise. `price` itself never changes during a deal, so a price-sorted or price-filtered listing does not move.

**Deal** — `{ campaign, code, price, ends_at, ends_at_bs:json }`
- A time-boxed sale price set in the promotions module. `campaign` is the sale's name (`"Weekend deals"`), `code` its offer code (`WEEKEND-DEALS`; the storefront's WhatsApp "Offer Code" line), `price` the deal price (decimal string), `ends_at` when it stops (ISO 8601 UTC) and `ends_at_bs` the same moment's BS date in Nepal time (`{ year, month, day, month_name, display }`).
- A deal appears only while its campaign is live and its price is below the variant's regular `price`; the orders module's cart and checkout charge exactly that price. Public responses may be up to 60 seconds old (§3), so stop the countdown at `ends_at` rather than waiting for the field to turn null.

**ProductDetailPublic** — ProductCard plus `{ brand:BrandPublic, description, tags:json, warranty_months?, warranty_note, release_year?, meta_title, meta_description, video_url, variants:[VariantPublic], images:[Image], specifications:[SpecificationRow], attributes:json, related:json }`
- `attributes` items: `{ attribute, code, unit, value }` — product-level values, always text: a colour recorded here (not as a variant axis) has no swatch. `related` items (targets still on the storefront only): a full ProductCard plus `product_id` (equal to `id`, kept for older clients) and `relation:[enum]`.
- Never contains `cost_price`, `stock_cached`, or draft/archived data.

**VariantPublic** — `{ id, sku, name_suffix, is_default, price, compare_at_price?, deal?:Deal, availability:[enum], coordinates:json }`
- `is_default` marks the variant to preselect (exactly one per product); it is the card's `default_variant`.
- `deal` is the live deal on this variant, or null: when the picker selects a variant, show its own `deal`, not the card's.
- `coordinates` items: `{ attribute, code, value, unit, display_as:[enum], swatch_hex }` — the variant picker's axes. `value` is the value's text as staff entered it (`"16"`, not `"16.000"`). `unit` is the attribute's free-text unit (`"GB"`, or `""`); spacing is the client's choice (`16 GB`, but `15.6"`). `display_as` says whether to draw the axis as swatches; `swatch_hex` is `#RRGGBB` (uppercase) on a swatch axis whose value has a colour, otherwise `""`. Build each axis by grouping coordinates on `code`; axes and values come in display order.

**Facets** — `{ brands:json, price:json, release_years:json, attributes:json }` (delivered under `meta.facets`, only when `include_facets=true`)
- `brands` items: `{ id, name, slug, product_count }`. `price`: `{ min?, max? }` (decimal strings or null) — the lowest and highest price of any active variant of the matching products, so it can exceed a card's `price`. `release_years` items: `{ year:number, product_count }`, newest first, only years present (products without a release year are not counted, so the counts may sum to less than `meta.count`); feed it to `?release_years=`, at most 10 ticked (it may list more). `attributes` items: `{ attribute_id, name, code, value_type:[enum], unit, display_as:[enum], values: [ { id, value_text, value_number?, swatch_hex, product_count } ], min?, max? }`. `display_as` = `swatch` means draw the values as colour dots from `swatch_hex` (`""` when unset, and always `""` on a text attribute).
- **Disjunctive:** each group is counted under every filter except its own — a ticked brand keeps its sibling brands, a ticked value keeps the other values of its attribute, `release_years` ignores every release-year filter, and `price` spans the result without `price_min`/`price_max`. Render every listed option; the counts say what the listing would hold if that option were added (OR within a group).
- `attributes` covers the filterable attributes (`is_filterable`) of the listing's product type — product-level and variant-axis alike: the `category`'s, or, without `category`, the one type every result shares. It is empty when results span several types.
- `min`/`max` (strings, like `value_number`) appear on integer and decimal attributes only: the lowest and highest value listed — a range slider's ends for `attr.<code>_min`/`_max`.

**Autocomplete** — `{ products:[AutocompleteProduct], categories:json, brands:json }`
- `AutocompleteProduct` is `{ id, name, slug, category_slug, primary_image?:json, price? }` — link it to the product page by `slug`. Up to 10.
- `categories` and `brands` items are `{ name, slug }` — link them to the listing's `?category=` / `?brands=`. Up to 5 each.

### Worked examples

`GET /public/products/?category=laptops&include_facets=true` → paginated list[**ProductCard**] with **Facets** in `meta`:

```json
{
  "success": true,
  "message": "",
  "data": [
    {
      "id": "3f8e2a10-6c1d-4b7a-9e52-8d4f0a1b2c3d",
      "name": "MacBook Air M3",
      "slug": "macbook-air-m3",
      "brand_name": "Apple",
      "category_slug": "laptops",
      "short_description": "13-inch, M3, all-day battery.",
      "is_featured": true,
      "default_variant": "e4f5a6b7-c8d9-4ea0-9f10-2b3c4d5e6f70",
      "price": "215000.00",
      "compare_at_price": "229000.00",
      "price_min": "215000.00",
      "price_max": "249000.00",
      "availability": "in_stock",
      "primary_image": { "url": "/api/v1/inventory/images/a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c/file/", "alt_text": "MacBook Air M3 front view" },
      "rating_average": 4.5,
      "rating_count": 12,
      "swatches": [
        { "id": "e1f2a3b4-c5d6-4e70-8f81-9a0b1c2d3e4f", "code": "colour", "value": "Midnight", "swatch_hex": "#1C2433" },
        { "id": "e2f3a4b5-c6d7-4e80-8f91-0a1b2c3d4e5f", "code": "colour", "value": "Starlight", "swatch_hex": "#F0E6D8" }
      ]
    }
  ],
  "meta": {
    "count": 1, "page": 1, "page_size": 20, "next": null, "previous": null,
    "facets": {
      "brands": [ { "id": "b1c2d3e4-f5a6-4b70-8c1d-2e3f4a5b6c7d", "name": "Apple", "slug": "apple", "product_count": 1 } ],
      "price": { "min": "215000.00", "max": "249000.00" },
      "release_years": [ { "year": 2024, "product_count": 1 } ],
      "attributes": [
        {
          "attribute_id": "c2d3e4f5-a6b7-4c80-9d1e-2f3a4b5c6d7e", "name": "RAM", "code": "ram", "value_type": "integer", "unit": "GB", "display_as": "text",
          "values": [
            { "id": "d3e4f5a6-b7c8-4d90-8e1f-2a3b4c5d6e7f", "value_text": "16", "value_number": "16.000", "swatch_hex": "", "product_count": 1 },
            { "id": "d4e5f6a7-b8c9-4da0-8e1f-2a3b4c5d6e80", "value_text": "24", "value_number": "24.000", "swatch_hex": "", "product_count": 1 }
          ],
          "min": "16.000", "max": "24.000"
        },
        {
          "attribute_id": "c3d4e5f6-a7b8-4c90-9d1e-2f3a4b5c6d7f", "name": "Colour", "code": "colour", "value_type": "text", "unit": "", "display_as": "swatch",
          "values": [
            { "id": "e1f2a3b4-c5d6-4e70-8f81-9a0b1c2d3e4f", "value_text": "Midnight", "value_number": null, "swatch_hex": "#1C2433", "product_count": 1 },
            { "id": "e2f3a4b5-c6d7-4e80-8f91-0a1b2c3d4e5f", "value_text": "Starlight", "value_number": null, "swatch_hex": "#F0E6D8", "product_count": 1 }
          ]
        }
      ]
    }
  }
}
```

`GET /public/products/macbook-air-m3/` → **ProductDetailPublic** (as `data`; card fields elided):

```json
{
  "…card fields…": "",
  "brand": { "id": "b1c2d3e4-f5a6-4b70-8c1d-2e3f4a5b6c7d", "name": "Apple", "slug": "apple", "logo_url": "/api/v1/inventory/brands/b1c2d3e4-f5a6-4b70-8c1d-2e3f4a5b6c7d/logo/?v=1787045400000000", "description": "", "meta_title": "", "meta_description": "" },
  "description": "The lightest Air yet.",
  "tags": ["apple", "ultrabook"],
  "warranty_months": 12,
  "warranty_note": "",
  "release_year": 2024,
  "variants": [
    {
      "id": "e4f5a6b7-c8d9-4ea0-9f10-2b3c4d5e6f70", "sku": "MBA-M3-16-512-MID", "name_suffix": "16GB / 512GB / Midnight", "is_default": true,
      "price": "215000.00", "compare_at_price": "229000.00", "availability": "in_stock",
      "coordinates": [
        { "attribute": "RAM", "code": "ram", "value": "16", "unit": "GB", "display_as": "text", "swatch_hex": "" },
        { "attribute": "Colour", "code": "colour", "value": "Midnight", "unit": "", "display_as": "swatch", "swatch_hex": "#1C2433" }
      ]
    },
    {
      "id": "e5f6a7b8-c9da-4eb0-9f10-2b3c4d5e6f71", "sku": "MBA-M3-24-1TB-STA", "name_suffix": "24GB / 1TB / Starlight", "is_default": false,
      "price": "249000.00", "compare_at_price": null, "availability": "low_stock",
      "coordinates": [
        { "attribute": "RAM", "code": "ram", "value": "24", "unit": "GB", "display_as": "text", "swatch_hex": "" },
        { "attribute": "Colour", "code": "colour", "value": "Starlight", "unit": "", "display_as": "swatch", "swatch_hex": "#F0E6D8" }
      ]
    }
  ],
  "images": [ { "id": "a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c", "variant": null, "url": "/api/v1/inventory/images/a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c/file/", "alt_text": "MacBook Air M3 front view", "display_order": 0, "is_primary": true } ],
  "specifications": [ { "group": "Display", "label": "Panel", "value": "13.6-inch Liquid Retina", "display_order": 0 } ],
  "attributes": [ { "attribute": "Panel", "code": "panel", "unit": "", "value": "IPS" } ],
  "related": [ { "…card fields…": "", "id": "f5a6b7c8-d9ea-4fb0-8a10-2c3d4e5f6a70", "product_id": "f5a6b7c8-d9ea-4fb0-8a10-2c3d4e5f6a70", "name": "USB-C Hub", "slug": "usb-c-hub", "brand_name": "Anker", "relation": "accessory" } ]
}
```

`GET /public/search/autocomplete/?q=mac` → **Autocomplete** (as `data`):

```json
{
  "products": [ { "id": "3f8e2a10-6c1d-4b7a-9e52-8d4f0a1b2c3d", "name": "MacBook Air M3", "slug": "macbook-air-m3", "category_slug": "laptops", "primary_image": { "url": "/api/v1/inventory/images/a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c/file/", "alt_text": "MacBook Air M3 front view" }, "price": "215000.00" } ],
  "categories": [ { "name": "MacBooks", "slug": "macbooks" } ],
  "brands": []
}
```

`POST /variants/<id>/stock-movements/` → 201, **StockMovement** (as `data`):

```json
{ "id": "0a1b2c3d-4e5f-4a60-8b70-9c8d7e6f5a4b", "quantity": 10, "balance_after": 24, "reason": "goods_received", "reference": "", "note": "Shipment #42", "created_by_username": "ram.admin", "created_at": "2026-08-18T09:30:00Z" }
```

## 5. Enums

- `Product.status`: `draft` | `published` | `archived`
- `Attribute.value_type`: `text` | `integer` | `decimal` | `boolean`
- `StockMovement.reason`: `initial` | `goods_received` | `sale` | `cancellation_return` | `correction` | `damage` — `sale` and `cancellation_return` are order-driven and rejected on the HTTP API
- `RelatedLink.relation`: `accessory` | `similar`
- `availability` (derived, read-only): `in_stock` | `low_stock` | `out_of_stock`
- Public listing `ordering` param: `newest` | `price_asc` | `price_desc` | `featured` | `name` | `rating` | `popular` | `discount` | `curated` (`curated` only with `collection`)
- `Attribute.display_as`: `text` | `swatch`

## 6. Dependency order

- `Category` needs `Department`; a child `Category` needs its parent (same department, depth ≤ 3); a product-holding ("leaf") `Category` needs a `ProductType`
- `Attribute` needs `ProductType`; `AttributeValue` needs `Attribute`
- `Product` needs `Brand` + a leaf `Category` (its `ProductType` is copied from the category)
- `Variant` needs `Product` (+ `AttributeValue`s of the type's variant-axis attributes for its coordinates)
- `Image`, `SpecificationRow`, product attribute links, `RelatedLink` need `Product` (an `Image` optionally also a `Variant`)
- `StockMovement` needs `Variant`; **publish** needs ≥ 1 active `Variant` AND ≥ 1 `Image`
- Public storefront needs nothing created by the consumer — it reads published data only

**Start here:** as an administrator, `Department` (then category tree, brand, product type + attributes). As a public storefront client, `GET /api/v1/inventory/public/navigation/`.

## 7. Endpoints

### Departments — `/api/v1/inventory/departments/`

**Use it when:** an administrator manages the top-level navigation split in the catalogue tree screen.
**Methods:**
- `GET /api/v1/inventory/departments/` — all departments, active and inactive (permission: `inventory.department.list`, risk: low)
- `POST /api/v1/inventory/departments/` — create (permission: `inventory.department.create`, risk: medium)
- `GET /api/v1/inventory/departments/<id>/` — one record, same shape as a list row (permission: `inventory.department.read`, risk: low)
- `PATCH /api/v1/inventory/departments/<id>/` — update (permission: `inventory.department.update`, risk: medium)
- `DELETE /api/v1/inventory/departments/<id>/` — delete while unreferenced (permission: `inventory.department.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- `name`, `slug`, `description`, `display_order`, `is_active`
**Returns:** list[Department (admin)] (unpaginated) | Department (admin) (read, create, update); delete returns a message-only envelope.
**Requires state:** an administrator token; delete additionally requires no category references the department.
**Side effects:** every write emits one central audit event (`audit` app); deactivation removes the department and its subtree from the public navigation.
**Notes:**
- Every taxonomy resource has a single-record GET that returns the same shape (and counts) as its list row. Create and update responses carry the counts too.
**Errors:**
- `INVENTORY_DEPARTMENT_IN_USE` (409) — delete while categories reference it.

### Categories — `/api/v1/inventory/categories/`

**Use it when:** an administrator builds the browsable tree and binds leaves to product types.
**Methods:**
- `GET /api/v1/inventory/categories/` — the full tree, flat, active and inactive (permission: `inventory.category.list`, risk: low)
- `POST /api/v1/inventory/categories/` — create (permission: `inventory.category.create`, risk: medium)
- `GET /api/v1/inventory/categories/<id>/` — one record, same shape as a list row (permission: `inventory.category.read`, risk: low)
- `PATCH /api/v1/inventory/categories/<id>/` — update (permission: `inventory.category.update`, risk: medium)
- `DELETE /api/v1/inventory/categories/<id>/` — delete while unreferenced (permission: `inventory.category.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- `department`, `parent`, `product_type`, `name`, `slug`, `description`, `image` (file: JPEG/PNG/WEBP, ≤ 5 MB, ≤ 40 megapixels, content-validated — send multipart; `null` removes it), `meta_title` (≤ 70), `meta_description` (≤ 160), `display_order`, `is_active`
**Returns:** list[Category (admin)] (unpaginated) | Category (admin).
**Requires state:** an administrator token; the `department` (and `parent`, `product_type` when given) must exist; a child's department must equal its parent's.
**Side effects:** audit event per write; deactivation hides the category (and products' browse path) publicly.
**Notes:**
- Tree rules: depth ≤ 3, no cycles, department inherited down. `product_type` locks once products exist in the category.
- A move counts the whole subtree: a category with children cannot go under a second-level category. A category with children cannot change `department`; move its children first.
**Errors:**
- `INVENTORY_CATEGORY_TREE_INVALID` (400) — department mismatch, depth > 3 (including the moved category's children), a department change on a category with children, cycle, or self-parent.
- `INVENTORY_CATEGORY_TYPE_LOCKED` (400) — `product_type` change while products exist.
- `INVENTORY_CATEGORY_IN_USE` (409) — delete while children or products reference it.

### Brands — `/api/v1/inventory/brands/`

**Use it when:** an administrator manages manufacturers and their logos.
**Methods:**
- `GET /api/v1/inventory/brands/` — all brands, active and inactive (permission: `inventory.brand.list`, risk: low)
- `POST /api/v1/inventory/brands/` — create, multipart when sending a logo (permission: `inventory.brand.create`, risk: medium)
- `GET /api/v1/inventory/brands/<id>/` — one record, same shape as a list row (permission: `inventory.brand.read`, risk: low)
- `PATCH /api/v1/inventory/brands/<id>/` — update (permission: `inventory.brand.update`, risk: medium)
- `DELETE /api/v1/inventory/brands/<id>/` — delete while unreferenced (permission: `inventory.brand.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- `name`, `slug`, `logo` (file: JPEG/PNG/WEBP, ≤ 2 MB, ≤ 40 megapixels, content-validated), `description`, `meta_title` (≤ 70), `meta_description` (≤ 160), `is_active`
**Returns:** list[Brand (admin)] (unpaginated) | Brand (admin).
**Requires state:** an administrator token; delete additionally requires no product references the brand.
**Side effects:** audit event per write; deactivating a brand also 404s its public logo endpoint. An uploaded logo is stored re-encoded without metadata (EXIF, GPS) under a generated name. Replacing a logo, or removing it with `logo: null`, deletes the previous file from storage once the update commits. Deleting the brand deletes its logo file too; a refused delete keeps it.
**Errors:**
- `INVENTORY_BRAND_IN_USE` (409) — delete while products reference it.
- `VALIDATION_ERROR` (400) — rejected logo file (size/format/undecodable).

### Product types — `/api/v1/inventory/product-types/`

**Use it when:** an administrator defines what kinds of thing the store sells, before attaching attributes.
**Methods:**
- `GET /api/v1/inventory/product-types/` (permission: `inventory.product_type.list`, risk: low)
- `POST /api/v1/inventory/product-types/` (permission: `inventory.product_type.create`, risk: medium)
- `GET /api/v1/inventory/product-types/<id>/` — one record, same shape as a list row (permission: `inventory.product_type.read`, risk: low)
- `PATCH /api/v1/inventory/product-types/<id>/` (permission: `inventory.product_type.update`, risk: medium)
- `DELETE /api/v1/inventory/product-types/<id>/` (permission: `inventory.product_type.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- `name`, `description`
**Returns:** list[ProductType] (unpaginated) | ProductType.
**Requires state:** an administrator token; delete requires no category, attribute, or product references the type.
**Side effects:** audit event per write.
**Notes:**
- Admin-facing only — never exposed on the storefront.
**Errors:**
- `INVENTORY_PRODUCT_TYPE_IN_USE` (409) — delete while referenced.

### Attributes — `/api/v1/inventory/attributes/`

**Use it when:** an administrator defines a product type's typed axes (facets and variant axes).
**Methods:**
- `GET /api/v1/inventory/attributes/` — optionally `?product_type=<id>` (permission: `inventory.attribute.list`, risk: low)
- `POST /api/v1/inventory/attributes/` (permission: `inventory.attribute.create`, risk: medium)
- `GET /api/v1/inventory/attributes/<id>/` — one record, same shape as a list row (permission: `inventory.attribute.read`, risk: low)
- `PATCH /api/v1/inventory/attributes/<id>/` (permission: `inventory.attribute.update`, risk: medium)
- `DELETE /api/v1/inventory/attributes/<id>/` (permission: `inventory.attribute.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- `product_type`, `name`, `code` (ASCII snake_case, unique per type), `value_type`, `unit`, `is_filterable`, `is_variant_axis`, `display_as` (`text` default, or `swatch`), `display_order`
**Returns:** list[Attribute] (unpaginated) | Attribute.
**Requires state:** an administrator token; the `product_type` must exist.
**Side effects:** audit event per write.
**Notes:**
- `value_type` is immutable once any value exists; `product_type` and `is_variant_axis` are immutable while any product or variant uses one of its values.
- `display_as` may change at any time, and the storefront follows within its one-minute cache. `swatch` is accepted on any attribute, but cards and the variant picker draw swatches only for a variant axis; facets show the dots for any filterable attribute.
**Errors:**
- `VALIDATION_ERROR` (400) — `display_as` other than `text` or `swatch` (key `display_as`).
- `INVENTORY_ATTRIBUTE_TYPE_LOCKED` (400) — `value_type` change after values exist.
- `INVENTORY_ATTRIBUTE_IN_USE` (409) — delete while values reference it, or a `product_type`/`is_variant_axis` change while products or variants use its values.

### Attribute values — `/api/v1/inventory/attribute-values/`

**Use it when:** an administrator maintains an attribute's allowed values (the facet options and variant coordinates).
**Methods:**
- `GET /api/v1/inventory/attribute-values/` — optionally `?attribute=<id>` (permission: `inventory.attribute_value.list`, risk: low)
- `POST /api/v1/inventory/attribute-values/` (permission: `inventory.attribute_value.create`, risk: medium)
- `GET /api/v1/inventory/attribute-values/<id>/` — one record, same shape as a list row (permission: `inventory.attribute_value.read`, risk: low)
- `PATCH /api/v1/inventory/attribute-values/<id>/` (permission: `inventory.attribute_value.update`, risk: medium)
- `DELETE /api/v1/inventory/attribute-values/<id>/` (permission: `inventory.attribute_value.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- `attribute`, `value_text`, `swatch_hex` (optional; exactly `#` and six hex digits in either case, stored uppercase; `""` clears it; `null`, `#FFF` and `rgb()` are refused), `display_order` (`value_number` is server-derived, read-only)
**Returns:** list[AttributeValue] (unpaginated) | AttributeValue.
**Requires state:** an administrator token; the `attribute` must exist; moving a value to another `attribute` requires that no product or variant uses it.
**Side effects:** audit event per write.
**Notes:**
- Sending `attribute` re-validates the value (sent or stored `value_text`) against the new attribute and re-derives `value_number` from it.
**Errors:**
- `VALIDATION_ERROR` (400) — `swatch_hex` not in the form `#RRGGBB` (key `swatch_hex`).
- `INVENTORY_ATTRIBUTE_VALUE_INVALID` (400) — `value_text` does not parse as the (new) attribute's `value_type` (or is not `true`/`false` for boolean).
- `INVENTORY_ATTRIBUTE_VALUE_IN_USE` (409) — delete while product/variant links reference it, or a move of such a value to another attribute.

### Products (admin) — `/api/v1/inventory/products/`

**Use it when:** staff manage the catalogue: the product-list table and the product editor's Basics tab.
**Methods:**
- `GET /api/v1/inventory/products/` — paginated, all statuses; filters `?status=`, `?category=<id>` (with descendants), `?brand=<id>`, `?q=` (name or SKU), `?featured=`; `?ordering=` (§3) (permission: `inventory.product.list`, risk: low)
- `POST /api/v1/inventory/products/` — create a draft (permission: `inventory.product.create`, risk: medium)
- `GET /api/v1/inventory/products/<id>/` — full admin detail (permission: `inventory.product.read`, risk: low)
- `PATCH /api/v1/inventory/products/<id>/` — update basics/SEO/tags (permission: `inventory.product.update`, risk: medium)
- `DELETE /api/v1/inventory/products/<id>/` — hard-delete a never-published draft (permission: `inventory.product.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- create/update: `name`, `slug`, `brand`, `category`, `short_description`, `description`, `tags` (≤ 20 strings, each ≤ 30 chars, lowercased), `warranty_months`, `warranty_note`, `release_year` (1990–2100), `is_featured`, `meta_title`, `meta_description`, `video_url` (empty or an `https://` link, ≤ 500)
**Returns:** paginated list[ProductAdminRow] | ProductAdminDetail (create, read, update); delete returns a message-only envelope.
**Requires state:** an administrator token; the `category` must be a leaf (bound to a product type); delete requires `status=draft`, never published, and no stock movements anywhere on its variants.
**Side effects:** audit event per write; `product_type` is auto-copied from the category; `created_by` auto-set; draft delete removes the product's image files from storage once it commits; a category move that changes the product type deletes the product attribute links of the old type (re-set them with the attribute-links endpoint).
**Notes:**
- `status` is not writable here — use the publish/archive endpoints.
- A category move re-copies `product_type` and is refused while variants carry attribute coordinates of the old type.
**Errors:**
- `INVENTORY_PRODUCT_CATEGORY_INVALID` (400) — category is not a leaf, or type-incompatible move.
- `INVENTORY_PRODUCT_DELETE_BLOCKED` (400) — delete of anything but a never-published, movement-free draft, or of a draft that a review or order line still references.
- `VALIDATION_ERROR` (400) — list: unknown `status` or `ordering`, a `featured` that is not a boolean, a NUL character in `q`.

### Product publish / archive — `/api/v1/inventory/products/<id>/publish/`, `…/archive/`

**Use it when:** staff put a finished product on the storefront, or take it off without losing it.
**Methods:**
- `POST /api/v1/inventory/products/<id>/publish/` — `draft`/`archived` → `published` (permission: `inventory.product.publish`, risk: medium)
- `POST /api/v1/inventory/products/<id>/archive/` — `published` → `archived` (permission: `inventory.product.archive`, risk: high)
**Send (create/update):** none (empty body).
**Returns:** ProductAdminDetail with the new `status`.
**Requires state:** publish requires ≥ 1 active variant AND ≥ 1 image on the product; archive requires `status=published`.
**Side effects:** audit event; the product appears on / disappears from every public surface immediately; first publish sets `published_at` (never reset afterwards).
**Errors:**
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400) — publish without an active variant or image; the message lists every blocker.
- `INVENTORY_PRODUCT_STATUS_INVALID` (400) — publish an already-published product, or archive a non-published one.

### Product specifications — `/api/v1/inventory/products/<id>/specifications/`

**Use it when:** staff edit the structured spec sheet in the product editor's Specifications tab.
**Methods:**
- `PUT /api/v1/inventory/products/<id>/specifications/` — replace the sheet wholesale (permission: `inventory.product.set_specifications`, risk: medium)
**Send (create/update):**
- a bare JSON **array** of rows: `group` (≤ 100), `label` (≤ 150), `value` (≤ 500) — plain text only
**Returns:** ProductAdminDetail.
**Requires state:** an administrator token; the product must exist.
**Side effects:** the previous sheet is deleted and rebuilt (`display_order` from array position); audit event.
**Errors:**
- `INVENTORY_PRODUCT_SPEC_DUPLICATE` (400) — the payload repeats a `group`+`label` pair.

### Product attribute links — `/api/v1/inventory/products/<id>/attributes/`

**Use it when:** staff set the product-wide filterable facts (non-variant-axis values) in the Attributes tab.
**Methods:**
- `PUT /api/v1/inventory/products/<id>/attributes/` — replace the links wholesale (permission: `inventory.product.set_attributes`, risk: medium)
**Send (create/update):**
- `attribute_value_ids`: array of AttributeValue UUIDs
**Returns:** ProductAdminDetail.
**Requires state:** an administrator token; every element must be a UUID string, and every id must exist, belong to the product's type, and not be a variant-axis attribute.
**Side effects:** previous links replaced; audit event; the values immediately drive public attribute facets.
**Errors:**
- `VALIDATION_ERROR` (400) — not a list, an element that is not a UUID string, an id does not exist, or a body that is not a JSON object.
- `INVENTORY_VARIANT_COORDINATES_INVALID` (400) — wrong product type, or a variant-axis value (set those on variants).

### Related product links — `/api/v1/inventory/products/<id>/related/`, `/api/v1/inventory/related/<link_id>/`

**Use it when:** staff curate the cross-sell strip in the product editor's Related tab.
**Methods:**
- `POST /api/v1/inventory/products/<id>/related/` — link (permission: `inventory.related_product.create`, risk: low)
- `DELETE /api/v1/inventory/related/<link_id>/` — unlink; the id is the **link's**, from the admin detail's `related[].link_id` (permission: `inventory.related_product.delete`, risk: low)
**Send (create/update):**
- create: `to_product` (UUID), `relation` (`accessory`|`similar`, default `similar`)
**Returns:** RelatedLink (admin); delete returns a message-only envelope.
**Requires state:** an administrator token; both products must exist.
**Side effects:** audit event; the link shows on the storefront detail's related strip only while the target is published (one-directional: only the `from` side shows it).
**Errors:**
- `INVENTORY_RELATED_SELF_LINK` (400) — a product linked to itself.
- `INVENTORY_RELATED_DUPLICATE` (400) — the pair is already linked.
- `VALIDATION_ERROR` (400) — `to_product` missing or not a UUID, or `relation` not `accessory`/`similar` (per field).
- `NOT_FOUND` (404) — a well-formed `to_product` that does not exist.

### Variants — `/api/v1/inventory/products/<id>/variants/`, `/api/v1/inventory/variants/<id>/`

**Use it when:** staff manage a product's purchasable SKUs in the editor's Variants grid, or pick a SKU anywhere in the portal (order-line picker, stock pickers, the offers screen).
**Methods:**
- `GET /api/v1/inventory/variants/` — every variant, paginated; `?q=`, `?active=`, `?product_status=`, `?on_offer=` (§3) (permission: `inventory.variant.list`, risk: low)
- `GET /api/v1/inventory/variants/<id>/` — one variant (permission: `inventory.variant.read`, risk: low)
- `POST /api/v1/inventory/products/<id>/variants/` — create (permission: `inventory.variant.create`, risk: medium)
- `PATCH /api/v1/inventory/variants/<id>/` — update (permission: `inventory.variant.update`, risk: medium)
- `DELETE /api/v1/inventory/variants/<id>/` — hard-delete while unreferenced (permission: `inventory.variant.delete`, risk: high) — **superadmin only**
**Send (create/update):**
- `sku` (uppercased server-side, and unique whatever case you send: `mba-m3` is taken when `MBA-M3` exists), `name_suffix`, `price` (> 0), `compare_at_price` (> `price` when set), `cost_price`, `low_stock_threshold`, `is_default`, `is_active`, `barcode`, `weight_grams`, `attribute_value_ids` (variant-axis coordinates; on update, replaces wholesale when present)
**Returns:** paginated list[VariantAdmin] (list) | VariantAdmin.
**Requires state:** an administrator token; the product must exist; coordinate values must be variant-axis attributes of the product's type, one value per axis, combination unique within the product. The empty combination counts: a product can have only one variant created without `attribute_value_ids`. Delete requires no stock history and no external references. On a **published** product, deactivating or deleting the last active variant is refused, and so is deleting a variant whose bound images are the product's last ones — archive the product first.
**Side effects:** audit event; the first variant of a product is forced `is_default=true`; setting `is_default=true` later demotes the previous default; deactivating the default (or creating an inactive default) moves the flag to the oldest active variant, and deleting the default moves it to the oldest remaining one, active first; deleting a variant deletes its bound images and their files (the primary moves to the lowest-ordered survivor); `stock_cached` starts at 0 and only ever changes through stock movements.
**Notes:**
- Public availability derives from `stock_cached` vs `low_stock_threshold`; deactivating (`is_active=false`) removes the variant from the storefront without deleting history.
- List `?q=` must not contain a NUL character.
**Errors:**
- `INVENTORY_VARIANT_COORDINATES_INVALID` (400) — non-axis attribute, wrong type, or a duplicated axis.
- `INVENTORY_VARIANT_COORDINATES_TAKEN` (400) — another variant already uses that combination, including a second variant with no coordinates.
- `INVENTORY_VARIANT_DELETE_BLOCKED` (409) — stock history or a protected reference blocks the delete; deactivate instead.
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400) — update/delete would leave a published product without an active variant, or delete would leave it without an image.
- `VALIDATION_ERROR` (400) — including a taken SKU in any case, also when another request took it a moment earlier (`error.details.sku`).

### Product images — `/api/v1/inventory/products/<id>/images/`, `/api/v1/inventory/images/<id>/`

**Use it when:** staff manage the gallery in the editor's Images tab.
**Methods:**
- `POST /api/v1/inventory/products/<id>/images/` — upload, multipart (permission: `inventory.image.create`, risk: medium)
- `PATCH /api/v1/inventory/images/<id>/` — metadata only (permission: `inventory.image.update`, risk: low)
- `DELETE /api/v1/inventory/images/<id>/` — remove row + file bytes (permission: `inventory.image.delete`, risk: medium)
**Send (create/update):**
- upload: `image` (file: JPEG/PNG/WEBP, ≤ 5 MB, ≤ 40 megapixels, content-validated by decoding), `alt_text` (required), `variant` (optional), `display_order`, `is_primary`
- update: `alt_text`, `display_order`, `is_primary` — the file itself is immutable (delete + re-upload to replace)
**Returns:** Image; delete returns a message-only envelope.
**Requires state:** an administrator token; the product must exist; an attached `variant` must belong to the same product; delete requires the product is not published-with-only-this-image.
**Side effects:** audit event; the first image is forced `is_primary=true`; a new primary demotes the old; deleting the primary auto-promotes the lowest-ordered survivor; deletion removes the stored file bytes once it commits. An upload is stored re-encoded in its own format without metadata (EXIF such as GPS position and camera, XMP, comments), with the photo's EXIF orientation applied to the pixels, under a `<uuid>.<ext>` name for its detected format.
**Errors:**
- `INVENTORY_IMAGE_VARIANT_MISMATCH` (400) — the variant belongs to a different product.
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400) — deleting a published product's last image.
- `VALIDATION_ERROR` (400) — oversize, undecodable, or unsupported-format file.

### Stock movements — `/api/v1/inventory/variants/<id>/stock-movements/`

**Use it when:** staff receive goods, correct counts, or review a variant's ledger in the Stock screen.
**Methods:**
- `GET /api/v1/inventory/variants/<id>/stock-movements/` — paginated ledger, newest first; `?reason=`, `?date_from=`, `?date_to=` (§3) (permission: `inventory.stock_movement.list`, risk: low)
- `POST /api/v1/inventory/variants/<id>/stock-movements/` — append one row (permission: `inventory.stock_movement.create`, risk: high)
**Send (create/update):**
- create: `quantity` (signed int ≠ 0), `reason` (`initial`|`goods_received`|`correction`|`damage` — `sale`/`cancellation_return` rejected, order-driven only), `reference`, `note`
**Returns:** paginated list[StockMovement] | StockMovement (201).
**Requires state:** an administrator token; the variant must exist; a consuming (negative) movement requires enough stock on hand.
**Side effects:** the variant's `stock_cached` updates in the same transaction (row-locked, oversell-guarded), so availability changes everywhere at once; staff writes emit an audit event (order-driven system writes do not).
**Notes:**
- Append-only: no update or delete exists by design — corrections are new `correction` rows.
**Errors:**
- `INVENTORY_STOCK_QUANTITY_INVALID` (400) — quantity is 0.
- `INVENTORY_STOCK_INSUFFICIENT` (409) — would take stock below 0; the message states on-hand vs requested.
- `VALIDATION_ERROR` (400) — a reserved `reason` (`sale`/`cancellation_return`) or unknown value.

### Low stock — `/api/v1/inventory/variants/low-stock/`

**Use it when:** the admin Stock screen's low-stock dashboard/alert list.
**Methods:**
- `GET /api/v1/inventory/variants/low-stock/` — paginated, lowest stock first (permission: `inventory.variant.low_stock`, risk: low)
**Send (create/update):** none.
**Returns:** paginated list[VariantAdmin] (each row carries `product_id`/`product_name`).
**Requires state:** an administrator token. Covers only active variants of published products at/below their `low_stock_threshold`.
**Side effects:** none.
**Errors:** none beyond the global auth failures.

### Storefront navigation — `/api/v1/inventory/public/navigation/` — **PUBLIC**

**Use it when:** rendering the store's header/menu — departments with their category trees.
**Methods:**
- `GET /api/v1/inventory/public/navigation/` — no auth; throttle `storefront_read` (permission: `inventory.storefront.navigation`, risk: low)
**Send (create/update):** none.
**Returns:** list[NavDepartment] (unpaginated) — active departments and active categories only.
**Requires state:** none.
**Side effects:** none.
**Errors:** none beyond `RATE_LIMIT_EXCEEDED` (429).

### Storefront brands — `/api/v1/inventory/public/brands/` — **PUBLIC**

**Use it when:** a brand strip/filter source on the storefront.
**Methods:**
- `GET /api/v1/inventory/public/brands/` — no auth; throttle `storefront_read` (permission: `inventory.storefront.brands`, risk: low)
**Send (create/update):** none.
**Returns:** list[BrandPublic] (unpaginated) — active brands only.
**Requires state:** none.
**Side effects:** none.
**Errors:** none beyond `RATE_LIMIT_EXCEEDED` (429).

### Storefront brand — `/api/v1/inventory/public/brands/<slug>/` — **PUBLIC**

**Use it when:** the header of a brand's filtered listing (`?brands=<slug>`): name, logo and description.
**Methods:**
- `GET /api/v1/inventory/public/brands/<slug>/` — no auth; throttle `storefront_read` (permission: `inventory.storefront.brand_detail`, risk: low)
**Send (create/update):** none.
**Returns:** BrandPublic.
**Requires state:** an **active** brand with that slug.
**Side effects:** none.
**Notes:**
- A successful response carries `Cache-Control: public, max-age=60` (§3).
**Errors:**
- `NOT_FOUND` (404) — no brand with that slug, or it is inactive.

### Storefront product listing — `/api/v1/inventory/public/products/` — **PUBLIC**

**Use it when:** the category listing page, the search results page and a collection page's product grid — one endpoint serves all three.
**Methods:**
- `GET /api/v1/inventory/public/products/` — no auth; throttle `storefront_read`, plus `storefront_search` when `q` is sent; paginated (permission: `inventory.storefront.browse`, risk: low)
**Send (create/update):** none — filters are the query params in §3 (`collection`, `category`, `department`, `brands`, `price_min`/`price_max`, `in_stock`, `featured`, `on_sale`, `release_year`/`release_year_min`/`release_years`, `values`, `attr.<code>_min`/`_max`, `q`, `ordering`, `include_facets`).
**Returns:** paginated list[ProductCard]; with `include_facets=true`, **Facets** under `meta.facets`.
**Requires state:** none — published products under an active brand, an active category and an active department only; an empty result is valid. With `collection`, that collection must be live `(cross-module: content)`.
**Side effects:** none.
**Notes:**
- Attribute facets appear when the listing has one product type: from `?category=`, or when every result shares a type (a search for "thinkpad"). Brand and price facets always compute. Counts are disjunctive (§4 Facets).
- Numeric attributes also take ranges: `?attr.<code>_min=` / `?attr.<code>_max=` (§3), e.g. "16 GB or more" is `?attr.ram_min=16`.
- A sale strip is `?on_sale=true&ordering=discount`: every row's card shows a strike-through (`compare_at_price` above `price`), biggest cut first.
- Each card carries `deal` (§4) when a live campaign covers its variant. A time-boxed deals strip comes from the promotions module (`/api/v1/promotions/public/campaigns/`), not from `on_sale`, which reads only `compare_at_price`.
- A collection page's grid is `?collection=<slug>`: the admin's order by default ("Featured order"), any other `ordering` on request; keep `collection` on every filter change. The collection's header comes from the content module (`/api/v1/content/public/collections/<slug>/`).
- A successful response carries `Cache-Control: public, max-age=60` (§3).
**Errors:**
- `VALIDATION_ERROR` (400) — unknown or not-live `collection`, `ordering=curated` without `collection`, unknown category or department slug, a boolean param (`in_stock`, `featured`, `on_sale`, `include_facets`) other than `true`/`false`/`1`/`0`, a NUL character in a text param, `q` over 200 characters, a year that is not four digits (or a bad or eleventh entry in `release_years`), bad or out-of-range price bound, malformed `values` or more than 50 ids, unknown `ordering`, or a bad attribute range (keys `attr.<code>_min`/`_max`, `attr.<code>`, `attr` — §3); per-field messages in `error.details`.

### Storefront product detail — `/api/v1/inventory/public/products/<slug>/` — **PUBLIC**

**Use it when:** the product detail page: gallery, variant picker, spec sheet, related strip.
**Methods:**
- `GET /api/v1/inventory/public/products/<slug>/` — no auth; throttle `storefront_read` (permission: `inventory.storefront.detail`, risk: low)
**Send (create/update):** none.
**Returns:** ProductDetailPublic.
**Requires state:** a **published** product with that slug, under an active brand, an active category and an active department — drafts, archived products and products under an inactive brand, category or department 404 here. `related` lists only products that meet the same rule.
**Side effects:** none.
**Errors:**
- `NOT_FOUND` (404) — no such product on the storefront.

### Product view beacon — `/api/v1/inventory/public/products/<slug>/view/` — **PUBLIC**

**Use it when:** the product detail page has opened in a browser — once per page open, after the detail GET succeeded. It feeds the admin trading report's "product views" figure.
**Methods:**
- `POST /api/v1/inventory/public/products/<slug>/view/` — no auth; throttle `storefront_view` (permission: `inventory.storefront.record_view`, risk: low)
**Send (create/update):** no body.
**Returns:** the standard envelope, 200, `data: {}`, `message: "View recorded."`.
**Requires state:** a **published** product with that slug, under an active brand, an active category and an active department.
**Side effects:** adds one to that product's count for the current Nepal-time day. Nothing about the caller is read or stored — no customer, session, IP or device — and a token, if sent, changes nothing. Consumed by the orders trading report (`orders.report.trading`, `product_views`).
**Notes:**
- Fire and forget: do not block rendering on it, do not retry it, and ignore its failures.
- Do not call it from server-side prefetching, link previews or back/forward cache restores; each call is counted as a view.
**Errors:**
- `NOT_FOUND` (404) — no such product on the storefront; nothing is counted.
- `RATE_LIMIT_EXCEEDED` (429) — the caller's IP passed 30 per minute; that view is not counted.

### Search autocomplete — `/api/v1/inventory/public/search/autocomplete/` — **PUBLIC**

**Use it when:** the search box's suggestion dropdown, per keystroke (debounced — the scope is 60/minute/IP).
**Methods:**
- `GET /api/v1/inventory/public/search/autocomplete/?q=<term>` — no auth; throttle `storefront_search` (permission: `inventory.storefront.autocomplete`, risk: low)
**Send (create/update):** none.
**Returns:** Autocomplete — up to 10 product suggestions (the same products the listing shows) whose name contains `q`, alphabetical, or, when none does, the closest names by typo-tolerant match, best first; plus up to 5 active categories and 5 active brands whose name contains `q`. `q` under 2 characters returns all three lists empty (200).
**Requires state:** none.
**Side effects:** none.
**Errors:**
- `VALIDATION_ERROR` (400) — `q` over 200 characters or containing a NUL character (`error.details.q`).
- `RATE_LIMIT_EXCEEDED` (429).

### Media files — `/api/v1/inventory/images/<id>/file/`, `/api/v1/inventory/brands/<id>/logo/`, `/api/v1/inventory/categories/<id>/image/` — **PUBLIC**

**Use it when:** rendering any image the JSON referenced — every `url`/`logo_url`/`image_url`/`primary_image.url` points here.
**Methods:**
- `GET /api/v1/inventory/images/<id>/file/` — product image bytes (permission: `inventory.image.file`, risk: low). Public for products the storefront shows (published, under an active brand, category and department); **an `is_staff` Bearer token may additionally fetch any other product's images** (admin editor preview) — the public cannot distinguish those from absent. Any other token (a customer's, an expired one) is ignored, not refused.
- `GET /api/v1/inventory/brands/<id>/logo/` — brand logo bytes (permission: `inventory.brand.logo`, risk: low)
- `GET /api/v1/inventory/categories/<id>/image/` — category header image bytes (permission: `inventory.category.image`, risk: low); a staff session may preview an inactive category's
**Send (create/update):** none — product images only: optional `?w=320|640|1024`.
**Returns:** raw file bytes — **not** the JSON envelope — with `Cache-Control: public, max-age=86400`; a staff preview of an image the storefront does not show (a draft's, an inactive brand's or category's) carries `Cache-Control: private, no-store` instead. Throttle `storefront_media` (600/minute/IP).
**Requires state:** image: the storefront must show the owning product (published, under an active brand, category and department); logo: the brand must be active and have a logo; category image: the category must be active and have an image.
**Side effects:** none.
**Errors:**
- `NOT_FOUND` (404) — unknown id, a product the storefront does not show, an inactive brand or category, or no logo or image.
- `VALIDATION_ERROR` (400, JSON envelope) — product image `w` other than 320, 640 or 1024.
**Notes:**
- `?w=320|640|1024` returns a WebP copy that wide (`Content-Type: image/webp`), or the original when it is not wider than that. Use it for grids (`srcset` with the three widths); keep the bare URL for the zoomable gallery.

## 8. Flows

**Build the catalogue (administrator)**
1. `POST /api/v1/inventory/departments/` → `department_id`; `POST /api/v1/inventory/categories/` (leaf bound to a `product_type`) → `category_id`; `POST /api/v1/inventory/brands/` → `brand_id`.
2. `POST /api/v1/inventory/product-types/` → `type_id`; `POST /api/v1/inventory/attributes/` (e.g. `ram`, integer, `is_variant_axis=true`) → `attribute_id`; `POST /api/v1/inventory/attribute-values/` per allowed value → `value_id`s.
3. `POST /api/v1/inventory/products/` (draft) → `product_id`.
   - Failure `INVENTORY_PRODUCT_CATEGORY_INVALID` → pick a category bound to a product type.
4. `POST /api/v1/inventory/products/<product_id>/variants/` with `sku`, `price`, `attribute_value_ids` → `variant_id`.
   - Failure `INVENTORY_VARIANT_COORDINATES_TAKEN` → that combination exists; change the coordinates.
5. `PUT /api/v1/inventory/products/<product_id>/specifications/`; `PUT …/attributes/`; `POST …/images/` (multipart) → gallery.
6. `POST /api/v1/inventory/variants/<variant_id>/stock-movements/` with `reason=initial` → opening stock.
7. `POST /api/v1/inventory/products/<product_id>/publish/` → live on the storefront.
   - Failure `INVENTORY_PRODUCT_PUBLISH_BLOCKED` → add the missing active variant or image, retry.

**Receive stock (staff)**
1. `GET /api/v1/inventory/products/?q=<sku>` → find the product/variant.
2. `POST /api/v1/inventory/variants/<variant_id>/stock-movements/` `{ quantity: +N, reason: "goods_received", note }`.
   - Failure `INVENTORY_STOCK_INSUFFICIENT` (only on negative corrections) → recount; the ledger never goes below zero.
3. `GET /api/v1/inventory/variants/low-stock/` → confirm the variant left the low-stock list.

**Shop the catalogue (anonymous visitor)**
1. `GET /api/v1/inventory/public/navigation/` → departments + category tree; `GET /api/v1/inventory/public/brands/` → brand strip.
2. `GET /api/v1/inventory/public/products/?category=<slug>&include_facets=true` → cards + facet panel; refine with `brands`/`price_min`/`price_max`/`in_stock`/`values`/`ordering`.
   - Failure `VALIDATION_ERROR` → fix the offending param from `error.details`.
3. `GET /api/v1/inventory/public/products/<slug>/` → detail: variant picker from `variants[].coordinates`, gallery from `images`, spec accordion, related strip.
   - Then, without waiting: `POST /api/v1/inventory/public/products/<slug>/view/` → counts the view; ignore any failure.
4. Render images via `GET /api/v1/inventory/images/<id>/file/` (and brand logos via the logo endpoint).

**Search (anonymous visitor)**
1. Per keystroke (≥ 2 chars, debounced): `GET /api/v1/inventory/public/search/autocomplete/?q=<term>` → `{ products, categories, brands }`; link each by its `slug`.
2. On submit: `GET /api/v1/inventory/public/products/?q=<term>&include_facets=true` → the same listing shell as browsing, with facets.

## 9. Gaps

- **Permission keys are descriptive, not enforced.** The real gate on every admin endpoint is `is_authenticated` + `is_staff`; the `inventory.*` keys describe the surface for the policy registry. The one per-tier split is the eight structural deletes, which are superadmin-only (`requires_superadmin`). Every other admin endpoint is open to superadmin and admin alike. Enforcing keys per endpoint is an authorization change (`CLAUDE.md` §28 item 5) that needs its own approved session.
- **No machine-readable request-body schemas.** Writable fields are listed in §7 prose; the registry export/OpenAPI artifacts cover routes and methods, not body shapes. Generating them for every app is a separate, large effort.
- **Existing media keep their metadata.** Stripping and generated names apply to uploads from 2026-09-27; earlier files are not rewritten until replaced.
- **Image URLs are relative paths.** Every `url`/`logo_url` is origin-less (`/api/v1/inventory/…`); the consumer must prefix its API origin. Publicly, bytes are only reachable while the storefront shows the owning product / the brand or category is active; an `is_staff` token may fetch any (admin preview).
- **Some failures use generic codes.** Missing products and variants return `NOT_FOUND` (404), and a taken SKU or slug and a rejected image file return `VALIDATION_ERROR` (400) with the field in `error.details`. There is no `INVENTORY_*` code for these cases; every `INVENTORY_*` code listed in §7 is raised.
- **Facets need one product type.** A listing whose results span several product types (a broad search such as "usb") gets brand and price facets only: attributes of different types are not comparable.
- **CORS and the base URL are deployment configuration**, not part of this contract — obtain allowed origins and the host from whoever runs the backend.
- **An out-of-range `?page=` returns the generic `NOT_FOUND` (404)** (DRF paginator behaviour), not an empty page. Every paginated endpoint in the project behaves this way; changing it would break clients that rely on it (`CLAUDE.md` §29).
- **Money input** is accepted as a decimal string or JSON number; responses always serialize strings. Send strings to avoid client float damage.
- **Variant-axis coverage is not enforced on create** — a variant may omit an axis (its `coordinates_key` simply reflects the values given); duplicate combinations are what is rejected, the empty one included. Complete coordinates are a client-side authoring concern for now.
- On the public listing, `ordering=featured` sorts featured first then newest; `ordering=name` is plain alphabetical.
- **Sales figures are not on inventory rows.** Units sold and revenue for products and brands come from the orders module's report endpoints (`/api/v1/orders/admin/reports/products/`, `…/products/<id>/`, `…/brands/`), not from ProductAdminRow or Brand.
- **Card swatches stop at six, silently.** `swatches` carries at most six values and no total; the product detail's `variants[].coordinates` carry every one. Render a "+ more" from the detail, not the card.
- **Colour is a swatch only as a variant axis.** A colour recorded as a product-level value (detail `attributes[]`) is plain text with no `swatch_hex`; staff who want dots on cards must model colour as an axis.
- **No discount figure.** Cards carry `price` and `compare_at_price` only; compute the badge as `1 − price ÷ compare_at_price` on the client. `on_sale` and `ordering=discount` look only at the card's variant, so a product discounted only on another variant is not on sale.
- **Coordinates carry no value id.** A picker cannot link a coordinate straight to `?values=`; card `swatches` and facet values do carry ids.
- **Product views are page opens, not people.** The beacon keeps no identity, so one visitor opening a page five times counts five, up to the 30-per-minute-per-IP throttle. Shoppers behind one shared IP share that limit.
