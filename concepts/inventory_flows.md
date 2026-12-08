# FLOWS — Inventory

**Owner app:** `inventory`
**Updated:** 2026-12-08
**Purpose:** The user-flow binding layer for the inventory app — connects the product intent in
`concepts/inventory.txt` to the callable endpoints in `backend/inventory/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

---

## Flow: Build the catalogue

- **Actor:** Admin
- **Goal:** Stand up classification, attributes, and a complete product, from empty taxonomy to a published storefront listing.
- **Entry point:** Admin / Catalogue tree

**Steps:**

1. **Admin / Catalogue tree** — create the navigation split and tree →
   `POST /api/v1/inventory/departments/` (`inventory.department.create`), then
   `POST /api/v1/inventory/categories/` (`inventory.category.create`) per node, binding leaf
   categories to a product type.
   - **Requires state:** an administrator token; a category's department must exist (and match its parent's).
   - **Side effects:** one central audit event per write **(cross-app: audit)**; active nodes appear in the public navigation immediately.
   - *Failure — `INVENTORY_CATEGORY_TREE_INVALID`:* inline error on the tree form — wrong department, depth > 3 (a drag that would push a category's own subcategories below the third level counts), a department change on a category that has subcategories (move them first), or a cycle.
2. **Admin / Catalogue tree** — create brands and product types with their attribute sets →
   `POST /api/v1/inventory/brands/` (`inventory.brand.create`),
   `POST /api/v1/inventory/product-types/` (`inventory.product_type.create`),
   `POST /api/v1/inventory/attributes/` (`inventory.attribute.create`),
   `POST /api/v1/inventory/attribute-values/` (`inventory.attribute_value.create`).
   - **Requires state:** the product type exists before its attributes; an attribute exists before its values.
   - **Side effects:** audit events; `is_filterable` attributes become storefront facets once products link their values. A colour axis set to `display_as: swatch`, with a `swatch_hex` on each value, shows as colour dots on product cards and in the variant picker.
   - *Failure — `INVENTORY_ATTRIBUTE_VALUE_INVALID`:* inline field error — the value text does not parse as the attribute's type (when a value is moved to another attribute, the new attribute's type).
   - *Failure — `INVENTORY_ATTRIBUTE_IN_USE` (409) on `PATCH /api/v1/inventory/attributes/<id>/` (`inventory.attribute.update`):* the attribute's product type or variant-axis flag cannot change while products or variants use its values; disable those two controls once the attribute is in use.
   - *Failure — `INVENTORY_ATTRIBUTE_VALUE_IN_USE` (409) on `PATCH /api/v1/inventory/attribute-values/<id>/` (`inventory.attribute_value.update`):* a value in use cannot move to another attribute.
3. **Admin / Product editor (Basics tab)** — create the draft product →
   `POST /api/v1/inventory/products/` (`inventory.product.create`)
   - **Requires state:** a leaf category (bound to a product type) and a brand.
   - **Side effects:** audit event; `product_type` auto-copied from the category; the draft is invisible to the storefront.
   - *Failure — `INVENTORY_PRODUCT_CATEGORY_INVALID`:* blocking dialog — the chosen category is structural, not a leaf.
   - *Later category change* (`PATCH /api/v1/inventory/products/<id>/`, `inventory.product.update`): moving to a category of another product type deletes the product-level attribute links of the old type; reload the Attributes tab and set the new type's values (step 5).
4. **Admin / Product editor (Variants tab)** — add SKU-bearing variants with coordinates →
   `POST /api/v1/inventory/products/<id>/variants/` (`inventory.variant.create`)
   - **Requires state:** the product exists; coordinate values are variant-axis attributes of the product's type, one per axis.
   - **Side effects:** audit event; the first variant becomes the default automatically.
   - *Failure — `INVENTORY_VARIANT_COORDINATES_TAKEN`:* inline error on the variant grid row — the combination already exists (including "no coordinates": a product holds only one variant without them).
   - *Failure — `VALIDATION_ERROR` on `sku`:* inline field error — SKU already taken, in any letter case (also when another editor saved it a moment earlier).
5. **Admin / Product editor (Specifications / Attributes tabs)** — fill the spec sheet and the product-level facet values →
   `PUT /api/v1/inventory/products/<id>/specifications/` (`inventory.product.set_specifications`),
   `PUT /api/v1/inventory/products/<id>/attributes/` (`inventory.product.set_attributes`)
   - **Requires state:** the product exists; attribute values belong to its type and are not variant axes.
   - **Side effects:** both replace wholesale; audit events.
   - *Failure — `INVENTORY_VARIANT_COORDINATES_INVALID`:* inline error — a variant-axis value was sent to the product-level tab; set it on a variant instead.
6. **Admin / Product editor (Images tab)** — upload the gallery →
   `POST /api/v1/inventory/products/<id>/images/` (`inventory.image.create`), reorder/re-flag via
   `PATCH /api/v1/inventory/images/<id>/` (`inventory.image.update`)
   - **Requires state:** the product exists; files are JPEG/PNG/WEBP ≤ 5 MB.
   - **Side effects:** audit events; first upload becomes the primary image. The stored file is re-encoded without metadata (a phone photo's GPS position and camera details are dropped) and turned upright from its EXIF orientation, so the preview shows exactly what shoppers get.
   - *Failure — `VALIDATION_ERROR` on `image`:* inline uploader error — oversize or not a decodable image.
7. **Admin / Stock** — record opening stock per variant →
   `POST /api/v1/inventory/variants/<id>/stock-movements/` (`inventory.stock_movement.create`) with `reason=initial`
   - **Requires state:** the variant exists.
   - **Side effects:** ledger row appended; `stock_cached` and availability update; audit event.
8. **Admin / Product editor** — publish →
   `POST /api/v1/inventory/products/<id>/publish/` (`inventory.product.publish`)
   - **Requires state:** ≥ 1 active variant AND ≥ 1 image on the product.
   - **Side effects:** the product appears on every storefront surface at once; `published_at` set on first publish; audit event.
   - *Failure — `INVENTORY_PRODUCT_PUBLISH_BLOCKED`:* blocking dialog listing the missing pieces (variant/image); deep-link to the offending tab.

## Flow: Receive stock

- **Actor:** Staff
- **Goal:** Book arrived goods (or corrections/damage) against the right variant, with the reason on record.
- **Entry point:** Admin / Stock

**Steps:**

1. **Admin / Stock** — find the variant with the SKU picker →
   `GET /api/v1/inventory/variants/?q=<sku or product name>` (`inventory.variant.list`). Each row carries `product_id`/`product_name`, so no product read is needed.
   - **Requires state:** an administrator token.
   - **Side effects:** none.
   - *Failure — `VALIDATION_ERROR`:* a malformed `active`/`product_status`/`on_offer` filter; fix it from `error.details`.
2. **Admin / Stock** — record the movement →
   `POST /api/v1/inventory/variants/<id>/stock-movements/` (`inventory.stock_movement.create`)
   with signed `quantity`, `reason` (`goods_received` / `correction` / `damage`), `note`/`reference`.
   - **Requires state:** the variant exists; a negative quantity needs enough stock on hand.
   - **Side effects:** ledger row appended, `stock_cached` updated atomically — availability changes storefront-wide; audit event.
   - *Failure — `INVENTORY_STOCK_INSUFFICIENT` (409):* blocking dialog showing on-hand vs requested; suggest a recount.
   - *Failure — `VALIDATION_ERROR` on `reason`:* `sale`/`cancellation_return` are order-driven and cannot be recorded by hand.
3. **Admin / Stock** — review the ledger and the low-stock board →
   `GET /api/v1/inventory/variants/<id>/stock-movements/?reason=&date_from=&date_to=` (`inventory.stock_movement.list`),
   `GET /api/v1/inventory/variants/low-stock/` (`inventory.variant.low_stock`). Low-stock rows carry `product_id`/`product_name` for linking back.
   - **Requires state:** an administrator token.
   - **Side effects:** none.
   - *Failure — `VALIDATION_ERROR`:* unknown `reason`, a bad date, or `date_to` before `date_from`.

## Flow: Shop the catalogue

- **Actor:** Anonymous visitor / Customer
- **Goal:** Land, drill into a category, facet-filter, and reach a product detail with a variant picked.
- **Entry point:** Store / Category listing

**Steps:**

1. **Store / Category listing** — render the header navigation and brand strip →
   `GET /api/v1/inventory/public/navigation/` (`inventory.storefront.navigation`),
   `GET /api/v1/inventory/public/brands/` (`inventory.storefront.brands`)
   - **Requires state:** none (public; throttled per IP). Every storefront call may carry the shopper's token — public routes ignore it, never 401.
   - **Side effects:** none.
2. **Store / Category listing** — load the listing with the facet panel →
   `GET /api/v1/inventory/public/products/?category=<slug>&include_facets=true` (`inventory.storefront.browse`)
   - **Requires state:** none; refine with `brands`, `price_min`/`price_max`, `in_stock`, `on_sale`, `release_year`/`release_year_min`, `release_years` (the release-year facet's multiselect), `values` (facet value ids), numeric sliders as `attr.<code>_min`/`attr.<code>_max` (e.g. `attr.ram_min=16`, slider ends from the facet's `min`/`max`), `ordering` (including `rating`, `popular` and `discount`), `page`. A sale strip is `?on_sale=true&ordering=discount`: every card it returns shows a strike-through. A department link lists `?department=<slug>` instead of a category. A collection page lists `?collection=<slug>` instead: the collection's products in the admin's order (`ordering=curated`, the default there), with the same filters, sorts and facets; its header comes from the content module (`content.storefront.collection`) **(cross-app: content)**.
   - **Side effects:** none. Facets arrive under `meta.facets` and are disjunctive: keep showing every option of a group after the shopper ticks one — no second request for sibling options. Attribute facets appear whenever the listing has one product type; one with `display_as: swatch` draws its values as colour dots from each value's `swatch_hex`. The listing header uses the category's `description`, `image_url`, `meta_title` and `meta_description` from step 1's navigation. Each card carries `default_variant` (so "Add to cart" can post it straight to the orders module), `price_min`/`price_max` (show "from `price_min`" when they differ — the price sorts use it) and `rating_average`/`rating_count` for stars, `swatches` for the colour dots under the image, and `deal` — when set, show `deal.price` as the price with the card's `price` struck through (a deal takes the strike-through over `compare_at_price`) and a countdown to `deal.ends_at`; the deal comes from the promotions module's live campaigns **(cross-app: promotions)**. Price filters and price sorts keep using the regular price.
   - *Failure — `VALIDATION_ERROR`:* fix the offending param from `error.details`; treat an unknown category slug as a 404-style empty state. Send booleans (`in_stock`, `on_sale`, `featured`, `include_facets`) only as `true`/`false`; `yes` is refused.
   - *Brand listing (`?brands=<slug>`):* the header comes from `GET /api/v1/inventory/public/brands/<slug>/` (`inventory.storefront.brand_detail`) — name, logo, description; a 404 means the brand is gone, so show the empty state.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* back off for `Retry-After` seconds.
3. **Store / Product detail** — open a card →
   `GET /api/v1/inventory/public/products/<slug>/` (`inventory.storefront.detail`)
   - **Requires state:** the product is published, under an active brand, an active category and an active department.
   - **Side effects:** none. A `video_url` (https) adds a video button — embed only allow-listed players, else link out. Variant picker chips come from `variants[].coordinates` (label with `unit`, e.g. "16 GB"; draw a `display_as: swatch` axis as colour dots from `swatch_hex`), preselecting the variant with `is_default`; spec accordion from `specifications`; related strip from `related`, whose entries are full cards (image, price, availability, deal) needing no further call. Each variant carries its own `deal` (or null): show the selected variant's deal price, the regular price struck through and "Deal ends in …" from `deal.ends_at`; `deal.code` is the offer code for the WhatsApp message.
   - *Failure — `NOT_FOUND`:* the product was unpublished/archived (or its brand, category or department deactivated) since the listing loaded — show not-found with a back-to-category link.
4. **Store / Product detail** — count the view, once per page open, without waiting →
   `POST /api/v1/inventory/public/products/<slug>/view/` (`inventory.storefront.record_view`)
   - **Requires state:** the detail GET in step 3 succeeded (the storefront shows the product).
   - **Side effects:** the product's view count for today (Nepal time) goes up by one. It feeds the admin Today board's product views **(read by: orders, `orders.report.trading`)**. Nothing about the visitor is stored.
   - *Failure — any error, including `RATE_LIMIT_EXCEEDED` (429):* ignore it; never retry and never block the page.
5. **Store / Product detail** — render imagery →
   `GET /api/v1/inventory/images/<id>/file/` (`inventory.image.file`) per gallery entry,
   `GET /api/v1/inventory/brands/<id>/logo/` (`inventory.brand.logo`) for the brand mark.
   - **Requires state:** the storefront shows the owning product (published, under an active brand, category and department) / brand active. Otherwise 404, except for a staff session previewing.
   - **Side effects:** none (raw bytes, browser-cacheable for a day; a staff preview of an unpublished image is `private, no-store`). In grids request `?w=320` / `?w=640` (a `srcset`), keeping the full-size URL for the zoomable gallery; a category header is `GET /api/v1/inventory/categories/<id>/image/` (`inventory.category.image`). Images have their own per-IP throttle (`storefront_media`, 600/minute), so a full grid does not eat into the page reads.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* show the placeholder and retry after `Retry-After`.

## Flow: Search

- **Actor:** Anonymous visitor / Customer
- **Goal:** Type into the search box, get suggestions, land on ranked results with the same facet shell.
- **Entry point:** Store / Search results

**Steps:**

1. **Store / Search results (search box)** — suggest while typing (debounced, ≥ 2 chars) →
   `GET /api/v1/inventory/public/search/autocomplete/?q=<term>` (`inventory.storefront.autocomplete`)
   - **Requires state:** none.
   - **Side effects:** none. Returns `products` (up to 10, with slug, image and price — a pick opens the product page directly), `categories` and `brands` (up to 5 each — a pick opens the listing with `?category=` / `?brands=`). With no substring hit, `products` holds the closest names. Pressing Enter instead runs step 2 with the typed term.
   - *Failure — `VALIDATION_ERROR` on `q`:* over 200 characters or containing a NUL character; stop suggesting and keep the typed text (trim the box to 200 characters).
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* increase the debounce; the scope is 60/minute/IP.
2. **Store / Search results** — run the search into the listing shell →
   `GET /api/v1/inventory/public/products/?q=<term>&include_facets=true` (`inventory.storefront.browse`)
   - **Requires state:** none. Substring match on name/brand/category/tags; when that finds nothing, a typo-tolerant match on product and brand names (`thinkpda` → ThinkPad), best match first unless the shopper picked a sort.
   - **Side effects:** none. Same facets, sorting, and pagination as category browsing; a search whose results share a product type (e.g. "thinkpad") also gets attribute facets. A tag matches only on its own text, so punctuation-only terms (`[`, `"`) find nothing through tags.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* a listing request with `q` also spends the search bucket shared with autocomplete (60/minute/IP); keep the last results and retry after `Retry-After`.

## Flow: Publish lifecycle

- **Actor:** Admin
- **Goal:** Control exactly what the storefront shows: publish, take down, restore, or discard.
- **Entry point:** Admin / Product list

**Steps:**

1. **Admin / Product list** — filter to candidates →
   `GET /api/v1/inventory/products/?status=draft` (`inventory.product.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none.
2. **Admin / Product editor** — publish a ready draft →
   `POST /api/v1/inventory/products/<id>/publish/` (`inventory.product.publish`)
   - **Requires state:** ≥ 1 active variant and ≥ 1 image.
   - **Side effects:** storefront-visible immediately; audit event.
   - *Failure — `INVENTORY_PRODUCT_PUBLISH_BLOCKED`:* blocking dialog listing blockers.
3. **Admin / Product list** — take a live product down →
   `POST /api/v1/inventory/products/<id>/archive/` (`inventory.product.archive`)
   - **Requires state:** `status=published`.
   - **Side effects:** leaves every public surface (listing, detail, related strips, image streaming); stays admin-visible and order-referencable; audit event.
   - *Failure — `INVENTORY_PRODUCT_STATUS_INVALID`:* only published products archive; drafts are deleted or left as drafts.
   - *While live:* a published product keeps one active variant and one image. Deactivating or deleting its last active variant (`PATCH`/`DELETE /api/v1/inventory/variants/<id>/`, `inventory.variant.update` / `inventory.variant.delete`), deleting its last image (`inventory.image.delete`), or deleting a variant whose images are its last ones is refused with `INVENTORY_PRODUCT_PUBLISH_BLOCKED` — archive first. Deleting a variant takes its bound images with it; the default moves to another active variant.
4. **Admin / Product editor** — restore an archived product →
   `POST /api/v1/inventory/products/<id>/publish/` (`inventory.product.publish`) — same endpoint, `archived → published`.
   - **Requires state:** publish preconditions still hold.
   - **Side effects:** back on the storefront; `published_at` unchanged (first-publish timestamp).
5. **Admin / Product editor** — discard a stillborn draft →
   `DELETE /api/v1/inventory/products/<id>/` (`inventory.product.delete`)
   - **Requires state:** never published, no stock history.
   - **Side effects:** hard delete, image files removed from storage; audit event.
   - *Failure — `INVENTORY_PRODUCT_DELETE_BLOCKED`:* blocking dialog — archive instead (also when a review or an order line still references the draft).

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `inventory.department.list` | `GET /api/v1/inventory/departments/` | Build the catalogue | Tree pane source (admin) |
| `inventory.department.read` | `GET /api/v1/inventory/departments/<id>/` | — | `admin utility — one record for a deep link or refresh, same shape and counts as a list row` |
| `inventory.department.create` | `POST /api/v1/inventory/departments/` | Build the catalogue | |
| `inventory.department.update` | `PATCH /api/v1/inventory/departments/<id>/` | Build the catalogue | Rename/reorder/deactivate in the tree pane |
| `inventory.department.delete` | `DELETE /api/v1/inventory/departments/<id>/` | — | `admin utility — guarded cleanup of an unused department, not a journey step` |
| `inventory.category.list` | `GET /api/v1/inventory/categories/` | Build the catalogue | Tree pane source (admin); `product_count`/`product_count_total` per row |
| `inventory.category.read` | `GET /api/v1/inventory/categories/<id>/` | — | `admin utility — one record for a deep link or refresh, same shape and counts as a list row` |
| `inventory.category.create` | `POST /api/v1/inventory/categories/` | Build the catalogue | |
| `inventory.category.update` | `PATCH /api/v1/inventory/categories/<id>/` | Build the catalogue | Includes type binding + drag-order |
| `inventory.category.delete` | `DELETE /api/v1/inventory/categories/<id>/` | — | `admin utility — guarded cleanup, 409 while referenced` |
| `inventory.brand.list` | `GET /api/v1/inventory/brands/` | Build the catalogue | Admin brand manager; `product_count` per row |
| `inventory.brand.read` | `GET /api/v1/inventory/brands/<id>/` | — | `admin utility — one record for a deep link or refresh, same shape and counts as a list row` |
| `inventory.brand.create` | `POST /api/v1/inventory/brands/` | Build the catalogue | |
| `inventory.brand.update` | `PATCH /api/v1/inventory/brands/<id>/` | Build the catalogue | Logo replace rides this; `logo: null` removes it |
| `inventory.brand.delete` | `DELETE /api/v1/inventory/brands/<id>/` | — | `admin utility — guarded cleanup, 409 while referenced` |
| `inventory.product_type.list` | `GET /api/v1/inventory/product-types/` | Build the catalogue | |
| `inventory.product_type.read` | `GET /api/v1/inventory/product-types/<id>/` | — | `admin utility — one record for a deep link or refresh, same shape and counts as a list row` |
| `inventory.product_type.create` | `POST /api/v1/inventory/product-types/` | Build the catalogue | |
| `inventory.product_type.update` | `PATCH /api/v1/inventory/product-types/<id>/` | Build the catalogue | |
| `inventory.product_type.delete` | `DELETE /api/v1/inventory/product-types/<id>/` | — | `admin utility — guarded cleanup, 409 while referenced` |
| `inventory.attribute.list` | `GET /api/v1/inventory/attributes/` | Build the catalogue | `?product_type=` scoping in the type editor |
| `inventory.attribute.read` | `GET /api/v1/inventory/attributes/<id>/` | — | `admin utility — one record for a deep link or refresh, same shape and counts as a list row` |
| `inventory.attribute.create` | `POST /api/v1/inventory/attributes/` | Build the catalogue | |
| `inventory.attribute.update` | `PATCH /api/v1/inventory/attributes/<id>/` | Build the catalogue | `display_as: swatch` for a colour axis; `value_type` locked once values exist; `product_type`/`is_variant_axis` locked while in use (409) |
| `inventory.attribute.delete` | `DELETE /api/v1/inventory/attributes/<id>/` | — | `admin utility — guarded cleanup, 409 while values exist` |
| `inventory.attribute_value.list` | `GET /api/v1/inventory/attribute-values/` | Build the catalogue | `?attribute=` scoping |
| `inventory.attribute_value.read` | `GET /api/v1/inventory/attribute-values/<id>/` | — | `admin utility — one record for a deep link or refresh, same shape and counts as a list row` |
| `inventory.attribute_value.create` | `POST /api/v1/inventory/attribute-values/` | Build the catalogue | |
| `inventory.attribute_value.update` | `PATCH /api/v1/inventory/attribute-values/<id>/` | Build the catalogue | `swatch_hex` for a swatch axis's colour; a used value cannot move to another attribute (409) |
| `inventory.attribute_value.delete` | `DELETE /api/v1/inventory/attribute-values/<id>/` | — | `admin utility — guarded cleanup, 409 while linked` |
| `inventory.product.list` | `GET /api/v1/inventory/products/` | Publish lifecycle | Admin product table; paginated; `?ordering=`; row figures (thumbnail, price range, stock) |
| `inventory.product.create` | `POST /api/v1/inventory/products/` | Build the catalogue | |
| `inventory.product.read` | `GET /api/v1/inventory/products/<id>/` | Receive stock | Product editor load; full nested detail |
| `inventory.product.update` | `PATCH /api/v1/inventory/products/<id>/` | Build the catalogue | Basics/SEO tab saves |
| `inventory.product.delete` | `DELETE /api/v1/inventory/products/<id>/` | Publish lifecycle | Never-published drafts only |
| `inventory.product.publish` | `POST /api/v1/inventory/products/<id>/publish/` | Build the catalogue; Publish lifecycle | Also the archived→published restore |
| `inventory.product.archive` | `POST /api/v1/inventory/products/<id>/archive/` | Publish lifecycle | |
| `inventory.product.set_specifications` | `PUT /api/v1/inventory/products/<id>/specifications/` | Build the catalogue | Wholesale replace |
| `inventory.product.set_attributes` | `PUT /api/v1/inventory/products/<id>/attributes/` | Build the catalogue | Wholesale replace |
| `inventory.related_product.create` | `POST /api/v1/inventory/products/<id>/related/` | — | `admin utility — Related tab curation; feeds the storefront related strip` |
| `inventory.related_product.delete` | `DELETE /api/v1/inventory/related/<id>/` | — | `admin utility — Related tab curation` |
| `inventory.variant.create` | `POST /api/v1/inventory/products/<id>/variants/` | Build the catalogue | |
| `inventory.variant.list` | `GET /api/v1/inventory/variants/` | Receive stock | SKU picker, offers feed (`?on_offer=true`), order-line picker |
| `inventory.variant.read` | `GET /api/v1/inventory/variants/<id>/` | — | `admin utility — one variant for a deep link or refresh` |
| `inventory.variant.update` | `PATCH /api/v1/inventory/variants/<id>/` | Build the catalogue; Publish lifecycle | Price changes, deactivation (not the last active one of a published product), coordinate edits |
| `inventory.variant.delete` | `DELETE /api/v1/inventory/variants/<id>/` | — | `admin utility — only while history-free; deactivate otherwise; takes its bound images; a published product keeps an active variant and an image` |
| `inventory.variant.low_stock` | `GET /api/v1/inventory/variants/low-stock/` | Receive stock | Low-stock dashboard |
| `inventory.stock_movement.list` | `GET /api/v1/inventory/variants/<id>/stock-movements/` | Receive stock | Per-variant ledger, paginated; `?reason=`, `?date_from=`, `?date_to=`; `balance_after` per row for the balance column |
| `inventory.stock_movement.create` | `POST /api/v1/inventory/variants/<id>/stock-movements/` | Build the catalogue; Receive stock | Manual reasons only; `sale`/`cancellation_return` rejected |
| `inventory.image.create` | `POST /api/v1/inventory/products/<id>/images/` | Build the catalogue | Multipart upload |
| `inventory.image.update` | `PATCH /api/v1/inventory/images/<id>/` | Build the catalogue | Metadata only; file immutable |
| `inventory.image.delete` | `DELETE /api/v1/inventory/images/<id>/` | — | `admin utility — gallery cleanup; a published product keeps its last image` |
| `inventory.storefront.navigation` | `GET /api/v1/inventory/public/navigation/` | Shop the catalogue | PUBLIC |
| `inventory.storefront.brands` | `GET /api/v1/inventory/public/brands/` | Shop the catalogue | PUBLIC |
| `inventory.storefront.brand_detail` | `GET /api/v1/inventory/public/brands/<slug>/` | Shop the catalogue | PUBLIC; brand listing header; cacheable 60 s |
| `inventory.storefront.browse` | `GET /api/v1/inventory/public/products/` | Shop the catalogue; Search | PUBLIC; paginated; facets under `meta.facets` (brands, price, release years, attributes); numeric `attr.<code>_min`/`_max` ranges; sale strip `on_sale` + `ordering=discount`; collection grid `collection` + `ordering=curated` (content's "Browse a collection"); cacheable 60 s; with `q` also the `storefront_search` throttle |
| `inventory.storefront.detail` | `GET /api/v1/inventory/public/products/<slug>/` | Shop the catalogue | PUBLIC; slug-addressed |
| `inventory.storefront.record_view` | `POST /api/v1/inventory/public/products/<slug>/view/` | Shop the catalogue | PUBLIC; fire and forget; `storefront_view` throttle; identity-free |
| `inventory.storefront.autocomplete` | `GET /api/v1/inventory/public/search/autocomplete/` | Search | PUBLIC; `storefront_search` throttle |
| `inventory.image.file` | `GET /api/v1/inventory/images/<id>/file/` | Shop the catalogue | PUBLIC; raw bytes; `storefront_media` throttle |
| `inventory.brand.logo` | `GET /api/v1/inventory/brands/<id>/logo/` | Shop the catalogue | PUBLIC; raw bytes; `storefront_media` throttle |
| `inventory.category.image` | `GET /api/v1/inventory/categories/<id>/image/` | Shop the catalogue | PUBLIC; raw bytes; listing header image; `storefront_media` throttle |

## Cross-app dependencies

- **This app references (outbound):** no other app's *endpoints* appear in the flows above. Write-path
  coupling: every staff mutation emits a central audit event through the audit `record_event`
  service **(cross-app: audit)** — visible in the audit app's log screen, not through an inventory
  endpoint.
- **Referenced by other apps (inbound):** `concepts/orders_flows.md` — its flows consume and restore
  stock through inventory's internal stock services (`sale` / `cancellation_return` ledger rows
  carrying the order reference; a service-call coupling, not a flow-endpoint reference), its cart
  flow takes variant ids from `inventory.storefront.detail`, and its "Show the home bestseller strip"
  flow renders inventory ProductCards (through `published_product_cards`) and links into
  `inventory.storefront.detail`. `concepts/promotions_flows.md` — its "Shop a deal" flow renders
  a live campaign's products as inventory ProductCards (each with its `deal`) and links into
  `inventory.storefront.detail`; its "Run a weekend sale" flow picks variants with
  `inventory.variant.list`. The `deal` on every card and variant is supplied by the promotions
  module through a provider registered with inventory (no endpoint call). `concepts/content_flows.md` —
  its "Browse a collection" flow loads a collection's grid from `inventory.storefront.browse` with
  `?collection=<slug>`, and its "Build a collection" picker uses the staff product list; the collection's
  products reach the listing through a provider content registers with inventory (no endpoint call).

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- Staff vs Admin taxonomy authority: `concepts/inventory.txt` drafts taxonomy structure as Admin-only
  and products/variants/stock as Staff-and-up; the interim §9 gate cannot distinguish them, so every
  staff account currently has the full surface. Resolves when views enforce permission keys.
- Numeric attribute range facets (e.g. RAM ≥ 16): the data model is ready (`value_number`), the
  listing accepts only value-id multiselect. Needs an endpoint change + facet UI decision.
- Bulk publish/archive from the Admin / Product list (the concept's wireframe mentions bulk actions);
  V1 ships single-product lifecycle endpoints only.
- Variant-axis changes after publication are drafted as locked once variants exist; owner to confirm.
  Since 2026-09-27 an attribute's `is_variant_axis` and `product_type` lock while any product or variant
  uses its values (409 `INVENTORY_ATTRIBUTE_IN_USE`); adding a new axis attribute to a type whose
  products already have variants is still allowed.
