# Session 20260818_1354 — audit, authenticate, core, inventory

Branch `rebuild_on_template_20260818_1300`. The remake bootstrap session: platform infrastructure, `authenticate`, and `audit` ported onto the repository (adapted to Microworld identity; `lead_manager` tier renamed `staff`); the `inventory` app built new. Legacy apps removed from the branch (preserved on `main` at `ba10af0`).

## Core

## 1. Module
- Name: core (platform infrastructure — no business endpoints of its own beyond `core.policy_engine`)
- Base path: `/api/v1/`, plus `/health/`, `/ready/`, `/admin/` outside it
- Auth: Bearer access token (SimpleJWT, session-bound) unless an endpoint is explicitly public

## 2. Conventions
- Response: `{ success, message, data, meta }`; resource always under `data`
- Error: `{ success: false, error: { code, message, details }, meta }`; `details` always present, `{}` when empty
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `PERMISSION_DENIED` (403)
- Pagination: `?page=`/`?page_size=` (default 20, max 100, over-max clamped); `data` is the bare array; `meta` carries `count`, `page`, `page_size`, `next`, `previous` (absolute URLs or null)
- IDs: UUID strings; some resources addressed by slug or key
- Times: ISO 8601 UTC
- List/search/filter/order params: per app

## 3. Models
- No new core-owned resources this session.

## 4. Enums
- No changes this session.

## 5. Dependency order
- `core` needs nothing; every app needs `core`.
- **Start here:** not applicable (infrastructure).

## 6. Endpoints
- No core endpoint changes this session. `core.policy_engine`'s 7 read-only endpoints ported unchanged; registry artifacts regenerated for the Microworld surface (31 → 82 registered endpoints after inventory).

## 7. Flows
- No core flow changes this session.

## 8. Gaps
- Throttle scopes `storefront_read` (120/minute/IP) and `storefront_search` (60/minute/IP) added to settings for inventory's public surface; rate-limit state still not exposed in response headers.

## Authenticate

## 1. Module
- Name: authenticate (ported this session, adapted to Microworld)
- Base path: `/api/v1/auth/`
- Auth: public login/refresh; everything else Bearer

## 2. Conventions
- As core §2. App-specific `AUTH_*` error codes per its `INTEGRATION.md` §3.

## 3. Models
- **User** — as ported; `authority_type` values renamed: the third tier is now `staff` (was `lead_manager`).
- **AuthSession**, **AuthEvent** — ported unchanged.

## 4. Enums
- `User.authority_type: superadmin | admin | staff` (rename of the third value; no route changes)
- Cookie name in production: `microworld_refresh` (was `grandway_refresh`)
- TOTP issuer default: `Microworld`

## 5. Dependency order
- `User` needs nothing (bootstrap superadmin via shell). **Start here:** `bootstrap_superadmin`, then `POST /api/v1/auth/login/`.

## 6. Endpoints
- No routes added, changed, or retired this session — the ported endpoint set is live as documented in `authenticate/docs/INTEGRATION.md`. The `staff` tier rename is a value rename inside existing payloads.

## 7. Flows
- Unchanged from the ported flow file (`concepts/authenticate_flows.md`, adapted wording).

## 8. Gaps
- The `staff` tier does not carry `is_staff`, so it currently reaches no admin surface in any app (see core `INTEGRATION.md` §10); widening it is a pending authorization decision.
- Customer (shopper) identity is not part of this app — planned for `customers`.

## Audit

## 1. Module
- Name: audit (ported this session, adapted to Microworld)
- Base path: `/api/v1/audit/`
- Auth: Bearer + `is_staff`

## 2. Conventions
- As core §2; app codes per its `INTEGRATION.md` §3.

## 3. Models
- **AuditEvent** — ported unchanged.

## 4. Enums
- No changes this session.

## 5. Dependency order
- Events are written by other apps via service call; a reader only needs a staff token. **Start here:** `GET /api/v1/audit/events/`.

## 6. Endpoints
- No routes added, changed, or retired this session. Emitter population changed: `inventory` now writes an event for every staff catalogue/stock mutation (actions: `department_created`…`stock_movement_recorded`, per `inventory/docs/API.md`).

## 7. Flows
- Unchanged; example payload values in docs re-seated from grandway domains to Microworld ones.

## 8. Gaps
- `entity_type` vocabulary convention (dotted vs bare) still unsettled; `inventory` emits bare types (`product`, `variant`, `category`, …) while `authenticate` emits dotted (`authenticate.user`).

## Inventory

## 1. Module
- Name: inventory (new this session)
- Base path: `/api/v1/inventory/`
- Auth: admin surfaces Bearer + `is_staff`; everything under `public/` plus the two media routes is PUBLIC (no auth, scoped throttles)

## 2. Conventions
- Response/error/pagination: as core §2
- Domain error statuses: `*_IN_USE`, `INVENTORY_STOCK_INSUFFICIENT`, `INVENTORY_VARIANT_DELETE_BLOCKED` → 409; other `INVENTORY_*` codes → 400; missing records → generic `NOT_FOUND` (404)
- Paginated lists: admin product list, per-variant stock movements, low-stock, public product list; every other list is a bare array with `meta: {}`
- Public listing filter params: `category` (slug, includes descendants), `brands` (comma slugs), `price_min`/`price_max`, `in_stock`, `featured`, `values` (comma AttributeValue UUIDs — OR within an attribute, AND across), `q`, `ordering` (`newest | price_asc | price_desc | featured | name`), `include_facets` (facets under `meta.facets`)
- IDs: UUID; public product detail addressed by `slug`
- Money: NPR decimal strings

## 3. Models
- **Department** — `{ id, name, slug, description, display_order, is_active, created_at, updated_at }`
- **Category** — `{ id, department, parent?, product_type?, name, slug, description, display_order, is_active, created_at, updated_at }`
- **Brand** — `{ id, name, slug, logo?, description, is_active, created_at, updated_at }`
- **ProductType** — `{ id, name, description, created_at, updated_at }`
- **Attribute** — `{ id, product_type, name, code, value_type [enum], unit, is_filterable, is_variant_axis, display_order, created_at, updated_at }`
- **AttributeValue** — `{ id, attribute, value_text, value_number?, display_order, created_at, updated_at }`
- **ProductAdminRow** — `{ id, name, slug, brand, brand_name, category, category_name, status [enum], is_featured, variant_count, created_at, updated_at }`
  - retrieve adds: `product_type, short_description, description, tags:json, warranty_months?, warranty_note, release_year?, published_at?, meta_title, meta_description, variants, images, specifications, attribute_links:json, related:json`
- **VariantAdmin** — `{ id, sku, name_suffix, price, compare_at_price?, cost_price?, stock_cached, low_stock_threshold, availability [enum], is_default, is_active, barcode, weight_grams?, coordinates:json, created_at, updated_at }`
- **VariantPublic** — `{ id, sku, name_suffix, price, compare_at_price?, availability [enum], coordinates:json }` (no cost, no raw stock)
- **ProductCard** — `{ id, name, slug, brand_name, category_slug, short_description, is_featured, price?, compare_at_price?, availability [enum], primary_image? }`
  - detail adds: `brand:BrandPublic, description, tags:json, warranty_months?, warranty_note, release_year?, variants:[VariantPublic], images, specifications, attributes:json, related:json`
- **Image** — `{ id, variant?, url, alt_text, display_order, is_primary }` (`url` is the streaming endpoint path)
- **SpecificationRow** — `{ group, label, value, display_order }`
- **StockMovementRead** — `{ id, quantity, reason [enum], reference, note, created_by_username?, created_at }`
- **RelatedLink** — `{ id, from_product, to_product, relation [enum] }`

## 4. Enums
- `Attribute.value_type: text | integer | decimal | boolean`
- `Product.status: draft | published | archived`
- `availability: in_stock | low_stock | out_of_stock` (derived, never stored)
- `StockMovement.reason: initial | goods_received | sale | cancellation_return | correction | damage` (`sale`/`cancellation_return` order-driven only)
- `RelatedLink.relation: accessory | similar`

## 5. Dependency order
- `Category` needs `Department` (and a `ProductType` to hold products)
- `Attribute` needs `ProductType`; `AttributeValue` needs `Attribute`
- `Product` needs `Brand` + a leaf `Category`
- `ProductVariant` needs `Product` (+ `AttributeValue` coordinates for its axes)
- `StockMovement` needs `ProductVariant`; publish needs ≥1 active variant + ≥1 image
- **Start here:** `Department`

## 6. Endpoints
All 51 endpoints are new this session; the full contract is `inventory/docs/INTEGRATION.md` §7. Summary blocks:

### Taxonomy (Department / Category / Brand / ProductType / Attribute / AttributeValue) — `/api/v1/inventory/<resource>/`
**Use it when:** building or maintaining the catalogue structure (admin tree/brand/type screens).
**Methods:**
- `GET` + `POST` on the collection
- `PATCH` + `DELETE` on `/<id>/`
**Send (create/update):**
- the model's writable fields (§3); `AttributeValue.value_number` is server-derived
**Returns:** the model | list[the model] (unpaginated bare arrays)
**Notes:**
- `?product_type=` filters attributes; `?attribute=` filters attribute values
- category tree: max depth 3, child department must match parent, `product_type` locked while products exist; attribute `value_type` locked once values exist
**Errors:**
- `INVENTORY_*_IN_USE` (409) — PROTECT-referenced record on DELETE
- `INVENTORY_CATEGORY_TREE_INVALID`, `INVENTORY_CATEGORY_TYPE_LOCKED`, `INVENTORY_ATTRIBUTE_TYPE_LOCKED`, `INVENTORY_ATTRIBUTE_VALUE_INVALID` (400)

### Product (admin) — `/api/v1/inventory/products/`
**Use it when:** the admin product table and editor.
**Methods:**
- `GET` (paginated; `?status= ?category= ?brand= ?q= ?featured=`) + `POST` on the collection
- `GET` + `PATCH` + `DELETE` on `/<id>/`
**Send (create/update):** name, slug, brand, category, copy/SEO/tags/warranty/release_year/is_featured
**Returns:** ProductAdminRow | ProductAdminDetail
**Notes:**
- `product_type` copied from the leaf category; `created_by` auto-set; DELETE only for never-published drafts without stock history
**Errors:**
- `INVENTORY_PRODUCT_CATEGORY_INVALID`, `INVENTORY_PRODUCT_DELETE_BLOCKED` (400)

### Product lifecycle & composition — `/api/v1/inventory/products/<id>/…`
**Use it when:** the product editor's publish/archive buttons and Variants / Specifications / Attributes / Images / Related tabs.
**Methods:**
- `POST /publish/`, `POST /archive/`
- `PUT /specifications/` (bulk replace), `PUT /attributes/` (bulk replace product-level values)
- `POST /variants/`, `POST /images/` (multipart), `POST /related/`
**Send (create/update):**
- variants: sku, price, compare_at_price?, cost_price?, flags, `attribute_value_ids` (axis coordinates)
- images: file + alt_text (+ variant?, display_order, is_primary)
- specifications: bare array of `{group,label,value}`
- related: `to_product`, `relation`
**Returns:** ProductAdminDetail (lifecycle/composition PUTs) | VariantAdmin | Image | RelatedLink
**Notes:**
- publish requires ≥1 active variant and ≥1 image; first variant auto-default; first image auto-primary; sku stored uppercase
**Errors:**
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED`, `INVENTORY_PRODUCT_STATUS_INVALID`, `INVENTORY_PRODUCT_SPEC_DUPLICATE`, `INVENTORY_VARIANT_COORDINATES_INVALID`, `INVENTORY_VARIANT_COORDINATES_TAKEN`, `INVENTORY_IMAGE_VARIANT_MISMATCH`, `INVENTORY_RELATED_SELF_LINK`, `INVENTORY_RELATED_DUPLICATE` (400)

### Variant / image / related mutation — `/api/v1/inventory/{variants|images|related}/<id>/`
**Use it when:** editing or removing one variant/image/link from the editor tabs.
**Methods:**
- `PATCH` + `DELETE` on variants and images; `DELETE` on related links
**Send (create/update):** as the create shapes; image PATCH is metadata-only (file immutable)
**Returns:** VariantAdmin | Image | none (deletes return a message envelope)
**Errors:**
- `INVENTORY_VARIANT_DELETE_BLOCKED` (409) — history or references; deactivate instead
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400) — deleting a published product's last image

### Stock — `/api/v1/inventory/variants/<id>/stock-movements/` and `/api/v1/inventory/variants/low-stock/`
**Use it when:** the stock screen: per-variant ledger, "record movement", low-stock dashboard.
**Methods:**
- `GET` (paginated ledger, newest first) + `POST` on `/stock-movements/`
- `GET /variants/low-stock/` (paginated)
**Send (create/update):** quantity (signed, ≠0), reason, reference?, note?
**Returns:** StockMovementRead | list[VariantAdmin] (low-stock)
**Notes:**
- append-only; oversell-guarded under a row lock; `sale`/`cancellation_return` reserved for the orders app
**Errors:**
- `INVENTORY_STOCK_INSUFFICIENT` (409)
- `INVENTORY_STOCK_QUANTITY_INVALID` (400)

### Public storefront — `/api/v1/inventory/public/…` + media routes
**Use it when:** every storefront screen: navigation, category listing with facet sidebar, search, product page.
**Methods:**
- `GET /public/navigation/`, `GET /public/brands/`
- `GET /public/products/` (paginated; the §2 filter set; `include_facets=true` → `meta.facets`)
- `GET /public/products/<slug>/`
- `GET /public/search/autocomplete/?q=` (min 2 chars, ≤10 names)
- `GET /images/<id>/file/`, `GET /brands/<id>/logo/` (byte streams, `Cache-Control: public, max-age=86400`)
**Send (create/update):** none — the entire public surface is read-only
**Returns:** DepartmentNav | list[BrandPublic] | list[ProductCard] | ProductDetailPublic | list[string] | image bytes
**Notes:**
- published products / active records only; drafts, archived, and unknown slugs are indistinguishable 404s; unpublished products' images 404 on the stream
**Errors:** none beyond `VALIDATION_ERROR` for malformed filters

## 7. Flows
- **Build the catalogue (admin):** departments → product type + attributes/values → category (leaf) → product (draft) → variants with coordinates → specs + attribute links + images → initial stock → publish.
  - publish refused (`INVENTORY_PRODUCT_PUBLISH_BLOCKED`) until ≥1 active variant and ≥1 image exist.
- **Receive stock (staff):** find variant → `POST …/stock-movements/` (`goods_received`) → availability updates storefront-wide.
- **Shop (visitor):** `public/navigation/` → `public/products/?category=<slug>&include_facets=true` → refine by `brands`/`values`/`price_min`/`price_max`/`in_stock` → `public/products/<slug>/` → related strip.
- **Search (visitor):** autocomplete (`?q=`, debounced) → listing with `?q=` → same facet refinement.
- **Sell (system, next session):** the orders app consumes/restores stock through `inventory.services.consume_stock_for_sale` / `restore_stock` — ledger rows carry the order number as `reference`.

## 8. Gaps
- Numeric attribute range filters (`ram >= 16` as a range, not value multiselect) not yet implemented — `values` id-multiselect only; `AttributeValue.value_number` and its index are in place for it.
- Facet counts computed live per request; no caching until measured slow (one-level rule).
- The `staff` authority tier cannot reach any admin endpoint yet (interim `is_staff` gate) — pending per-app authority design (§28 item 5).
- Image URLs are relative paths; no host is published.
- Request/response body schemas not machine-readable (OpenAPI carries routes/keys only).
