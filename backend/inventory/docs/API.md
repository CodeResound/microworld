# API Documentation — Inventory

**Owner app:** `inventory`
**Version:** 1.16.3
**Status:** Active
**Created:** 2026-08-18
**Base prefix:** `/api/v1/inventory/`
**Auth:** Admin endpoints: Bearer access token AND `is_staff` — interim access pattern (`CLAUDE.md` §9). **The eight structural deletes are superadmin-only** (`department`, `category`, `brand`, `product_type`, `attribute`, `attribute_value`, `product`, `variant`): an admin receives `PERMISSION_DENIED` (403). Image delete and related-product unlink stay with admin as routine upkeep. Public storefront endpoints: no auth (`AllowAny`, no authentication class, so a sent token is ignored rather than refused), explicitly documented as public per endpoint below; the two media routes (§13) additionally recognise a staff session.
**Throttle:** Admin endpoints: project defaults (`AnonRateThrottle`/`UserRateThrottle`). Public endpoints: `ScopedRateThrottle` — scope `storefront_read` (120/minute/IP) on navigation/brands/listing/detail, `storefront_search` (60/minute/IP) on autocomplete **and** on every listing request that carries `q` (in addition to `storefront_read`; `views.ListingSearchThrottle`), `storefront_media` (600/minute/IP) on the three media streams (§13), `storefront_view` (30/minute/IP) on the product-view beacon.
**Access level:** Mixed — staff-only admin surface (with eight superadmin-only deletes) + public read-only storefront surface.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial API docs for the inventory rebuild — 51 endpoints: taxonomy CRUD, product/variant/image/stock admin, public storefront |
| 1.0.1 | 2026-08-18 | AI (Claude Fable 5) | Staff (`is_staff`) may stream draft/archived products' images and inactive brands' logos (admin preview); public product detail now carries `meta_title`/`meta_description` for SSR/SEO; spec bulk-set rejects duplicate rows with `INVENTORY_PRODUCT_SPEC_DUPLICATE` (400) |
| 1.2.0 | 2026-08-18 | AI (Claude Opus 5) | The eight structural deletes are superadmin-only — an admin gets 403. Declared as `requires_superadmin` in `registry.py`, enforced by `core.permissions.require_superadmin`, and held in agreement by `core/policy_engine/tests/test_superadmin_enforcement.py` |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | Brand logo URLs carry `?v=<version>` (`core.media.versioned_media_url`, from `Brand.updated_at` in microseconds); the admin Brand row gains `logo_url` |
| 1.5.1 | 2026-09-26 | AI (Claude Opus 5.5) | §3: deleting a brand purges its logo file after commit |
| 1.7.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 7: §12.3 numeric attribute ranges `?attr.<code>_min=`/`_max=`; §12 successful public JSON reads carry `Cache-Control: public, max-age=60`; the listing's value grouping moved into a selector (`group_attribute_value_ids`) |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | §12.6 the public product-view beacon (ROADMAP.md §17 Phase 6), throttle `storefront_view`; §11.3 notes the daily stock-at-risk snapshot the trading report reads |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | §11: ledger rows carry `balance_after` (migration 0002, backfilled); `rebuild_stock_cache` now repairs it and runs each variant under the row lock |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | Admin-portal reads (additive; ROADMAP.md §16): §1.5 single-record GET for all six taxonomy resources; count fields on categories (§2), brands (§3) and attribute values (§6); §7.1 `?ordering=` and four row figures; §9.0 catalogue-wide variant list and §9.4 variant read; `product_id`/`product_name` on the admin variant shape; §11.1 ledger filters; §11.3 coordinates prefetch (an N+1 fixed); §3 `logo: null` removal, with the previous file purged on removal or replacement |
| 1.1.0 | 2026-08-18 | AI (Claude Opus 5) | Public listing §5.3: `price_min`/`price_max`/`in_stock` are now enforced against a single variant rather than across variants (they were three independent joins), and the rule is stated explicitly; query access pattern updated to the `Exists()` subquery |
| 1.8.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1: public routes set no authentication (`authentication_classes = []`), so a customer token is ignored instead of refused with 401; the two media routes use `OptionalStaffJWTAuthentication` (staff previews still work, other tokens are ignored). One visibility rule, `selectors.publicly_visible_q` (published, active brand, active category), now backs listing, detail, related, beacon and autocomplete — before, an inactive brand's products still listed. `q` falls back to trigram word similarity (≥ 0.5 on product or brand name) when its substring match finds nothing; `ordering` absent then means best match first |
| 1.9.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 2: §12.3 cards gain `default_variant`, `price_min`/`price_max` (active variants) and `rating_average`/`rating_count` (the rating copy); §12.4 variants gain `is_default` and `related` entries become full cards; §12.1/§12.2 categories and brands carry `description`; new §12.7 brand detail by slug; §12.5 autocomplete `data` becomes `{ products, categories, brands }` (was a list of names — changed in place, nothing released) |
| 1.10.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 3: §12.3 gains `department`, `on_sale`, `release_year`/`release_year_min`, `ordering=rating`/`popular`; facets are disjunctive, numeric attribute facets carry `min`/`max`, and a category-less listing gets attribute facets when every result shares a product type |
| 1.11.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 7: categories carry `image` / `image_url` (new §13.3 stream), `meta_title`, `meta_description`; brands carry `meta_title`, `meta_description`; products carry `video_url` (https only); §13.1 `?w=320|640|1024` serves WebP copies written at upload (backfill: `build_image_derivatives`); the §14 upload block covers category images and the copies |
| 1.14.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §19 Phase 1. §12.3 `on_sale` now means the card variant is discounted and in stock (changed in place, owner decision); new `ordering=discount`, `release_years` and the `release_years` facet; cards carry `swatches`. §12.4 coordinates carry `unit`, `display_as`, `swatch_hex`. §5 attributes take `display_as`; §6 values take `swatch_hex`. Cards everywhere use `selectors.card_variants_prefetch` (coordinates included), so swatches cost no query per card |
| 1.14.1 | 2026-12-08 | AI (Claude Opus 5.5) | §19.5 consumer review of `INTEGRATION.md`. §12.3 card `swatches` items gain `id` and `code`; facet attributes gain `display_as` and facet values `swatch_hex` (shape not yet released, changed in place); the price-filter sentence corrected (filters are per variant, not on `price_min`/`price_max`); `release_years` parsing stated |
| 1.16.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 4 (CON-1). §12.3 gains `collection` (a live content collection's products, through the collection-provider registry `selectors.register_collection_provider` / `collection_product_ids` that the content app fills) and `ordering=curated` (the collection's order; its default and valid only with `collection`). Additive |
| 1.15.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 1 (PRO-1). §12.3 cards and §12.4 variants carry `deal` (the live campaign deal on that variant, or null), read through the deal-provider registry `selectors.register_deal_provider` / `live_deals` that the promotions app fills; one extra query per response, not per card. `price` and every price filter and ordering keep the regular price |
| 1.13.0 | 2026-09-27 | AI (Claude Opus 5.5) | Integrity audit (`DEBUG_HISTORY.md` 2026-09-27). §13 media streams use their own `storefront_media` scope (600/minute/IP) and a staff preview of something the storefront does not show is `Cache-Control: private, no-store`; §12.3 a `q` search also spends `storefront_search`, tags match only tag text, and `in_stock`/`featured`/`on_sale`/`include_facets` reject values other than `true`/`false`/`1`/`0` (400). §14 uploads are re-encoded without metadata, orientation applied, and every file is stored under a UUID name with the detected format's extension. §2 a move counts the moved subtree's depth, and a category with children cannot change department. §5/§6 an attribute in use cannot change `product_type`/`is_variant_axis`, and a value in use cannot move (409 `*_IN_USE`); a moved value is validated against its new attribute. §7.1 `status`, `q`, `featured` validated (400); §7.4 a type-changing move drops the old type's product links; §7.5 a protected draft delete is `INVENTORY_PRODUCT_DELETE_BLOCKED`, not a 500; §7.9 and §8.1 validate the body in serializers (a missing or malformed `to_product` is 400, not 404). §9 the default stays on an active variant, a published product keeps an active variant and an image (`INVENTORY_PRODUCT_PUBLISH_BLOCKED` on deactivate/delete), a deleted variant's images are removed with their files, and a SKU taken concurrently is `VALIDATION_ERROR`. Files are purged only after the delete commits |
| 1.12.0 | 2026-09-27 | AI (Claude Opus 5.5) | Security hardening (`DEBUG_HISTORY.md` 2026-09-27). §12 visibility adds the department: a product under an inactive department leaves listing, detail, beacon, autocomplete and facets, and §13.1 streams an image only for a product the storefront shows. §12.3 caps: `values` ≤ 50 ids, `q` ≤ 200 characters, no NUL in `q`/`category`/`department`/`brands`, price bounds within the price column (≤ 9999999999.99), `attr.*` bounds within the value column; attribute groups are `Exists()` subqueries. §12.5 `q` capped likewise. §14 images over 40 megapixels are refused. §9.1 SKU uniqueness is checked after uppercasing; a second coordinate-less variant is `INVENTORY_VARIANT_COORDINATES_TAKEN`. §5/§6/§7.1 malformed UUID filters and §7.9 non-UUID ids are `VALIDATION_ERROR`. Every change turns a 500 into a documented 400 or narrows public results to the stated rule |
| 1.16.1 | 2026-12-08 | AI (Claude Opus 5.5) | §12.3 query access pattern: facets count every unfiltered attribute in one grouped query (ROADMAP.md §3.6); the default order has an index (§3.12). No contract change |
| 1.16.2 | 2026-12-08 | AI (Claude Opus 5.5) | Image validation lives in `core.media` (re-exported by `inventory.validators`); the storefront listing's query parameters are validated by `parse_public_listing_params` in the serializer layer (ROADMAP.md §11). No contract change |
| 1.16.3 | 2026-12-11 | AI (Claude Opus 5.5) | No HTTP contract change. §12.1 query access pattern: no price aggregate or `DISTINCT` on the listing (the price orderings use a correlated `MIN` subquery), the category subtree is an inline subquery; §13.1: the image stream reads its visibility gate with the row (one query) |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "...", "data": { ... }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "...", "message": "...", "details": {} }, "meta": {} }
```

**Paginated success** (`data` is a bare array; only the four endpoints marked "paginated" below use it — every other list endpoint returns an unpaginated bare array in `data`):
```json
{ "success": true, "message": "", "data": [ ... ], "meta": { "count": 100, "page": 1, "page_size": 20, "next": "…", "previous": null } }
```

**AI debugging notes (app-wide):**
- All business logic lives in `services.py`; views only translate. Domain errors (`InventoryError` subclasses) map onto the standard envelope in `views._domain_error`: `RecordInUseError` and `INVENTORY_STOCK_INSUFFICIENT` → HTTP 409, every other domain code → HTTP 400. Serializer failures surface as the generic `VALIDATION_ERROR` (400) with per-field messages in `error.details`.
- Missing records surface as the core generic `NOT_FOUND` (404); the app declares no per-resource not-found codes.
- Every consequential staff mutation emits one central audit event via the audit app's `record_event` service; a missing audit row does not mean the write failed.
- Public selectors only ever see `status=published` products and `is_active=True` variants/brands/departments/categories; admin selectors see everything. If a record "disappears" from a public endpoint, check its status/active flags first.
- User-entered text fields are Unicode-normalized on write (§39.2) via serializer `validate()`; slugs, attribute codes, and SKUs are ASCII-validated (§39.7).
- `ProductVariant.stock_cached` is derived ledger state — never written by any endpoint. If it drifts (e.g. after a bulk import), run `python manage.py rebuild_stock_cache`.

---

## File uploads & media (CLAUDE.md §14)

| Rule | Product images | Brand logos | Category images |
|------|----------------|-------------|-----------------|
| Allowed types | JPEG, PNG, WEBP | JPEG, PNG, WEBP | JPEG, PNG, WEBP |
| MIME validation | Pillow decode (`core.media.validate_image_upload`, re-exported by `inventory.validators`) — content is verified by decoding, never by filename extension | same | same |
| Max size | 5 MB (`IMAGE_MAX_BYTES`) | 2 MB (`LOGO_MAX_BYTES`) | 5 MB (`CATEGORY_IMAGE_MAX_BYTES`) |
| Max pixels | 40 megapixels, width × height (`IMAGE_MAX_PIXELS`), read from the file header before any decode; Pillow's decompression-bomb warning also rejects | same | same |
| Storage location | `MEDIA_ROOT/inventory/products/<product_id>/`, and beside each original its WebP copies `<name>_w320.webp`, `_w640.webp`, `_w1024.webp` (only the widths narrower than the original) | `MEDIA_ROOT/inventory/brands/` | `MEDIA_ROOT/inventory/categories/` |
| Filename rule | `<uuid4>.<ext>` (`models.product_image_path`) — the client's original filename and extension are never stored; `<ext>` is the detected format's (`jpg`/`png`/`webp`) | `<uuid4 hex>.<ext>` under the brands folder, same rule | `<uuid4 hex>.<ext>` under the categories folder, same rule |
| Metadata | Stripped: the original is re-encoded in its own format (`validators.sanitized_image_upload`: JPEG/WEBP quality 90, PNG lossless) after the EXIF orientation is applied to the pixels, so EXIF (GPS, camera, time), XMP, comments and PNG text never reach storage; the ICC colour profile is kept; an animated image keeps its first frame | same | same |
| Ownership | `ProductImage` row (FK product, optional FK variant); the WebP copies have no row — their names derive from the original's (`services.image_derivative_name`) | `Brand.logo` field | `Category.image` field |
| Access control | Upload/update/delete: staff-only. Read: public streaming endpoint (§13.1) — publicly for a product the storefront shows (published, under an active brand, category and department); any other additionally readable with an `is_staff` token (editor preview) | Upload via brand create/update (staff). Read: public streaming endpoint (§13.2) — active brands publicly; inactive additionally readable with an `is_staff` token | Upload via category create/update (staff). Read: public streaming endpoint (§13.3) — active categories publicly; inactive additionally readable with an `is_staff` token |
| Deletion rule | Image delete removes the row AND the file bytes and its WebP copies — the files after the delete commits (`services._purge_image_files_on_commit`); deleting a variant deletes its bound images the same way (§9.3); draft-product hard delete removes all its image files and copies after commit; a published product may never lose its last image (§10.3) | Logo replaced/cleared via brand update | Replaced/cleared via category update (`image: null`); the previous file and a deleted category's file are purged after commit |
| Checksum | Not required | Not required | Not required |

`MEDIA_ROOT` is never web-served (see the NOTE in `core/settings/base.py`); the three public streaming endpoints in §13 are the only read path.

**Existing files.** The metadata stripping and UUID naming apply to uploads from 2026-09-27 on. Files stored earlier are not rewritten: they keep their names and any metadata until replaced (re-upload the image, or send a new `logo`/`image`).

**Image widths (WebP copies).** After a product image upload commits, `services.build_image_derivatives` writes WebP copies 320, 640 and 1024 pixels wide (quality 80, EXIF orientation applied; only widths narrower than the original). A failed resize is logged and never fails the upload; the stream then serves the original, and `python manage.py build_image_derivatives` writes whatever is missing (run it once after upgrading to this release to cover existing images). An original over the 40-megapixel upload cap (a file stored before the cap) is never decoded: the service raises `OversizeImageError`, and the command reports it as skipped (`… ; N skipped; M failed.`) without failing the run. All serialized image URLs are relative paths to those endpoints.

---

## 1. Departments

Sections §1–§6 share one admin CRUD shape (implemented by a parameterized taxonomy view pair): unpaginated staff list at the collection path, create at the collection path, partial update and delete at `<pk>/`. Every resource also has a single-record GET at `<pk>/` (§1.5) that returns the same row shape as its list, counts included. Deletes are guarded: a PROTECT-referenced record returns the resource's `*_IN_USE` code with HTTP 409. Every write emits an audit event. The shared behavior is documented in full here (§1); §2–§6 document only their deltas.

### 1.1 List — `GET /api/v1/inventory/departments/`

**Policy key(s):** `inventory.department.list` (risk: low)
**Access:** staff (`is_staff`).
**Response:** unpaginated `data` = list of Department rows — `DATA_CONTRACT.md §1`. All departments, active and inactive, ordered by `display_order`, `name`.
**Error codes:** `AUTHENTICATION_REQUIRED` (401); `PERMISSION_DENIED` (403).

### 1.2 Create — `POST /api/v1/inventory/departments/`

**Policy key(s):** `inventory.department.create` (risk: medium)
**Request:** `{ "name": "Computing", "slug": "computing", "description": "", "display_order": 1, "is_active": true }`
**Response:** 201, the created Department row.
**Validation rules:** `name` unique + normalized; `slug` unique, ASCII lowercase-hyphen (`validate_slug_format`).
**Error codes:** `VALIDATION_ERROR` (400); auth codes as §1.1.
**Business rules:** emits `department_created` audit event.

### 1.3 Update — `PATCH /api/v1/inventory/departments/<pk>/`

**Policy key(s):** `inventory.department.update` (risk: medium)
**Request:** partial — any writable field from §1.2.
**Response:** the updated Department row.
**Error codes:** `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** setting `is_active=false` removes the department and everything beneath it from the public navigation (§12.1) without touching data. Emits `department_updated`.

### 1.4 Delete — `DELETE /api/v1/inventory/departments/<pk>/`

**Policy key(s):** `inventory.department.delete` (risk: high)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:** `INVENTORY_DEPARTMENT_IN_USE` (409 — a category still references it, PROTECT); `NOT_FOUND` (404); auth codes.
**Business rules:** hard delete, allowed only while unreferenced; deactivation (§1.3) is the soft path. Emits `department_deleted`.

### 1.5 Read one — `GET /api/v1/inventory/departments/<pk>/`

**Policy key(s):** `inventory.department.read` (risk: low); likewise `inventory.category.read`, `inventory.brand.read`, `inventory.product_type.read`, `inventory.attribute.read`, `inventory.attribute_value.read` at their `<pk>/` paths.
**Access:** staff.
**Response:** one row, the same shape as the resource's list row, including any count fields (§2, §3, §6).
**Error codes:** `NOT_FOUND` (404); auth codes.
**Query access pattern:** the resource's admin selector filtered by `pk` (`_TaxonomyDetailView.base_queryset`), so the counts are the same correlated subqueries as the list. Create and update responses re-read through the same selector for the same reason.

---

## 2. Categories

Same CRUD shape as §1 at `/api/v1/inventory/categories/` and `/api/v1/inventory/categories/<pk>/`.
**Policy key(s):** `inventory.category.list` (low), `inventory.category.read` (low), `inventory.category.create` (medium), `inventory.category.update` (medium), `inventory.category.delete` (high).

**Request (create/update):** multipart when an `image` file is included — `{ "department": "<uuid>", "parent": "<uuid|null>", "product_type": "<uuid|null>", "name": "Gaming Laptops", "slug": "gaming-laptops", "description": "", "image": <file|null>, "meta_title": "", "meta_description": "", "display_order": 2, "is_active": true }` — `image` is the listing header image (content-validated per the §14 block, 5 MB); `meta_title` ≤ 70 and `meta_description` ≤ 160 characters, normalized.
**Response:** Category row — `DATA_CONTRACT.md §2`, plus read-only `image_url` (`/api/v1/inventory/categories/<pk>/image/?v=<version>`, §13.3; null without an image) and two read-only counts:
- `product_count`: products placed directly in the category.
- `product_count_total`: products in the category or any descendant. It equals `meta.count` of §7.1 filtered by `?category=<pk>`.

Both counts include every product status. List returns the full tree (active and inactive) as a flat array; the tree is reassembled client-side from `parent`.
**Validation rules:** tree rules enforced in the service (`validate_category_tree`): child's `department` must equal the parent's; depth ≤ 3 counting the moved category's own subcategories (a category with children cannot move under a second-level one); a category with children cannot change `department`; no cycles / self-parenting. On update the tree is checked only when `department` or `parent` is sent. Unique `(parent, name)` and globally unique `slug`.
**Error codes:**
- `INVENTORY_CATEGORY_TREE_INVALID` (400) — department mismatch, depth > 3 (including the subtree being moved), a department change on a category with children, cycle, or self-parent.
- `INVENTORY_CATEGORY_TYPE_LOCKED` (400) — update changed `product_type` while products exist in the category.
- `INVENTORY_CATEGORY_IN_USE` (409) — delete while children or products reference it (PROTECT).
- `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** `image: null` removes the image; a removed or replaced image, and a deleted category's image, is purged from storage after commit (`services.update_category` / `delete_category`), as brand logos are. An uploaded image is stored re-encoded without metadata under a UUID name (§14 block). A category holds products only when bound to a `product_type` (a "leaf"); structural parents leave it null. Product creation enforces this (§7.2). Audit events `category_created`/`category_updated`/`category_deleted`.
**Query access pattern:** `selectors.get_categories_admin` annotates both counts as correlated `COUNT(DISTINCT)` subqueries (`_product_count`). "Including descendants" is exactly three parent hops, because depth is at most 3 — which the tree check guarantees for moved subtrees too since 2026-09-27 (before, a moved subtree could reach depth 5 and its lowest levels were missed here and by `?category=` filters). The query count is constant in the number of categories (asserted in `tests/test_admin_reads.py`).

---

## 3. Brands

Same CRUD shape as §1 at `/api/v1/inventory/brands/` and `/api/v1/inventory/brands/<pk>/`.
**Policy key(s):** `inventory.brand.list` (low), `inventory.brand.read` (low), `inventory.brand.create` (medium), `inventory.brand.update` (medium), `inventory.brand.delete` (high).

**Request (create/update):** multipart when a `logo` file is included — `{ "name": "Asus", "slug": "asus", "logo": <file|null>, "description": "", "meta_title": "", "meta_description": "", "is_active": true }` — `meta_title` ≤ 70 and `meta_description` ≤ 160 characters, normalized
**Response:** Brand row — `DATA_CONTRACT.md §3`, plus read-only `product_count` (products of the brand, any status; a correlated subquery in `selectors.get_brands_admin`).
**Validation rules:** `logo` is content-validated per the §14 block above (2 MB limit), then re-encoded without metadata and renamed `<uuid4 hex>.<ext>`; a rejected file surfaces as `VALIDATION_ERROR` with the reason in `error.details.logo`.
**Error codes:** `INVENTORY_BRAND_IN_USE` (409 — products reference it); `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** the logo URL is `/api/v1/inventory/brands/<pk>/logo/?v=<version>` (§13.2), surfaced as `logo_url` on the admin and public brand serializers (`serializers.brand_logo_url`). `v` is `Brand.updated_at` in microseconds: it changes on every save, so a replaced logo gets a new URL under the day-long cache. The stream ignores the query string. `logo: null` on update removes the logo. When a logo is removed or replaced, `update_taxonomy_record` deletes the previous file from storage in a `transaction.on_commit` hook, so a rolled-back update never loses the file (`DEBUG_HISTORY.md`, 2026-09-26). Deleting a brand purges its logo file the same way, only after the row is actually gone: a refused (409) delete keeps both.

---

## 4. Product Types

Same CRUD shape as §1 at `/api/v1/inventory/product-types/` and `/api/v1/inventory/product-types/<pk>/`.
**Policy key(s):** `inventory.product_type.list` (low), `inventory.product_type.read` (low), `inventory.product_type.create` (medium), `inventory.product_type.update` (medium), `inventory.product_type.delete` (high).

**Request (create/update):** `{ "name": "Laptop", "description": "" }`
**Response:** ProductType row — `DATA_CONTRACT.md §4`.
**Error codes:** `INVENTORY_PRODUCT_TYPE_IN_USE` (409 — categories, attributes, or products reference it); `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** admin-facing only — never exposed on the storefront. No `is_active` flag; an unused type is simply unreferenced.

---

## 5. Attributes

Same CRUD shape as §1 at `/api/v1/inventory/attributes/` and `/api/v1/inventory/attributes/<pk>/`.
**Policy key(s):** `inventory.attribute.list` (low), `inventory.attribute.read` (low), `inventory.attribute.create` (medium), `inventory.attribute.update` (medium), `inventory.attribute.delete` (high).

**Request (create/update):** `{ "product_type": "<uuid>", "name": "RAM", "code": "ram", "value_type": "integer", "unit": "GB", "is_filterable": true, "is_variant_axis": true, "display_as": "text", "display_order": 1 }` — `display_as` is `text` (default) or `swatch` (the storefront shows each value as a colour dot from its `swatch_hex`); anything else is `VALIDATION_ERROR`.
**Response:** Attribute row — `DATA_CONTRACT.md §5`. **List filter:** `?product_type=<uuid>` narrows to one type's attribute set; a malformed UUID is `VALIDATION_ERROR` (400, `error.details.product_type`).
**Validation rules:** `code` ASCII snake_case (`validate_attribute_code`), unique per `product_type`; `value_type` one of `text`/`integer`/`decimal`/`boolean`.
**Error codes:**
- `INVENTORY_ATTRIBUTE_TYPE_LOCKED` (400) — update changed `value_type` after values exist.
- `INVENTORY_ATTRIBUTE_IN_USE` (409) — delete while values exist (PROTECT); or update changed `product_type` or `is_variant_axis` while a product link or variant coordinate uses one of the attribute's values.
- `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** an attribute's shape is locked once used: `value_type` once it has values, `product_type` and `is_variant_axis` once products or variants use them (a move or flip would leave links of another type or on the wrong side of the axis rule). An unused attribute can be reshaped freely.
**Query access pattern:** the `?product_type=` list uses `selectors.get_attributes_for_type` — filtered on the `(product_type, display_order)` index with `values` prefetched (N+1-free).

---

## 6. Attribute Values

Same CRUD shape as §1 at `/api/v1/inventory/attribute-values/` and `/api/v1/inventory/attribute-values/<pk>/`.
**Policy key(s):** `inventory.attribute_value.list` (low), `inventory.attribute_value.read` (low), `inventory.attribute_value.create` (medium), `inventory.attribute_value.update` (medium), `inventory.attribute_value.delete` (high).

**Request (create/update):** `{ "attribute": "<uuid>", "value_text": "16", "swatch_hex": "", "display_order": 3 }` — `swatch_hex` optional: `#RRGGBB` in either case (stored uppercase by `AttributeValueSerializer.validate_swatch_hex`), or `""` to clear; anything else is `VALIDATION_ERROR` under `swatch_hex`.
**Response:** AttributeValue row — `DATA_CONTRACT.md §6`, plus read-only `usage_count`: distinct products (any status) using the value through a product-level link or a variant coordinate. It comes from `selectors.get_attribute_values_admin`. `value_number` is read-only, derived by the service from `value_text` for `integer`/`decimal` attributes (null otherwise). **List filter:** `?attribute=<uuid>`; a malformed UUID is `VALIDATION_ERROR` (400, `error.details.attribute`).
**Validation rules:** unique `(attribute, value_text)`; for numeric attributes `value_text` must parse as the attribute's type; for `boolean` it must be `true`/`false`. An update that sends `attribute` is validated, and `value_number` derived, against the **new** attribute, with the sent or the stored `value_text`.
**Error codes:**
- `INVENTORY_ATTRIBUTE_VALUE_INVALID` (400) — `value_text` does not parse as the (new) attribute's `value_type`.
- `INVENTORY_ATTRIBUTE_VALUE_IN_USE` (409) — delete while product/variant links reference it (PROTECT); or an update moves a value that links reference to another attribute.
- `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Query access pattern:** `selectors.get_attribute_values_admin` computes `usage_count` from two correlated subqueries keyed on `attribute_value_id`: distinct products among the product links (`idx_pav_value_product`), plus distinct products among variant coordinates that have no product link to the same value (the `attribute_value` FK index, and the same PAV index for the `NOT EXISTS`). A product reaching a value both ways counts once. Until 2026-09-27 it was one subquery over every product with an OR across both join paths, per row of an unpaginated list.

---

## 7. Products (admin)

### 7.1 List — `GET /api/v1/inventory/products/`

**Policy key(s):** `inventory.product.list` (risk: low)
**Access:** staff. **Paginated** (`?page=`, `?page_size=`, default 20, max 100).
**Request:** query params, all optional, AND-combined:

| Param | Form | Meaning |
|-------|------|---------|
| `status` | `draft`/`published`/`archived` | Exact match; any other value is a `VALIDATION_ERROR` |
| `category` | UUID | The category **and all its descendants** |
| `brand` | UUID | Exact match; a malformed UUID is a `VALIDATION_ERROR` |
| `q` | string, no NUL character | Case-insensitive substring over product `name` OR any variant `sku` |
| `featured` | `true`/`1` or `false`/`0` | Featured flag; any other value is a `VALIDATION_ERROR` (until 2026-09-27 it silently meant false) |
| `ordering` | `name`, `-name`, `created_at`, `-created_at`, `updated_at`, `-updated_at` | Sort; default `-created_at`; ties broken by `id` |

**Response:** paginated `data` = list of admin product rows (`ProductAdminListSerializer`): `id`, `name`, `slug`, `brand`, `brand_name`, `category`, `category_name`, `status`, `is_featured`, `variant_count`, `primary_image_url`, `price_min`, `price_max`, `stock_total`, `created_at`, `updated_at`. All statuses visible.
- `primary_image_url`: relative path of the primary (else first) image, or null.
- `price_min`/`price_max`: over **active** variants, or null when none is active.
- `stock_total`: sum of `stock_cached` over **all** variants.
**Error codes:** `VALIDATION_ERROR` (400 — unknown `ordering` or `status`, a `featured` other than `true`/`false`/`1`/`0`, a NUL character in `q`, or a malformed `brand` UUID, under that key in `error.details`); `NOT_FOUND` (404 — unknown `category` UUID); auth codes.
**Query access pattern:** `selectors.list_products_admin` — `select_related` brand/category/type/creator, `prefetch_related` variants and images. The row figures are computed in Python from those prefetches, so there is no N+1 and the `q` search join cannot inflate them; `q` search is `icontains` backed by the `idx_product_name_trgm` trigram GIN index (§39.6); category scoping expands descendants via `get_category_descendant_ids` (two child hops, depth ≤ 3); `distinct()` applied when searching across the variants join.

### 7.2 Create — `POST /api/v1/inventory/products/`

**Policy key(s):** `inventory.product.create` (risk: medium)
**Request:** `{ "name": "MacBook Air M3", "slug": "macbook-air-m3", "brand": "<uuid>", "category": "<uuid>", "short_description": "", "description": "", "tags": ["apple"], "warranty_months": 12, "warranty_note": "", "release_year": 2024, "is_featured": false, "meta_title": "", "meta_description": "", "video_url": "" }`
**Response:** 201, the full admin detail shape (§7.3).
**Validation rules:** `tags` ≤ 20 items, each a non-empty string ≤ 30 chars (lowercased + normalized); `release_year` 1990–2100; `video_url` empty or an `https://` URL (≤ 500); name/slug unique.
**Error codes:** `INVENTORY_PRODUCT_CATEGORY_INVALID` (400 — the category has no `product_type`, i.e. is not a leaf); `VALIDATION_ERROR` (400); auth codes.
**Business rules:** created as `draft`; `product_type` is copied from `category.product_type` (never client-supplied); `created_by` set to the acting staff user. Emits `product_created`.

### 7.3 Read — `GET /api/v1/inventory/products/<pk>/`

**Policy key(s):** `inventory.product.read` (risk: low)
**Response:** the full admin detail (`ProductAdminDetailSerializer`): all §7.1 row fields plus `product_type`, `short_description`, `description`, `tags`, `warranty_months`, `warranty_note`, `release_year`, `published_at`, `meta_title`, `meta_description`, `video_url`, and nested `variants` (admin variant shape §9, including `cost_price` and `stock_cached`), `images` (§10), `specifications`, `attribute_links`, `related`. Underlying rows: `DATA_CONTRACT.md §7–§12, §14`.
**Error codes:** `NOT_FOUND` (404); auth codes.
**Query access pattern:** `selectors.get_product_admin` — one read with `select_related` (brand/category/type/creator) and `prefetch_related` across variants→coordinates→values→attributes, attribute links, specifications, images, and related links with target products (N+1-free).

### 7.4 Update — `PATCH /api/v1/inventory/products/<pk>/`

**Policy key(s):** `inventory.product.update` (risk: medium)
**Request:** partial — any writable field from §7.2.
**Response:** the full admin detail (§7.3).
**Error codes:** `INVENTORY_PRODUCT_CATEGORY_INVALID` (400 — new category is not a leaf, or is bound to a different product type while variants carry attribute coordinates); `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** a category move re-copies `product_type` from the new category; the move is refused while any variant has coordinates on the old type's axes. When an allowed move changes the type, the product-level attribute links (§7.9) of the old type are deleted — they cannot belong to the new type — and the audit summary counts them; re-set the new type's links with §7.9. Status is **not** writable here — use publish/archive (§7.6/§7.7). Emits `product_updated`.

### 7.5 Delete draft — `DELETE /api/v1/inventory/products/<pk>/`

**Policy key(s):** `inventory.product.delete` (risk: high)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:** `INVENTORY_PRODUCT_DELETE_BLOCKED` (400 — not a never-published draft, stock history exists, or another app protects the product: a review or an order line); `NOT_FOUND` (404); auth codes.
**Business rules:** hard delete exists **only** for drafts that never published and have no stock movements; everything else archives (§7.7). One transaction under the product row lock; the product's image files are purged from storage only after it commits, so a refused or rolled-back delete keeps them. Emits `product_deleted`.

### 7.6 Publish — `POST /api/v1/inventory/products/<pk>/publish/`

**Policy key(s):** `inventory.product.publish` (risk: medium)
**Request:** no body.
**Response:** the full admin detail (§7.3) with `status="published"`.
**Error codes:**
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400) — no active variant, or no image (message lists every blocker).
- `INVENTORY_PRODUCT_STATUS_INVALID` (400) — already published.
- `NOT_FOUND` (404); auth codes.
**Business rules:** `draft → published` and `archived → published` (restore). `published_at` is set on first publish only and never reset. Emits `product_published`.

### 7.7 Archive — `POST /api/v1/inventory/products/<pk>/archive/`

**Policy key(s):** `inventory.product.archive` (risk: high)
**Request:** no body.
**Response:** the full admin detail (§7.3) with `status="archived"`.
**Error codes:** `INVENTORY_PRODUCT_STATUS_INVALID` (400 — only a published product can be archived); `NOT_FOUND` (404); auth codes.
**Business rules:** archived products leave every public surface immediately but stay admin-visible and order-referencable (the soft-delete state, `DATA_CONTRACT.md §7`). Emits `product_archived`.

### 7.8 Set specifications — `PUT /api/v1/inventory/products/<pk>/specifications/`

**Policy key(s):** `inventory.product.set_specifications` (risk: medium)
**Request:** a bare JSON **array** (not an object): `[ { "group": "Display", "label": "Panel", "value": "14-inch IPS 120Hz" }, … ]`
**Response:** the full admin detail (§7.3).
**Validation rules:** `group` ≤ 100, `label` ≤ 150, `value` ≤ 500 chars; all normalized; plain text only (no HTML — `DATA_CONTRACT.md §11`).
**Error codes:** `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** wholesale replace — the existing sheet is deleted and rebuilt; `display_order` is assigned from array position. Emits `specifications_set`.
**AI debugging notes:** duplicate `(group, label)` pairs inside one payload are rejected by the service with `INVENTORY_PRODUCT_SPEC_DUPLICATE` (400) before the DB constraint is reached.

### 7.9 Set attribute links — `PUT /api/v1/inventory/products/<pk>/attributes/`

**Policy key(s):** `inventory.product.set_attributes` (risk: medium)
**Request:** `{ "attribute_value_ids": ["<uuid>", …] }`
**Response:** the full admin detail (§7.3).
**Error codes:**
- `VALIDATION_ERROR` (400) — not a list, an element that is not a UUID string, or an id does not exist (`error.details.attribute_value_ids`); a body that is not a JSON object (`error.details.non_field_errors`; it was a 500). Validated by `serializers.ProductAttributeSetSerializer`.
- `INVENTORY_VARIANT_COORDINATES_INVALID` (400) — a value's attribute belongs to a different product type, or is a variant axis (variant-axis values live on variants, §9.1).
- `NOT_FOUND` (404); auth codes.
**Business rules:** wholesale replace of the product-level (non-variant-axis) attribute links that feed public facets (`DATA_CONTRACT.md §10`). Emits `product_attributes_set`.

---

## 8. Related Product Links

### 8.1 Link — `POST /api/v1/inventory/products/<pk>/related/`

**Policy key(s):** `inventory.related_product.create` (risk: low)
**Request:** `{ "to_product": "<uuid>", "relation": "accessory" }` — `relation` optional, `accessory`|`similar`, default `similar`.
**Response:** 201, `{ "id", "from_product", "to_product", "relation" }` — `DATA_CONTRACT.md §14`.
**Error codes:**
- `INVENTORY_RELATED_SELF_LINK` (400) — `to_product` equals the product itself.
- `INVENTORY_RELATED_DUPLICATE` (400) — the pair is already linked.
- `VALIDATION_ERROR` (400 — missing or non-UUID `to_product`, or a `relation` other than `accessory`/`similar`, per field; `serializers.RelatedLinkCreateSerializer`); `NOT_FOUND` (404 — unknown product, or a well-formed `to_product` that does not exist); auth codes. Until 2026-09-27 a missing or malformed `to_product` was a 404.
**Business rules:** links are one-directional (only `from_product`'s storefront strip shows them). Emits `related_linked`.

### 8.2 Unlink — `DELETE /api/v1/inventory/related/<pk>/`

**Policy key(s):** `inventory.related_product.delete` (risk: low)
**Response:** `{ "success": true, "message": "Unlinked." }` — `<pk>` is the **link** id, not a product id.
**Error codes:** `NOT_FOUND` (404); auth codes.
**Business rules:** emits `related_unlinked`.

---

## 9. Variants

### 9.0 List — `GET /api/v1/inventory/variants/`

**Policy key(s):** `inventory.variant.list` (risk: low)
**Access:** staff. **Paginated.**
**Request:** query params, all optional, AND-combined:

| Param | Form | Meaning |
|-------|------|---------|
| `q` | string, no NUL character | Case-insensitive substring over `sku` OR the product's `name` |
| `active` | `true`/`false` (or `1`/`0`) | Variant `is_active` |
| `product_status` | `draft`/`published`/`archived` | The owning product's status |
| `on_offer` | `true`/`false` | `true` keeps variants with a `compare_at_price` (always above `price`, by DB constraint) |

**Response:** paginated `data` = list of admin variant shapes (§9.1), ordered by product name, then SKU.
**Error codes:** `VALIDATION_ERROR` (400 — non-boolean flag, unknown `product_status`, or a NUL character in `q`, per field); auth codes.
**Query access pattern:** `selectors.list_variants_admin` — `select_related("product")`, coordinates prefetched with their attribute values and attributes. The query count is constant in the number of rows (asserted in `tests/test_admin_reads.py`). The `sku` search uses the unique btree index only, so it is a sequential `icontains` scan: fine at catalogue sizes, revisit with a trigram index past ~50k variants.

### 9.1 Create — `POST /api/v1/inventory/products/<pk>/variants/`

**Policy key(s):** `inventory.variant.create` (risk: medium)
**Request:** `{ "sku": "MBA-M3-16-512-MID", "name_suffix": "16GB / 512GB / Midnight", "price": "215000.00", "compare_at_price": "229000.00", "cost_price": "180000.00", "low_stock_threshold": 5, "is_default": false, "is_active": true, "barcode": "", "weight_grams": 1240, "attribute_value_ids": ["<uuid>", …] }`
**Response:** 201, the admin variant shape: `id`, `product_id`, `product_name`, `sku`, `name_suffix`, `price`, `compare_at_price`, `cost_price`, `stock_cached`, `low_stock_threshold`, `availability` (derived: `in_stock`/`low_stock`/`out_of_stock`), `is_default`, `is_active`, `barcode`, `weight_grams`, `coordinates` (list of `{ attribute_id, attribute_name, value_id, value }`), `created_at`, `updated_at`. Underlying row: `DATA_CONTRACT.md §8`.
**Validation rules:** `price` > 0; `compare_at_price` > `price` when set; `sku` is uppercased as it is parsed, then checked: format `^[A-Z0-9._-]+$` and unique regardless of the case sent (`mba-m3` is taken when `MBA-M3` exists). A taken SKU surfaces as `VALIDATION_ERROR` under `error.details.sku`, not a domain code.
**Error codes:**
- `INVENTORY_VARIANT_COORDINATES_INVALID` (400) — a coordinate value's attribute is not a variant axis, belongs to a different product type, or the same axis appears twice.
- `INVENTORY_VARIANT_COORDINATES_TAKEN` (400) — another variant of this product already uses the same value combination. The empty combination counts: a product can have only one variant without `attribute_value_ids`.
- `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes. A SKU committed by a concurrent request after the uniqueness check is the same `VALIDATION_ERROR` under `error.details.sku`, not a 500.
**Business rules:** the product's first variant is forced `is_default=true`; creating a later variant with `is_default=true` demotes the previous default atomically. Both decisions run under the product row lock, so concurrent creates cannot both become the default. An inactive variant created as the default hands the flag to the oldest active variant, when there is one. `attribute_value_ids` set the variant's coordinates; `coordinates_key` is service-derived. Emits `variant_created`.

### 9.2 Update — `PATCH /api/v1/inventory/variants/<pk>/`

**Policy key(s):** `inventory.variant.update` (risk: medium)
**Request:** partial — any §9.1 field. Passing `attribute_value_ids` replaces the coordinates wholesale; omitting it leaves them untouched.
**Response:** the admin variant shape (§9.1).
**Error codes:** as §9.1, plus `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400 — `is_active=false` on the last active variant of a published product; archive the product first) and `NOT_FOUND` (404).
**Business rules:** `stock_cached` is never writable — stock changes only through the ledger (§11.2). Setting `is_default=true` demotes the previous default. Deactivating the default moves the flag to the oldest active variant, so the storefront's preselected variant is always one it shows. Emits `variant_updated`.

### 9.3 Delete — `DELETE /api/v1/inventory/variants/<pk>/`

**Policy key(s):** `inventory.variant.delete` (risk: high)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:**
- `INVENTORY_VARIANT_DELETE_BLOCKED` (409) — stock-movement history or a PROTECT reference blocks the delete; deactivate instead.
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400) — the product is published and the delete would leave it without an active variant, or without an image (the variant's bound images are its last ones); archive the product first.
- `NOT_FOUND` (404); auth codes.
**Business rules:** hard delete only while nothing references the variant; otherwise deactivate (`PATCH is_active=false`, §9.2). Images bound to the variant are deleted with it through the image-delete path (§10.3): their files and WebP copies are purged after commit, and the primary moves to the lowest-`display_order` survivor. Deleting the default moves the flag to the oldest remaining variant, active first. One transaction under the product row lock. Emits `variant_deleted`.
**AI debugging notes:** `INVENTORY_VARIANT_DELETE_BLOCKED` is always 409 (`views._domain_error` maps the code), whether the app's history check or the DB-level PROTECT raised it.

### 9.4 Read — `GET /api/v1/inventory/variants/<pk>/`

**Policy key(s):** `inventory.variant.read` (risk: low)
**Access:** staff.
**Response:** the admin variant shape (§9.1).
**Error codes:** `NOT_FOUND` (404); auth codes.

---

## 10. Product Images

See the §14 file-upload block above for formats, limits, storage, and filenames.

### 10.1 Upload — `POST /api/v1/inventory/products/<pk>/images/`

**Policy key(s):** `inventory.image.create` (risk: medium)
**Request:** multipart form-data — `image` (file, required), `alt_text` (required), `variant` (UUID, optional), `display_order` (optional), `is_primary` (optional).
**Response:** 201, the image shape: `{ "id", "variant", "url", "alt_text", "display_order", "is_primary" }` — `url` is the relative public streaming path (§13.1). Underlying row: `DATA_CONTRACT.md §12`.
**Validation rules:** Pillow content validation (5 MB, 40 megapixels, JPEG/PNG/WEBP) — failures surface as `VALIDATION_ERROR` with the reason in `error.details.image`. An accepted file is stored re-encoded without metadata, orientation applied, named for its detected format (§14 block).
**Error codes:** `INVENTORY_IMAGE_VARIANT_MISMATCH` (400 — the `variant` belongs to a different product); `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** the product's first image is forced `is_primary=true`; a later upload with `is_primary=true` demotes the previous primary. Both run under the product row lock (concurrent first uploads used to both become primary, a 500). Emits `image_added`.

### 10.2 Update metadata — `PATCH /api/v1/inventory/images/<pk>/`

**Policy key(s):** `inventory.image.update` (risk: low)
**Request:** partial — `alt_text`, `display_order`, `is_primary` only. **The file itself is immutable** — replace by delete + re-upload.
**Response:** the image shape (§10.1).
**Error codes:** `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** `is_primary=true` demotes the previous primary. Emits `image_updated`.

### 10.3 Delete — `DELETE /api/v1/inventory/images/<pk>/`

**Policy key(s):** `inventory.image.delete` (risk: medium)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:** `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400 — the product is published and this is its last image); `NOT_FOUND` (404); auth codes.
**Business rules:** removes the row **and** the file bytes; the files go only after the delete commits. If the deleted image was primary, the lowest-`display_order` survivor is promoted automatically. The last-image check runs under the product row lock, so two concurrent deletes cannot empty a published product. Emits `image_deleted`.

---

## 11. Stock

### 11.1 Movement ledger — `GET /api/v1/inventory/variants/<pk>/stock-movements/`

**Policy key(s):** `inventory.stock_movement.list` (risk: low)
**Access:** staff. **Paginated.**
**Request:** optional filters: `reason` (one of the six reasons), `date_from`/`date_to` (`YYYY-MM-DD`, inclusive, Nepal-time days via `core.querying.narrow_to_window`).
**Response:** paginated `data` = list of `{ "id", "quantity", "balance_after", "reason", "reference", "note", "created_by_username", "created_at" }`, newest first — `DATA_CONTRACT.md §13`. `balance_after` is the stock on hand right after the row. It is written under the variant row lock, so it is exact whatever page or filter is applied. `created_by_username` is null for order-driven (system) rows.
**Error codes:** `VALIDATION_ERROR` (400 — unknown `reason`, unparseable date, or `date_to` before `date_from`); `NOT_FOUND` (404 — unknown variant); auth codes.
**Query access pattern:** `selectors.list_stock_movements` — the variant's rows with `created_by` `select_related`, optionally narrowed by reason and NPT-day window, ordered `-created_at`, served by the `idx_movement_variant_time` index.

### 11.2 Record movement — `POST /api/v1/inventory/variants/<pk>/stock-movements/`

**Policy key(s):** `inventory.stock_movement.create` (risk: high)
**Request:** `{ "quantity": 10, "reason": "goods_received", "reference": "", "note": "Shipment #42" }` — `quantity` is signed (positive receives, negative consumes) and must be ≠ 0; `reason` one of `initial`, `goods_received`, `correction`, `damage`.
**Response:** 201, the movement row (§11.1 shape).
**Validation rules:** `reason` values `sale` and `cancellation_return` are **rejected** here (`VALIDATION_ERROR`) — they are order-driven, written only by the orders app through inventory's `consume_stock_for_sale` / `restore_stock` services.
**Error codes:**
- `INVENTORY_STOCK_QUANTITY_INVALID` (400) — quantity is 0.
- `INVENTORY_STOCK_INSUFFICIENT` (409) — a consuming movement would take stock on hand below 0 (message states on-hand vs requested).
- `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** append-only — there is deliberately no update or delete; corrections are new `correction` rows. The write locks the variant row (`select_for_update`), appends the ledger row, and updates `stock_cached` in the same transaction — the oversell guard (`DATA_CONTRACT.md §13`). Availability changes propagate to every public surface immediately. The row stores the resulting level as `balance_after`, computed under the same lock. Staff-recorded movements emit `stock_movement_recorded`; system (order-driven) movements do not.

### 11.3 Low-stock dashboard — `GET /api/v1/inventory/variants/low-stock/`

**Policy key(s):** `inventory.variant.low_stock` (risk: low)
**Access:** staff. **Paginated.**
**Response:** paginated `data` = list of admin variant shapes (§9.1, including `product_id`/`product_name`), lowest stock first.
**Error codes:** auth codes only.
**Business rules:** covers active variants of **published** products at/below their `low_stock_threshold` — a draft's empty variants are not noise here.
**Query access pattern:** `selectors.list_low_stock_variants` — `stock_cached <= F(low_stock_threshold)` with `product` `select_related` and coordinates prefetched, ordered by `stock_cached` (backed by `idx_variant_stock`). Before 2026-09-26 the coordinates were not prefetched, which cost three queries per row.
**History:** the same filter's count is stored once a day as the closing stock-at-risk figure by the `snapshot_stock_at_risk` command (`StockRiskSnapshot`, `DATA_CONTRACT.md`); the orders trading report reads it for yesterday. No endpoint exposes the snapshots directly.

---

## 12. Public Storefront

All §12 endpoints are **public** (no auth) and throttled with scope `storefront_read` (120/minute/IP), except autocomplete (§12.5), which uses `storefront_search` (60/minute/IP), and the view beacon (§12.6), which uses `storefront_view` (30/minute/IP). A listing request with `q` (§12.3) spends `storefront_search` as well as `storefront_read`, sharing the bucket with autocomplete. They only ever expose published products under an active brand, an active category and an active department (`selectors.publicly_visible_q`, which customers also applies to the wishlist and recently-viewed reads), active variants/brands/departments/categories, and never `cost_price` or raw stock counts — availability is the three-state signal only. Throttle rejections return `RATE_LIMIT_EXCEEDED` (429) with a `Retry-After` header.

**Tokens:** these views declare no authentication class, so a Bearer token (a shopper's customer JWT, an expired staff token, garbage) is never read and never causes a 401. Before 2026-09-26 they fell back to the project's staff authenticator and refused a customer token with 401 (`DEBUG_HISTORY.md`).

**Caching:** a successful (2xx) GET on §12.1–§12.5 carries `Cache-Control: public, max-age=60` (`core.responses.PublicCacheMixin`): none of them varies by caller, and a minute bounds how stale a price or availability can look. Errors, 429s and the §12.6 beacon carry no cache header. Checkout re-reads live prices and stock, so a cached card never sells at a stale price.

### 12.1 Navigation — `GET /api/v1/inventory/public/navigation/`

**Policy key(s):** `inventory.storefront.navigation` (risk: low)
**Response:** unpaginated `data` = active departments, each `{ "id", "name", "slug", "display_order", "categories": [ { "id", "name", "slug", "parent", "display_order" } ] }` — `categories` is the department's **flat** active-category list; the client rebuilds the tree from `parent`. Each category also carries `description` (a filtered listing's header text; `""` when unset), `image_url` (§13.3, null without an image), `meta_title` and `meta_description` (`""` when unset).
**Error codes:** none beyond throttling.
**Query access pattern:** `selectors.get_departments_public` — active departments with active categories prefetched (`to_attr`), one query each.

### 12.2 Brands — `GET /api/v1/inventory/public/brands/`

**Policy key(s):** `inventory.storefront.brands` (risk: low)
**Response:** unpaginated `data` = active brands: `{ "id", "name", "slug", "logo_url", "description", "meta_title", "meta_description" }` — `logo_url` is the relative, versioned §13.2 path, null when no logo; `description` is `""` when unset. One brand by slug: §12.7.
**Error codes:** none beyond throttling.

### 12.3 Product listing — `GET /api/v1/inventory/public/products/`

**Policy key(s):** `inventory.storefront.browse` (risk: low)
**Paginated.** The storefront's listing/search engine. Query params, all optional, AND-combined:

| Param | Form | Meaning |
|-------|------|---------|
| `category` | category **slug** | The category and all its descendants. Must not contain a NUL character |
| `department` | department **slug** | Every product in a category of that (active) department; ANDs with `category`. Must not contain a NUL character |
| `brands` | comma-separated brand **slugs** | OR within the list; inactive brands never match. Must not contain a NUL character |
| `price_min` / `price_max` | non-negative, finite decimal, at most 9999999999.99 (the `price` column's range) | Bounds on an active variant's price — see the single-variant rule below |
| `in_stock` | `true`/`1` (`false`/`0`: no filter) | Only products with an active variant in stock — see the single-variant rule below |
| `featured` | `true`/`1` (`false`/`0`: no filter) | Featured products only |
| `on_sale` | `true`/`1` (`false`/`0`: no filter) | Products whose **card variant** (`selectors.card_variant_subquery`: the active default, else the first active by `-is_default, name_suffix, id`, the same row `ProductCardSerializer` prices from) carries a `compare_at_price` (always above its `price` — `chk_variant_compare_at_above_price`) and has stock (`stock_cached > 0`). So every row shows a strike-through. Until 2026-12-08 it matched any active variant, which listed cards with no visible discount (owner decision, ROADMAP.md §19.1). Independent of the single-variant price/stock rule |
| `release_year` / `release_year_min` | four-digit year | `release_year` equal to / at least the value; products without a year never match |
| `release_years` | comma-separated four-digit years, at most 10 distinct (`PUBLIC_RELEASE_YEARS_MAX`) | `release_year` is any of them (OR); ANDs with `release_year`/`release_year_min`. Products without a year never match |
| `collection` | collection **slug** (the content module's) | Only the products of that **live** collection (`selectors.collection_product_ids`, a provider the content app registers; inventory never imports content). The public filter still applies, so hidden products drop out. Unknown or not-live slug → `VALIDATION_ERROR` on `collection`. Facets are counted within the collection. Must not contain a NUL character |
| `values` | comma-separated AttributeValue UUIDs, at most 50 (`PUBLIC_VALUES_MAX`) | Attribute facet multiselect: OR within one attribute, AND across attributes (grouped server-side by attribute). A product matches via its product-level links OR any active variant's coordinates |
| `attr.<code>_min` / `attr.<code>_max` | finite number, magnitude at most 999999999.999 (the `value_number` column's range) | Inclusive bounds on a numeric (integer/decimal), filterable attribute's `value_number`, e.g. `?attr.ram_min=16`. A product matches when one product-level value or one **active** variant's coordinate of that attribute is in range. Several codes AND. `<code>` resolves across product types unless `category` is bound to one, which narrows it to that type. At most 10 codes |
| `q` | string, at most 200 characters (`PUBLIC_QUERY_MAX_LENGTH`), no NUL character | Substring search over product name, brand name, category name, tags. Tags are matched only when `q` has a letter or digit and no `"` or `\` (`selectors._searchable_as_tag_text`), so JSON punctuation such as `[` or `"` never matches the tag list itself. Also spends the `storefront_search` throttle. When that matches nothing, a typo-tolerant fallback matches product or brand names whose trigram word similarity to `q` is at least 0.5 (`SEARCH_SIMILARITY_THRESHOLD`), e.g. `thinkpda` → ThinkPad (PostgreSQL only) |
| `ordering` | `newest` / `price_asc` / `price_desc` / `featured` / `name` / `rating` / `popular` / `discount` / `curated` | Sort. Absent: `newest`, except that a typo-tolerant `q` result is ranked by similarity, and with `collection` it is `curated`. `curated`: the collection's own order (a `CASE` over the provider's ids, then newest); valid only with `collection`, else `VALIDATION_ERROR` on `ordering`. `rating`: rated products first by `rating_average`, then `rating_count`, unrated last. `popular`: product-page views over the last 30 Nepal-time days, today included (`POPULARITY_WINDOW_DAYS`, the anonymous view counter). `discount`: the card variant's percentage off (`(compare_at_price − price) / compare_at_price`, computed as a float, used only to sort), largest first; products whose card variant has no `compare_at_price` last. `newest` is publish time (`-published_at`) |
| `include_facets` | `true`/`1` (`false`/`0`: none) | Adds `meta.facets` (below) |
| `page` / `page_size` | int | Standard pagination |

**Response:** paginated `data` = list of product cards: `{ "id", "name", "slug", "brand_name", "category_slug", "short_description", "is_featured", "default_variant", "price", "compare_at_price", "price_min", "price_max", "availability", "primary_image": { "url", "alt_text" } | null, "rating_average", "rating_count", "swatches": [ { "id", "code", "value", "swatch_hex" } ], "deal": { "campaign", "code", "price", "ends_at", "ends_at_bs" } | null }`. `deal` is the live campaign deal on the card's variant (`selectors.live_deals` + `effective_price`: a published campaign inside its window whose deal price is below the variant's `price`), rendered by `serializers.deal_payload`; `price` stays the regular price. `swatches` lists the distinct values of swatch-displayed axes (`Attribute.display_as = swatch`) across active variants (in stock or not), ordered by attribute then value display order, at most 6 (`CARD_SWATCHES_MAX`, no "more" marker); `id` is the attribute value's, `code` the axis's; `swatch_hex` is `""` when unset. `default_variant` is the id of the variant the card shows (the active `is_default` variant, else the first active one; null with no active variant), so a card can add to cart directly. `price`/`compare_at_price` come from that variant (decimal strings, NPR); `price_min`/`price_max` span every **active** variant — `price_asc`/`price_desc` sort by `price_min`; the `price_min`/`price_max` filters are judged per variant (one active variant must fall in the range), not on these figures. `availability` is the best across active variants. `rating_average` (a number to one place, halves up; null with no published review) and `rating_count` come from the product's rating copy (`DATA_CONTRACT.md` §7). Every card figure is computed from prefetched rows, so the same shape is embedded unchanged in related products (§12.4), the customers wishlist and recently viewed, and product announcements.
**With `include_facets=true`,** `meta.facets` = `{ "brands": [ { "id", "name", "slug", "product_count" } ], "price": { "min", "max" }, "release_years": [ { "year", "product_count" } ], "attributes": [ { "attribute_id", "name", "code", "value_type", "unit", "display_as", "values": [ { "id", "value_text", "value_number", "swatch_hex", "product_count" } ] } ] }` — counted **disjunctively**: each group is computed over every filter except its own, so ticking a brand keeps the other brands (with their counts under the remaining filters), a ticked attribute value keeps its siblings, and `price` spans the active variants of the result without the `price_min`/`price_max` bounds. `display_as` is the attribute's; each value's `swatch_hex` is its colour on a `swatch` attribute, else `""`. Attribute facets cover the `is_filterable` attributes of the listing's product type — the `category`'s type, or, without `category`, the one type every result shares (none when results span several types) — with non-zero counts. A numeric (integer/decimal) attribute facet also carries `"min"` and `"max"`: the lowest and highest `value_number` among its listed values (strings, like `value_number`).
**Error codes:** `VALIDATION_ERROR` (400 — unknown `category` or `department` slug, an `in_stock`/`featured`/`on_sale`/`include_facets` value other than `true`/`false`/`1`/`0` (until 2026-09-27 it silently meant false), a NUL character in `q`/`category`/`department`/`brands`, `q` over 200 characters, a `release_year`/`release_year_min` that is not a four-digit year, a `release_years` with any entry outside 1900–2999 or more than 10 distinct years (blank entries, spaces and repeats are dropped first), a price bound that is negative, not a finite number, or above 9999999999.99, malformed `values` UUID list or more than 50 ids, unknown `ordering`, an unknown or not-live `collection` (key `collection`), `ordering=curated` without `collection` (key `ordering`); for ranges: a bound that is not a finite number or exceeds 999999999.999 in magnitude (key `attr.<code>_min`/`_max`), min greater than max (key `attr.<code>_min`), no numeric filterable attribute with that code (key `attr.<code>`), more than 10 codes (key `attr`); per-field messages in `error.details`); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:**
- **The single-variant rule:** `price_min`, `price_max` and `in_stock` must all be satisfied by **one** variant, not by different variants of the same product. A product with a 50,000 variant and a 500,000 variant does **not** match `?price_min=100000&price_max=200000`, and a product whose cheap variant is out of stock does not match `?price_max=60000&in_stock=true` on the strength of an expensive in-stock variant. Enforced by an `Exists()` subquery correlated on the variant row (until 2026-08-18 these were three independent joins and the rule did not hold — see `DEBUG_HISTORY.md`).
- Numeric attribute **ranges** (`attr.<code>_min`/`_max`) test each value on its own row, not across a product's variants: a range is met by one product-level value or one active variant's coordinate. They are independent of the single-variant price/stock rule, so `?attr.ram_min=32&price_max=100000` can match a product whose 32 GB variant costs more and whose cheaper variant has 16 GB. Parameters whose names do not match `attr.<lowercase code>_(min|max)` are ignored.
**Query access pattern:** `selectors.list_products_public` — one composable SQL query over the published base (brand/category `select_related`, images + active variants prefetched, no aggregate — only `ordering=price_asc`/`price_desc` annotate the lowest active-variant price, as a correlated `MIN` subquery); the category filter is `category_id IN (<subtree>)`, where the subtree (the category, its children and grandchildren — `selectors.category_subtree_ids`) is a subquery inside the same SQL, so the facets' repeated category filter costs no query of its own; status/category/brand paths ride `idx_product_status_featured`, `idx_product_category_status`, `idx_product_brand_status`; the default `newest` order rides `idx_product_status_published` (`status, -published_at`); search is one `icontains` pass; only when an `EXISTS` probe finds no substring match does the query switch to `GREATEST(word_similarity(q, name), word_similarity(q, brand.name)) >= 0.5` — a scan of the visible catalogue, acceptable at catalogue sizes and only on zero-hit searches (the GUC-bound `%>` operator would use the GIN indexes but fixes the threshold at 0.6, which misses `lenvo` → Lenovo); price/availability resolve through a correlated `Exists()` subquery on `inventory_productvariant` (riding `idx_variant_price`) rather than a join, so they add no result multiplication; each attribute group (`values`) is two `Exists()` subqueries — product links via `idx_pav_value_product`, and active variants' coordinates — so any number of groups adds no join to the outer query (until 2026-09-27 each group added its own join set — `DEBUG_HISTORY.md`); every multi-valued filter is an `Exists()` subquery and the remaining joins (brand, category, department) are foreign keys, so no row can repeat and no `DISTINCT` is applied (until 2026-12-11 a `Min`/`Max` price aggregate over a variant join made every listing, its count and every card lookup `GROUP BY` and `DISTINCT` whole product rows). Each numeric range adds two `Exists()` subqueries (product links, active variant coordinates), filtered on the denormalized `attribute` column and the value's `value_number`; the attribute codes resolve first in one query per code (`selectors.get_numeric_filter_attribute_ids`). `ordering=rating` sorts on the `rating_average` copy (nulls last); `ordering=popular` annotates a correlated `SUM(count)` subquery over `ProductViewDaily` (`uniq_product_view_day` covers `product, day`). The view decides once whether `q` needs the fuzzy fallback (`selectors.public_search_is_fuzzy`, one `EXISTS`) and passes that to both the rows and the facets. `on_sale` and `ordering=discount` each add one correlated subquery picking the card variant (`ORDER BY is_default DESC, name_suffix, id LIMIT 1` per product, riding the product FK index); `release_years` is an `IN` on `release_year`. `collection` costs one query to the provider (the collection's product ids by slug, then its items in order) and adds a `pk IN (…)` (at most 200 ids); `ordering=curated` adds a `CASE` over those ids. Facets (`selectors.get_listing_facets`) rebuild the filter set per group through `_filter_public_products` minus the group's own filter: one query for brands, one for price, one for release years (grouped `COUNT` without any release-year filter), one query for the type's filterable attributes, then **one grouped query** counting the values of every attribute the request does not filter on, plus one per attribute it does filter on (min/max come from the value rows, no extra query; ROADMAP.md §3.6), plus one `DISTINCT product_type` probe when there is no `category` — the same count as before disjunction (ROADMAP.md §3.6). Live, uncached (one-level rule — revisit only if measured slow). The facet rows are shaped for JSON (ids and decimals as strings) by `serializers.ListingFacetsSerializer`. A tag match is `tags__icontains` (a `LIKE` over the JSON text), applied only to tag-shaped `q` (above). Deals: one more query per response (`serializers.context_deals` reads every live deal once and shares it through the serializer context, so related cards, wishlist rows and announcement snapshots add none); with no live campaign it returns no rows.

### 12.4 Product detail — `GET /api/v1/inventory/public/products/<slug>/`

**Policy key(s):** `inventory.storefront.detail` (risk: low)
**Response:** `data` = the public detail: every §12.3 card field plus `brand` (`{ id, name, slug, logo_url }`), `description`, `tags`, `warranty_months`, `warranty_note`, `release_year`, `video_url` (`""` or an https link), `variants` (public shape: `{ id, sku, name_suffix, is_default, price, compare_at_price, deal, availability, coordinates: [ { attribute, code, value, unit, display_as, swatch_hex } ] }` — `unit` is the attribute's; `swatch_hex` is the value's colour only on a `display_as = swatch` attribute, else `""`; **no `cost_price`, no `stock_cached`**), `images`, `specifications`, `attributes` (`{ attribute, code, unit, value }`), `related` (visible targets only: each a full §12.3 card plus `product_id` — equal to `id`, kept for existing clients — and `relation`).
**Error codes:** `NOT_FOUND` (404 — no **published** product with that slug under an active brand, category and department; drafts, archived products and products under an inactive brand, category or department 404 here by design); `RATE_LIMIT_EXCEEDED` (429).
**Query access pattern:** `selectors.get_published_product_by_slug` — single prefetched read (active variants + coordinates with their values and attributes, through `selectors.card_variants_prefetch`, attribute links, specs, images, and visible related targets with their brand and category joined and their images and active variants prefetched); everything the detail page needs in one call. The query count does not grow with the number of related cards (asserted in `tests/test_storefront_cards.py`).

### 12.5 Search autocomplete — `GET /api/v1/inventory/public/search/autocomplete/`

**Policy key(s):** `inventory.storefront.autocomplete` (risk: low; throttle scope `storefront_search`)
**Request:** `?q=<term>` — under 2 characters returns an empty list (200, not an error); at most 200 characters (`PUBLIC_QUERY_MAX_LENGTH`) and no NUL character.
**Response:** `data` = `{ "products": [ { "id", "name", "slug", "category_slug", "primary_image": { "url", "alt_text" } | null, "price" } ], "categories": [ { "name", "slug" } ], "brands": [ { "name", "slug" } ] }`. `products`: up to 10 visible products whose name contains `q`, alphabetical; when none does, the closest names by trigram word similarity (≥ 0.5), best first. `price` is the default variant's, as on the card. `categories` (active, in an active department) and `brands` (active): up to 5 each whose name contains `q`, alphabetical — link them to `?category=<slug>` / `?brands=<slug>`. Under 2 characters: all three lists empty. Before 2026-09-26 `data` was a bare list of product names (CHANGELOG `### Changed`; nothing was released).
**Error codes:** `VALIDATION_ERROR` (400 — `q` over 200 characters or containing a NUL character, in `error.details.q`); `RATE_LIMIT_EXCEEDED` (429).
**Query access pattern:** `selectors.search_autocomplete` — `name icontains` on visible products through the public base (images and active variants prefetched, so suggestions serialize without N+1), hard-capped at 10 (`AUTOCOMPLETE_LIMIT`); a second, similarity-ranked query runs only when the first returns nothing. Categories and brands are one `icontains` query each, capped at 5 (`AUTOCOMPLETE_TAXONOMY_LIMIT`).

### 12.6 Product view beacon — `POST /api/v1/inventory/public/products/<slug>/view/`

**Policy key(s):** `inventory.storefront.record_view` (risk: low; throttle scope `storefront_view`, 30/minute/IP; requires `inventory.storefront.detail`)
**Request:** no body.
**Response:** 200, `data: {}`, `message: "View recorded."`.
**Error codes:** `NOT_FOUND` (404 — no visible product with that slug; nothing counted); `RATE_LIMIT_EXCEEDED` (429 — not counted).
**Business rules:**
- Counts one product-page open toward the product's total for the current Nepal-time day (`ProductViewDaily`). The storefront calls it once per page open, fire and forget.
- **Identity-free by owner decision (2026-09-26):** no customer, session, IP, device or user agent is read into or stored with the count. A Bearer token, if sent, is ignored. The only per-visitor control is the per-IP throttle, which is held in the cache and never persisted.
- The orders trading report reads the totals (`product_views`); customer `product_viewed` activity events (recently viewed) are separate and unchanged.
**Query access pattern:** `selectors.get_published_product_id_by_slug` (one indexed `slug` lookup returning the id only), then `services.record_product_view`: `UPDATE … SET count = count + 1` on the `(product, day)` row; the day's first view inserts it, and an insert that loses a race to the unique constraint `uniq_product_view_day` falls back to the update (PostgreSQL race test in `tests/test_transaction_safety.py`). Two statements at most.

### 12.7 Brand detail — `GET /api/v1/inventory/public/brands/<slug>/`

**Policy key(s):** `inventory.storefront.brand_detail` (risk: low; requires `inventory.storefront.brands`)
**Response:** `data` = one active brand in the §12.2 shape: `{ "id", "name", "slug", "logo_url", "description" }` — the header of a brand's filtered listing.
**Error codes:** `NOT_FOUND` (404 — no brand with that slug, or the brand is inactive); `RATE_LIMIT_EXCEEDED` (429).
**Query access pattern:** `selectors.get_brand_by_slug_public` — one lookup on the unique `slug` index.

---

## 13. Public Media Streaming

Raw-bytes endpoints — they return the file, **not** the JSON envelope, with `Cache-Control: public, max-age=86400` when the storefront shows it, and `Cache-Control: private, no-store` for a staff preview of anything it does not show (a draft's or archived product's image, an inactive brand's logo or category's image) so no shared cache keeps it. Public, throttle scope `storefront_media` (600/minute/IP — one listing page loads up to 100 images, so they do not spend `storefront_read`). The three share one view base (`views._PublicMediaView`). Authentication is `authenticate.authentication.OptionalStaffJWTAuthentication`: a valid staff session authenticates (for previews), and any other token is ignored instead of refused. This is the only read path to `MEDIA_ROOT` (see the §14 block above).

### 13.1 Product image file — `GET /api/v1/inventory/images/<pk>/file/`

**Policy key(s):** `inventory.image.file` (risk: low)
**Request:** optional `?w=320|640|1024` — a WebP copy that wide (`Content-Type: image/webp`); the original when it is not wider than that or the copy is not built yet. Without `w`, the original.
**Response:** the image bytes.
**Error codes:** `VALIDATION_ERROR` (400, JSON envelope — any other `w`); `NOT_FOUND` (404 — unknown image, or the owning product is not one the storefront shows: a draft, an archived product, or one under an inactive brand, category or department — the same rule as §12, `selectors.is_product_publicly_visible`; such imagery is unreachable publicly, while a staff session still previews it).

**Query access pattern:** `selectors.product_images_with_visibility` — the image row with its product's storefront visibility annotated as an `Exists()` over `publicly_visible_q`, so the stream reads the row and its gate in one query.

### 13.2 Brand logo file — `GET /api/v1/inventory/brands/<pk>/logo/`

**Policy key(s):** `inventory.brand.logo` (risk: low)
**Response:** the logo bytes.
**Error codes:** `NOT_FOUND` (404 — unknown brand, inactive brand, or no logo set).

### 13.3 Category image file — `GET /api/v1/inventory/categories/<pk>/image/`

**Policy key(s):** `inventory.category.image` (risk: low)
**Response:** the category's header image bytes. A staff session may also fetch an inactive category's image.
**Error codes:** `NOT_FOUND` (404 — unknown category, inactive category, or no image set).

---

## Error code reference

All inventory codes are defined in `inventory/constants.py` (`ErrorCode`). Domain errors map to HTTP status in `views._domain_error`: in-use (PROTECT) conflicts and the oversell guard are 409; every other domain error is 400. Generic codes (`VALIDATION_ERROR`, `AUTHENTICATION_REQUIRED`, `PERMISSION_DENIED`, `NOT_FOUND`, `RATE_LIMIT_EXCEEDED`) come from `core/constants.py` via serializer validation and the global exception handler.

| Code | HTTP | Notes |
|---|---|---|
| `INVENTORY_DEPARTMENT_IN_USE` | 409 | Delete blocked — categories reference the department (PROTECT) |
| `INVENTORY_CATEGORY_IN_USE` | 409 | Delete blocked — children or products reference the category |
| `INVENTORY_CATEGORY_TREE_INVALID` | 400 | Department mismatch, depth > 3 (counting a moved subtree), department change on a category with children, cycle, or self-parent |
| `INVENTORY_CATEGORY_TYPE_LOCKED` | 400 | `product_type` change while products exist in the category |
| `INVENTORY_BRAND_IN_USE` | 409 | Delete blocked — products reference the brand |
| `INVENTORY_PRODUCT_TYPE_IN_USE` | 409 | Delete blocked — categories/attributes/products reference the type |
| `INVENTORY_ATTRIBUTE_TYPE_LOCKED` | 400 | `value_type` change after values exist |
| `INVENTORY_ATTRIBUTE_IN_USE` | 409 | Delete blocked — values reference the attribute; or `product_type`/`is_variant_axis` change while links use its values |
| `INVENTORY_ATTRIBUTE_VALUE_INVALID` | 400 | `value_text` does not parse as the attribute's `value_type` |
| `INVENTORY_ATTRIBUTE_VALUE_IN_USE` | 409 | Delete blocked — product/variant links reference the value; or a move of such a value to another attribute |
| `INVENTORY_PRODUCT_CATEGORY_INVALID` | 400 | Category is not a leaf, or type-incompatible move with coordinated variants |
| `INVENTORY_PRODUCT_STATUS_INVALID` | 400 | Illegal lifecycle transition (publish a published / archive a non-published) |
| `INVENTORY_PRODUCT_PUBLISH_BLOCKED` | 400 | Publish without active variant/image; also, on a published product, deleting its last image, deactivating or deleting its last active variant, or deleting a variant whose bound images are its last ones |
| `INVENTORY_PRODUCT_DELETE_BLOCKED` | 400 | Hard delete of anything but a never-published, movement-free draft, or of a draft another app protects (review, order line) |
| `INVENTORY_VARIANT_COORDINATES_INVALID` | 400 | Non-axis attribute, wrong product type, duplicated axis, or variant-axis value sent to the product-level link endpoint |
| `INVENTORY_VARIANT_COORDINATES_TAKEN` | 400 | Another variant already uses this value combination |
| `INVENTORY_VARIANT_DELETE_BLOCKED` | 409 | Stock history or a PROTECT reference blocks the delete (deactivate instead) |
| `INVENTORY_IMAGE_VARIANT_MISMATCH` | 400 | Image's `variant` belongs to a different product |
| `INVENTORY_STOCK_INSUFFICIENT` | 409 | Consuming movement would take stock below 0 (oversell guard) |
| `INVENTORY_PRODUCT_SPEC_DUPLICATE` | 400 | The bulk spec payload repeats a `(group, label)` pair |
| `INVENTORY_STOCK_QUANTITY_INVALID` | 400 | Movement quantity is 0 |
| `INVENTORY_RELATED_SELF_LINK` | 400 | Product linked to itself |
| `INVENTORY_RELATED_DUPLICATE` | 400 | The pair is already linked |
| `VALIDATION_ERROR` | 400 | Serializer/filter validation failure; per-field messages in `error.details` (also a SKU taken by a concurrent request, under `sku`) |
| `AUTHENTICATION_REQUIRED` | 401 | No/invalid token on a staff endpoint |
| `PERMISSION_DENIED` | 403 | Authenticated but not `is_staff` |
| `NOT_FOUND` | 404 | Unknown/inaccessible record (including unpublished products on public surfaces) |
| `RATE_LIMIT_EXCEEDED` | 429 | Throttle tripped (public scopes above); carries `Retry-After` |
