# Data Contract — Inventory

**Owner app:** `inventory`
**Version:** 1.13.0
**Status:** Active
**Created:** 2026-08-18
**Purpose:** Owns the catalogue and stock: classification (`Department`, `Category`, `Brand`, `ProductType`), the typed attribute system (`Attribute`, `AttributeValue`), sellable items (`Product`, `ProductVariant`, `VariantAttributeValue`, `ProductAttributeValue`), presentation (`ProductSpecification`, `ProductImage`, `RelatedProduct`), and the append-only stock ledger (`StockMovement`). It does NOT own customers, wishlists, or reviews (`customers` app), orders or price-at-sale snapshots (`orders` app — order lines snapshot variant data into their own tables), or the store profile (`company` app).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial contract for the inventory rebuild (concepts/inventory.txt) |
| 1.2.0 | 2026-08-18 | AI (Claude Fable 5) | Recorded the customers app's inbound references to `Product` (WishlistItem CASCADE / Review PROTECT / ActivityEvent SET_NULL) under §7 Cross-App Dependencies |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | §13 `StockMovement.balance_after` (migration `0002_stockmovement_balance_after`, backfilled). Append-only now reads "append-only except this derived column"; rollback note added |
| 1.4.1 | 2026-09-26 | AI (Claude Opus 5.5) | §3: a deleted brand's logo file is purged after commit |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | §15 `StockRiskSnapshot` and §16 `ProductViewDaily` (migration `0003_stock_risk_and_product_views`, two new tables, additive) for the trading report's history (ROADMAP.md §17 Phase 6) |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | No schema change. Derived-values table lists the new read-time counts and product-row figures; §3 records that a removed or replaced logo file is purged after commit |
| 1.1.0 | 2026-08-18 | AI (Claude Fable 5) | Added `ProductAttributeValue` (§10): non-variant-axis filterable attributes had no product link, so facets would only have worked for variant axes. Sections 10–13 renumbered to 11–14 |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | §7 `Product.rating_average` / `rating_count`: a copy of the published-review summary, written by the customers app through `services.refresh_product_rating` (migrations `inventory.0004`, backfill `customers.0004`). Derived-values table: the rating copy and the public card's default variant and price range. ROADMAP.md §18 Phase 2 |
| 1.6.1 | 2026-09-27 | AI (Claude Opus 5.5) | §7 inbound note: `customers.WishlistItem.variant` references `ProductVariant` (CASCADE) |
| 1.6.2 | 2026-09-27 | AI (Claude Opus 5.5) | §7 inbound note: `customers.StockAlert.variant` references `ProductVariant` (CASCADE) |
| 1.7.0 | 2026-09-27 | AI (Claude Opus 5.5) | §2 Category `image`, `meta_title`, `meta_description`; §3 Brand `meta_title`, `meta_description`; §7 Product `video_url` (migration `0005_landing_content_video`); §12 the WebP image copies. ROADMAP.md §18 Phase 7 |
| 1.7.1 | 2026-09-27 | AI (Claude Opus 5.5) | No schema change. Image validation adds the 40-megapixel cap (§2, §3, §12); §8 SKU uniqueness is checked after uppercasing, and the empty coordinate combination is unique per product like any other (`DEBUG_HISTORY.md` 2026-09-27) |
| 1.7.2 | 2026-09-27 | AI (Claude Opus 5.5) | No schema change; integrity audit (`DEBUG_HISTORY.md` 2026-09-27). §2 depth counts a moved subtree, and a category with children keeps its department; §2/§3/§12 uploads are re-encoded without metadata and stored under a UUID name with the detected format's extension; §5 `product_type`/`is_variant_axis` locked while the attribute is used; §6 a value is validated against the attribute it moves to, and a used value cannot move; §7 a type-changing category move drops the old type's product links, and a published product keeps an active variant and an image through variant deactivation and deletion; §8 the default is kept on an active variant, and SKU or combination races surface as their documented errors; §12 a deleted variant's images go through the image-delete path and every file purge waits for the commit. Derived table: `usage_count` computed from two subqueries (same numbers); image copies skip originals over the pixel cap |
| 1.8.0 | 2026-12-08 | AI (Claude Opus 5.5) | Migration `0006_attribute_swatches` (ROADMAP.md §19 Phase 1, storefront INV-3): §5 `Attribute.display_as` (`text` default, `swatch`); §6 `AttributeValue.swatch_hex` (`#RRGGBB` or blank). Additive with defaults: no backfill, reversible. §8 `ProductVariant` default ordering gains `id` as a final tie-break (Meta option only, no SQL), so the card's variant is the same row in Python and SQL |
| 1.9.0 | 2026-12-08 | AI (Claude Opus 5.5) | §8: inbound `promotions.CampaignItem.variant` (CASCADE) and the live-deal provider registry (`selectors.register_deal_provider`); no schema change in this app |
| 1.10.0 | 2026-12-08 | AI (Claude Opus 5.5) | §7: inbound `content.CollectionItem.product` (CASCADE) and the collection provider registry (`selectors.register_collection_provider`); no schema change in this app |
| 1.11.0 | 2026-12-08 | AI (Claude Opus 5.5) | Migration `0007_product_published_index`: `idx_product_status_published` on `Product (status, -published_at)` (ROADMAP.md §3.12). New service hook `lock_variant_for_sale` for orders placement (§3.5) |
| 1.12.0 | 2026-12-11 | AI (Claude Opus 5.5) | Migration `0008_tidy_fk_indexes` (index-only, reversible): drops the single-column index on 15 foreign keys that already lead a composite or unique index (§Foreign-Key Indexes). No field, payload or API change. |
| 1.13.0 | 2026-12-11 | AI (Claude Opus 5.5) | §2: inbound `content.HomeCategorySection.category` (CASCADE) — the home Browse sections; no schema change in this app |

---

## Deliberate Deviations

Deviations from the legacy schema (`LEGACY_ANALYSIS.md` §6), all deliberate:

- Legacy `Base → Type → Category(+Brand) → SubCategory` becomes `Department → Category tree` with `Brand` fully decoupled — the brand-scoped category (`unique_together (type, brand, name)`) made cross-brand browsing impossible and duplicated categories per brand.
- Variants are no longer pairwise-linked full `Product` rows; `ProductVariant` is a child row carrying SKU/price/stock, and price/stock live ONLY on variants (a single-SKU product has one default variant).
- Specifications are structured rows, not a sanitized HTML blob (closes the legacy stored-XSS hole).
- `in_stock` as a mutable integer is replaced by the `StockMovement` ledger with a cached, derived `stock_cached` on the variant.
- All public ids are UUIDs (legacy exposed sequential ints); customer-facing lookups use slugs.

---

## 1. Department

**Purpose:** Top-level storefront navigation split ("Computing", "Mobiles"). Flat, small, ordered.
**Table:** `inventory_department`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| name | CharField(100), unique | Yes | No | No | Display name, English (§39.1), Unicode-normalized (§39.2) |
| slug | SlugField(120), unique | Yes | No | No | ASCII (§39.7); storefront URL segment |
| description | TextField, blank | No | No | No | Optional storefront blurb |
| display_order | PositiveSmallIntegerField, default 0 | No | No | No | Manual ordering in navigation |
| is_active | BooleanField, default True | No | No | No | Inactive departments (and everything under them) leave the public surface |
| created_at / updated_at | DateTimeField | — | No | Yes | Audit timestamps |

**Validation Rules:**
- `slug` ASCII-only (`validate_slug_format`), lowercase, hyphenated.
- `name` normalized via `normalize_unicode` in serializer and service.

**Indexes:** `slug` (unique), `display_order`.

**Soft Delete:** N/A — deactivation via `is_active=False`; hard delete allowed only while no category references it (PROTECT).

**Example:**
```json
{ "id": "…", "name": "Computing", "slug": "computing", "description": "", "display_order": 1, "is_active": true }
```

---

## 2. Category

**Purpose:** The browsable tree beneath a department ("Laptops" → "Gaming Laptops"). Leaf categories bind to a `ProductType`, which defines the attribute set of products placed there.
**Table:** `inventory_category`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| department | FK → Department, PROTECT | Yes | No | No | Owning department (also inherited by children; a child's department must equal its parent's) |
| parent | FK → Category (self), PROTECT | No | Yes | No | Null for a root category; max depth 3 |
| product_type | FK → ProductType, PROTECT | No | Yes | No | Required on categories that hold products (leaves); null allowed on structural parents |
| name | CharField(100) | Yes | No | No | Display name |
| slug | SlugField(120), unique | Yes | No | No | ASCII; globally unique for flat storefront URLs |
| description | TextField, blank | No | No | No | |
| image | ImageField, blank | No | Yes | No | Listing header image under `MEDIA_ROOT/inventory/categories/<uuid4 hex>.<ext>` (JPEG/PNG/WEBP ≤ 5 MB and ≤ 40 megapixels, content-validated, re-encoded without metadata; `<ext>` is the detected format's, never the client's filename or extension); streamed by `inventory.category.image`. Null removes it; a replaced or removed file, and a deleted category's, is purged after commit |
| meta_title | CharField(70), blank | No | No | No | SEO title for the category's listing |
| meta_description | CharField(160), blank | No | No | No | SEO description for the category's listing |
| display_order | PositiveSmallIntegerField, default 0 | No | No | No | |
| is_active | BooleanField, default True | No | No | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Unique `(parent, name)` (DB constraint; roots use NULL parent + service check per department).
- Depth ≤ 3 and no cycles — enforced in `services.create/update_category`. On a move the whole subtree counts: the category's new depth plus the levels below it (`selectors.get_category_subtree_height`) must stay ≤ 3, so a category with children cannot land under a second-level one.
- `department` must equal `parent.department` when `parent` set. A category with children cannot change `department` (its children would keep the old one); move or re-home the children first.
- A category with products must have `product_type`; `product_type` immutable once products exist.
- The tree is re-validated on update only when `department` or `parent` is sent; other edits leave it unchanged.
- Existing files keep the names they were stored under; only uploads from 2026-09-27 get UUID names and stripped metadata.

**Indexes:** `slug` (unique), `(department, parent, display_order)`.

**Cross-App Dependencies:** inbound `content.HomeCategorySection.category` (CASCADE — deleting a category removes its home Browse section; no reverse accessor; see `content/docs/DATA_CONTRACT.md` §7). The content app reads categories through `selectors.get_category_by_id` and `public_category_q`, ranks a section's products with `selectors.top_public_product_ids`, and renders the header through `services.public_category_summary`.

**Soft Delete:** N/A — deactivation via `is_active`; PROTECT FKs prevent deleting categories in use.

**Example:**
```json
{ "id": "…", "department": "…", "parent": "…", "product_type": "…", "name": "Gaming Laptops", "slug": "gaming-laptops", "display_order": 2, "is_active": true }
```

---

## 3. Brand

**Purpose:** Manufacturer, orthogonal to the category tree.
**Table:** `inventory_brand`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| name | CharField(100), unique | Yes | No | No | |
| slug | SlugField(120), unique | Yes | No | No | ASCII |
| logo | ImageField, blank | No | Yes | No | Stored as `MEDIA_ROOT/inventory/brands/<uuid4 hex>.<ext>` (re-encoded without metadata; `<ext>` from the detected format, never the client's filename); see §14 block in `API.md`. Set to null to remove. On removal or replacement the previous file is deleted after the transaction commits, and so is the logo of a deleted brand |
| description | TextField, blank | No | No | No | |
| meta_title | CharField(70), blank | No | No | No | SEO title for the brand's listing |
| meta_description | CharField(160), blank | No | No | No | SEO description for the brand's listing |
| is_active | BooleanField, default True | No | No | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** slug ASCII; name normalized; logo content-validated (Pillow), ≤ 2 MB, ≤ 40 megapixels (width × height from the header), jpeg/png/webp.

**Indexes:** `slug` (unique), trigram GIN on `name` (§39.6 — brand search).

**Soft Delete:** N/A — `is_active`; PROTECT from products.

**Example:**
```json
{ "id": "…", "name": "Asus", "slug": "asus", "logo": null, "is_active": true }
```

---

## 4. ProductType

**Purpose:** The kind of thing a product is ("Laptop"); owns the attribute set. Admin-facing only — never exposed on the storefront directly.
**Table:** `inventory_producttype`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| name | CharField(100), unique | Yes | No | No | |
| description | TextField, blank | No | No | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** name normalized.

**Soft Delete:** N/A — PROTECT from categories/attributes/products; no deactivation flag (an unused type is simply unreferenced).

**Example:**
```json
{ "id": "…", "name": "Laptop", "description": "" }
```

---

## 5. Attribute

**Purpose:** One typed axis of a product type ("RAM", int, GB; "Colour", text). Drives storefront facets (`is_filterable`) and variant axes (`is_variant_axis`).
**Table:** `inventory_attribute`
**`value_type` choices:** `text`, `integer`, `decimal`, `boolean`
**`display_as` choices:** `text`, `swatch` (`AttributeDisplay`)

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| product_type | FK → ProductType, PROTECT | Yes | No | No | Owning type |
| name | CharField(100) | Yes | No | No | Display label |
| code | CharField(50) | Yes | No | No | ASCII snake_case; stable machine identifier for the attribute (facets return it; per-code filter params are a future addition) |
| value_type | CharField(10), choices | Yes | No | No | **Choices above.** Governs which value column is authoritative |
| unit | CharField(20), blank | No | No | No | e.g. `GB`, `inch` — display only |
| is_filterable | BooleanField, default True | No | No | No | Appears as a public facet |
| is_variant_axis | BooleanField, default False | No | No | No | May distinguish variants of one product |
| display_as | CharField(10), choices, default `text` | No | No | No | **Choices above.** `swatch`: the storefront draws each value as a colour dot from `AttributeValue.swatch_hex`, on product cards (`swatches`, variant axes only), variant coordinates and listing facets. Presentation only; no filter or lock depends on it (added 2026-12-08, ROADMAP.md §19) |
| display_order | PositiveSmallIntegerField, default 0 | No | No | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Unique `(product_type, code)`; `code` matches `^[a-z][a-z0-9_]*$`.
- `value_type` immutable once any `AttributeValue` exists.
- `product_type` and `is_variant_axis` immutable while any `ProductAttributeValue` or `VariantAttributeValue` uses one of its values (`INVENTORY_ATTRIBUTE_IN_USE`, 409): the link rows would belong to another type, or sit on the wrong side of the axis rule (§9, §10).

**Indexes:** `(product_type, display_order)`.

**Soft Delete:** N/A — PROTECT via values in use; deleting an attribute with no values is allowed.

**Example:**
```json
{ "id": "…", "product_type": "…", "name": "RAM", "code": "ram", "value_type": "integer", "unit": "GB", "is_filterable": true, "is_variant_axis": true, "display_as": "text", "display_order": 1 }
```

---

## 6. AttributeValue

**Purpose:** One allowed value of an attribute. Typed twin storage: canonical display string plus a numeric column populated for `integer`/`decimal` attributes so range filters run in SQL.
**Table:** `inventory_attributevalue`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| attribute | FK → Attribute, PROTECT | Yes | No | No | |
| value_text | CharField(100) | Yes | No | No | Canonical display value ("16", "Space Grey", "true") |
| value_number | DecimalField(12,3) | No | Yes | Auto | Set by the service from `value_text` when the attribute is numeric; null otherwise |
| swatch_hex | CharField(7), blank | No | No | No | `#RRGGBB`, stored uppercase; `""` when unset. Shown on the storefront only when the attribute's `display_as` is `swatch` (added 2026-12-08, ROADMAP.md §19) |
| display_order | PositiveSmallIntegerField, default 0 | No | No | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Unique `(attribute, value_text)`.
- For `integer`/`decimal` attributes, `value_text` must parse as that numeric type (service sets `value_number`); for `boolean`, must be `true`/`false`. The check and `value_number` always use the attribute the value ends up on, so an update that moves a value to another attribute is validated against the new one.
- A value used by a product link or a variant coordinate cannot move to another attribute (`INVENTORY_ATTRIBUTE_VALUE_IN_USE`, 409); the links carry the attribute denormalized.
- `swatch_hex` is blank or matches `^#[0-9A-Fa-f]{6}$` (`validators.validate_swatch_hex`); the admin serializer uppercases it.

**Indexes:** `(attribute, display_order)`, `value_number`.

**Soft Delete:** N/A — PROTECT from variant/product links.

**Example:**
```json
{ "id": "…", "attribute": "…", "value_text": "16", "value_number": "16.000", "swatch_hex": "", "display_order": 3 }
```

---

## 7. Product

**Purpose:** The sellable concept; price/stock live on its variants.
**Table:** `inventory_product`
**`status` choices:** `draft`, `published`, `archived`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| name | CharField(255), unique | Yes | No | No | |
| slug | SlugField(280), unique | Yes | No | No | ASCII; public detail URL |
| brand | FK → Brand, PROTECT | Yes | No | No | |
| category | FK → Category, PROTECT | Yes | No | No | Must be a leaf (has `product_type`, no children with products) |
| product_type | FK → ProductType, PROTECT | Yes | No | Auto | Copied from `category.product_type` by the service; must always match it |
| short_description | CharField(500), blank | No | No | No | Card/listing copy |
| description | TextField, blank | No | No | No | Plain text / markdown — never raw HTML |
| tags | JSONField, default list | No | No | No | List of lowercase strings; search assist |
| warranty_months | PositiveSmallIntegerField | No | Yes | No | Null = no warranty stated |
| warranty_note | CharField(255), blank | No | No | No | |
| release_year | PositiveSmallIntegerField | No | Yes | No | 1990–2100 |
| is_featured | BooleanField, default False | No | No | No | Storefront "featured" strip |
| status | CharField(10), choices, default `draft` | No | No | No | **Choices above.** Lifecycle below |
| published_at | DateTimeField | No | Yes | Auto | Set on first publish |
| meta_title | CharField(70), blank | No | No | No | SEO |
| meta_description | CharField(160), blank | No | No | No | SEO |
| video_url | URLField(500), blank | No | No | No | An `https://` link to a product video; `""` when none. The storefront decides how to show it |
| created_by | FK → authenticate.User, SET_NULL | No | Yes | Auto | Creating staff account |
| rating_average | Decimal(3,2) | No | Yes | Auto | Average of the product's **published** reviews, to two places (half up); null with none. A copy owned by the customers app |
| rating_count | PositiveInteger, default 0 | No | No | Auto | Number of published reviews. A copy owned by the customers app |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- `rating_average` / `rating_count` are never authored here and are not writable through any inventory endpoint. `services.refresh_product_rating` rewrites them, under the product row lock, from the summary the customers app passes in (`customers.selectors.get_rating_summary`); it uses `QuerySet.update`, so `updated_at` does not move. Migration `inventory.0004` adds them; `customers.0004` backfills them.
- Lifecycle: `draft → published → archived`, `archived → published` (restore). Publish requires ≥ 1 active variant and ≥ 1 image. Hard delete permitted only for `draft` products never published and with no stock movements.
- `category.product_type` must be set; `product_type` is copied and kept equal by the service (re-categorization to a category of a different type is rejected while variants carry attribute coordinates). A move that is allowed and changes the type deletes the product-level links (§10) whose attribute belongs to the old type, since links must belong to the product's type; they are re-set with the bulk endpoint.
- A **published** product keeps ≥ 1 active variant and ≥ 1 image at all times: deactivating or deleting its last active variant, deleting its last image, or deleting a variant whose bound images are the last ones is refused with `INVENTORY_PRODUCT_PUBLISH_BLOCKED`. Archive first.
- Hard delete of a draft that another app PROTECT-references (a review, an order line) is refused with `INVENTORY_PRODUCT_DELETE_BLOCKED`; its image files are purged only after the delete commits.
- `tags`: list of ≤ 20 strings, each ≤ 30 chars, lowercased + normalized.
- Attribute links (via variants) must belong to this product's `product_type`.

**Indexes:** `slug` (unique), `(status, is_featured)`, `(category, status)`, `(brand, status)`, `idx_product_status_published` `(status, -published_at)` — the storefront's default `newest` order (migration `0007`), trigram GIN on `name` (§39.6).

**Soft Delete:** `status='archived'` acts as the soft-delete state — archived products leave the public surface but remain queryable in admin and referencable by order lines. Default selectors exclude them from public reads only.

**Example:**
```json
{ "id": "…", "name": "MacBook Air M3", "slug": "macbook-air-m3", "brand": "…", "category": "…", "status": "published", "is_featured": true, "tags": ["apple", "ultrabook"], "release_year": 2024 }
```

**Cross-App Dependencies:** `authenticate.User` (`created_by`, SET_NULL). Inbound: `content.CollectionItem.product` (CASCADE — deleting a product removes it from every collection; no reverse accessor; see `content/docs/DATA_CONTRACT.md` §3), and the content app supplies a live collection's product ids through the provider it registers with `selectors.register_collection_provider`, which the public listing's `?collection=` reads, so inventory never imports content. `customers.WishlistItem` (CASCADE; its optional `variant` also CASCADE-references `ProductVariant`), `customers.StockAlert` (CASCADE on `ProductVariant`), `customers.Review` (PROTECT — a product with reviews cannot be hard-deleted), `customers.ActivityEvent` (SET_NULL) all reference `Product` (see `customers/docs/DATA_CONTRACT.md`). The customers app writes `rating_average` / `rating_count` through `services.refresh_product_rating` (service call; the summary selector is passed in, so inventory never imports customers). `orders.OrderItem` PROTECT-references `ProductVariant` and `orders.CartItem` CASCADE-references it; `promotions.CampaignItem` CASCADE-references `ProductVariant` (a deal price per variant; deleting a variant removes it from campaigns — see `promotions/docs/DATA_CONTRACT.md`), and promotions supplies live deals through the provider it registers with `selectors.register_deal_provider`, never by writing `price`; the `orders` app is also the sole writer of `sale`/`cancellation_return` `StockMovement` rows (through this app's services — see `orders/docs/DATA_CONTRACT.md`).

---

## 8. ProductVariant

**Purpose:** The SKU-bearing purchasable unit; owns price and stock.
**Table:** `inventory_productvariant`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| product | FK → Product, CASCADE | Yes | No | No | |
| sku | CharField(50), unique | Yes | No | No | ASCII; store's stock-keeping code; stored uppercase, and the write serializer uppercases before its unique check, so uniqueness is case-insensitive |
| name_suffix | CharField(150), blank | No | No | No | Human variant label ("16GB / 512GB / Midnight"); blank on default-only variants |
| price | DecimalField(12,2) | Yes | No | No | NPR, > 0 |
| compare_at_price | DecimalField(12,2) | No | Yes | No | "Was" price; must be > `price` when set — the discount pair |
| cost_price | DecimalField(12,2) | No | Yes | No | Admin-only; never serialized publicly |
| coordinates_key | CharField(400), blank | No | No | Auto | Sorted attribute-value UUIDs joined with `\|`; DB-unique per product |
| stock_cached | IntegerField, default 0 | No | No | Auto | Derived ledger sum; never written directly by an endpoint |
| low_stock_threshold | PositiveSmallIntegerField, default 5 | No | No | No | Availability turns `low_stock` at/below this |
| is_default | BooleanField, default False | No | No | No | Exactly one per product (partial unique index) |
| is_active | BooleanField, default True | No | No | No | Inactive variants leave the public surface |
| barcode | CharField(64), blank | No | No | No | |
| weight_grams | PositiveIntegerField | No | Yes | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- `sku` matches `^[A-Za-z0-9._-]+$`, stored uppercase.
- Variant coordinates: one `VariantAttributeValue` per `is_variant_axis` attribute the product uses; `coordinates_key` derived by the service; unique `(product, coordinates_key)` rejects duplicate combinations, the empty one included (a variant without coordinates has key `""`, so a product holds at most one). `services.create_variant` checks the key before the insert and raises `INVENTORY_VARIANT_COORDINATES_TAKEN`.
- `compare_at_price > price` when present; prices > 0.
- Default ordering `-is_default, name_suffix, id`: the default first, then by label, with `id` breaking ties (added 2026-12-08). The first active variant in this order is the one a product card prices from when no active default exists. `selectors.card_variant_subquery` reproduces the choice in SQL for `on_sale` and `ordering=discount`, so the order must stay total.
- Deleting a variant is allowed only while no `StockMovement` and no order line references it; otherwise `is_active=False`. Its bound images (§12 `variant`) are deleted through the image-delete path first: files purged after commit, the primary moved to the lowest-`display_order` survivor.
- The default is kept on an active variant: deactivating the default, or creating an inactive one as default, moves the flag to the oldest active variant when one exists; deleting the default moves it to the oldest remaining variant, active first.
- Every write that decides from the product's other variants (first variant is the default, the default swap) holds the product row lock (`select_for_update`). The INSERT/UPDATE runs in a savepoint: a SKU or combination committed concurrently past the pre-checks surfaces as `VALIDATION_ERROR` (`sku`) or `INVENTORY_VARIANT_COORDINATES_TAKEN`, never as an IntegrityError.

**Indexes:** `sku` (unique), `(product, is_default)` partial-unique on `is_default=True`, `(product, coordinates_key)` unique, `price`, `stock_cached`.

**Soft Delete:** `is_active=False` — public reads exclude; admin reads include.

**Example:**
```json
{ "id": "…", "product": "…", "sku": "MBA-M3-16-512-MID", "name_suffix": "16GB / 512GB / Midnight", "price": "215000.00", "compare_at_price": "229000.00", "stock_cached": 7, "is_default": true, "is_active": true }
```

---

## 9. VariantAttributeValue

**Purpose:** A variant's coordinate on one variant axis (through table).
**Table:** `inventory_variantattributevalue`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| variant | FK → ProductVariant, CASCADE | Yes | No | No | |
| attribute | FK → Attribute, PROTECT | Yes | No | Auto | Denormalized from `attribute_value.attribute` for the uniqueness rule |
| attribute_value | FK → AttributeValue, PROTECT | Yes | No | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(variant, attribute)`; `attribute_value.attribute == attribute`; attribute must have `is_variant_axis=True` and belong to the product's `product_type`.

**Soft Delete:** N/A — rows live and die with variant coordinate edits (pre-publication) or the variant itself.

**Example:**
```json
{ "id": "…", "variant": "…", "attribute": "…", "attribute_value": "…" }
```

---

## 10. ProductAttributeValue

**Purpose:** Product-level attribute assignment for non-variant-axis descriptors ("Panel: IPS"). Variant-axis values live on `VariantAttributeValue`; a product matches a public attribute filter if the value is linked here OR on any active variant's coordinates.
**Table:** `inventory_productattributevalue`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| product | FK → Product, CASCADE | Yes | No | No | |
| attribute | FK → Attribute, PROTECT | Yes | No | Auto | Denormalized from `attribute_value.attribute` |
| attribute_value | FK → AttributeValue, PROTECT | Yes | No | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(product, attribute_value)`; `attribute_value.attribute` must belong to the product's `product_type` (a type-changing category move deletes the rows that no longer do); a value whose attribute is a variant axis belongs on variants, not here (service-rejected). The attribute's type and axis flag are locked while rows exist (§5).

**Indexes:** `(attribute_value, product)` — the facet-filter join path.

**Soft Delete:** N/A — rows are replaced by the bulk-set endpoint alongside the product edit.

**Example:**
```json
{ "id": "…", "product": "…", "attribute": "…", "attribute_value": "…" }
```

---

## 11. ProductSpecification

**Purpose:** One structured spec-sheet row (group / label / value), ordered.
**Table:** `inventory_productspecification`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| product | FK → Product, CASCADE | Yes | No | No | |
| group | CharField(100) | Yes | No | No | Section heading ("Display") |
| label | CharField(150) | Yes | No | No | Row label ("Panel") |
| value | CharField(500) | Yes | No | No | Row value ("14-inch IPS 120Hz") — plain text |
| display_order | PositiveSmallIntegerField, default 0 | No | No | No | Global order within the product |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(product, group, label)`; all text normalized; **no HTML** — values are escaped-at-render plain text (closes the legacy XSS hole).

**Soft Delete:** N/A — replaced wholesale by the bulk-set endpoint.

**Example:**
```json
{ "id": "…", "product": "…", "group": "Display", "label": "Panel", "value": "14-inch IPS 120Hz", "display_order": 4 }
```

---

## 12. ProductImage

**Purpose:** Positioned gallery entry; one primary per product; optional variant binding for colour-specific shots.
**Table:** `inventory_productimage`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| product | FK → Product, CASCADE | Yes | No | No | |
| variant | FK → ProductVariant, CASCADE | No | Yes | No | Optional variant-specific image. The CASCADE is a backstop only: `services.delete_variant` removes bound images through the image-delete path first |
| image | ImageField | Yes | No | No | `MEDIA_ROOT/inventory/products/<product_id>/<uuid>.<ext>`, `<ext>` from the detected format; the stored file is the upload re-encoded without metadata (EXIF, GPS, XMP, comments), orientation applied; §14 metadata in `API.md` |
| alt_text | CharField(255) | Yes | No | No | Accessibility / SEO |
| display_order | PositiveSmallIntegerField, default 0 | No | No | No | |
| is_primary | BooleanField, default False | No | No | No | Exactly one per product (partial unique index) |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** content-validated via Pillow (not extension), jpeg/png/webp, ≤ 5 MB, ≤ 40 megapixels (width × height from the header, before any decode); then re-encoded in the same format (JPEG/WEBP quality 90, PNG lossless, ICC profile kept, first frame of an animation) so no metadata reaches storage — files stored before 2026-09-27 are not rewritten; `variant`, when set, must belong to `product`; first uploaded image auto-primary (decided under the product row lock).

**Indexes:** `(product, display_order)`; partial unique `(product)` where `is_primary=True`.

**Derived files:** each image also has WebP copies 320, 640 and 1024 pixels wide beside it (`<name>_w<width>.webp`, only widths narrower than the original), written after the upload commits and served by `?w=` on the stream. No column records them; `services.image_derivative_name` derives their names, and `build_image_derivatives` rebuilds them.

**Soft Delete:** N/A — hard delete allowed (bytes and WebP copies removed after the row's delete commits); the publish rule keeps a published product from losing its last image, checked under the product row lock.

**Example:**
```json
{ "id": "…", "product": "…", "variant": null, "alt_text": "MacBook Air M3 front view", "display_order": 0, "is_primary": true }
```

**Security Notes:** served to the public through the registered streaming endpoint (`inventory.image.file`), never by static-serving `MEDIA_ROOT`.

---

## 13. StockMovement

**Purpose:** The append-only stock ledger. A variant's stock on hand is the sum of its movements; `stock_cached` is the maintained cache.
**Table:** `inventory_stockmovement`
**`reason` choices:** `initial`, `goods_received`, `sale`, `cancellation_return`, `correction`, `damage`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| variant | FK → ProductVariant, PROTECT | Yes | No | No | |
| quantity | IntegerField (≠ 0) | Yes | No | No | Signed: positive receives, negative consumes |
| balance_after | IntegerField | No | Yes | Auto | Stock on hand right after this row. Set by `record_stock_movement` under the variant row lock; derived, repaired by `rebuild_stock_cache`. Null never occurs after migration 0002 |
| reason | CharField(20), choices | Yes | No | No | **Choices above.** |
| reference | CharField(100), blank | No | No | No | e.g. an order number for `sale`/`cancellation_return` |
| note | CharField(255), blank | No | No | No | |
| created_by | FK → authenticate.User, SET_NULL | No | Yes | Auto | Null for system writes (orders app) |
| created_at / updated_at | DateTimeField | — | No | Yes | `created_at` is the ledger timestamp |

**Validation Rules:**
- `quantity != 0`. A consuming movement may not take the ledger sum below 0 — enforced in `services.record_stock_movement` with a row lock on the variant (oversell guard).
- Append-only: no update or delete endpoint exists; corrections are new `correction` rows. The one column ever rewritten is the derived `balance_after`, and only by `rebuild_stock_cache` when it disagrees with the running sum of `quantity`.
- **Migration & rollback (0002):** adds `balance_after` as nullable and backfills it with a running sum per variant in `(created_at, id)` order, in the same migration. Reversing drops the column. That loses only derived data, which the backfill or `rebuild_stock_cache` recreates.
- `sale`/`cancellation_return` rows are written by the orders app through `services.consume_stock_for_sale` / `services.restore_stock`, carrying the order reference. Placement first takes each variant's row lock through `services.lock_variant_for_sale`, before it allocates the order number.

**Indexes:** `(variant, created_at)`.

**Soft Delete:** N/A — append-only ledger; rows are never removed.

**Example:**
```json
{ "id": "…", "variant": "…", "quantity": 10, "reason": "goods_received", "reference": "", "note": "Shipment #42", "created_by": "…" }
```

**Cross-App Dependencies:** `authenticate.User` (`created_by`, SET_NULL); written to by `orders` via inventory services (service-call coupling, documented in both apps' `INTEGRATION.md` §2 when orders ships).

---

## 14. RelatedProduct

**Purpose:** Manual cross-sell link.
**Table:** `inventory_relatedproduct`
**`relation` choices:** `accessory`, `similar`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| from_product | FK → Product, CASCADE | Yes | No | No | |
| to_product | FK → Product, CASCADE | Yes | No | No | |
| relation | CharField(10), choices, default `similar` | No | No | No | **Choices above.** |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(from_product, to_product)`; `from_product != to_product` (DB check constraint); one-directional (the storefront strip reads `from_product`'s links only).

**Soft Delete:** N/A — hard delete via the unlink endpoint.

**Example:**
```json
{ "id": "…", "from_product": "…", "to_product": "…", "relation": "accessory" }
```

---

## 15. StockRiskSnapshot

**Purpose:** The day's closing count of variants at risk of running out, so the orders trading report can show yesterday's figure next to today's live one.
**Table:** `inventory_stockrisksnapshot`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| day | DateField, unique | Yes | No | Auto | The Nepal-time calendar day the count closes (`core.nepal.calendar.nepal_today()` at write) |
| count | PositiveIntegerField | Yes | No | Auto | Active variants of published products with `stock_cached <= low_stock_threshold` at the moment of the snapshot (the §11.3 low-stock filter, `selectors.count_stock_at_risk`) |
| created_at / updated_at | DateTimeField | — | No | Yes | `updated_at` is when the figure was last taken |

**Validation Rules:**
- Written only by `services.snapshot_stock_at_risk` (the `snapshot_stock_at_risk` command, scheduled once a day around 23:55 NPT) with `update_or_create` on `day`: a re-run the same day overwrites the figure, so the last run of the day wins.
- A day with no row means no snapshot was taken; the report shows `null`, never an estimate.
- **Migration & rollback (0003):** a new table. Reversing drops it, losing only the history of a figure that cannot be recomputed for past days (the ledger could replay stock, but not past thresholds or statuses).

**Indexes:** the unique constraint on `day` (the report's one-row lookup).

**Soft Delete:** N/A — one small row per day, kept; no delete path exists.

**Example:**
```json
{ "id": "…", "day": "2026-09-25", "count": 4 }
```

---

## 16. ProductViewDaily

**Purpose:** How many times each product's storefront page was opened on each Nepal-time day. Feeds the orders trading report's `product_views`. Identity-free by owner decision (2026-09-26): only the product, the day and the total are stored.
**Table:** `inventory_productviewdaily`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| product | FK → Product, CASCADE | Yes | No | No | A deleted draft takes its (normally empty) counts with it; published products are archived, never deleted |
| day | DateField | Yes | No | Auto | Nepal-time calendar day |
| count | PositiveIntegerField, default 0 | Yes | No | Auto | Page opens that day |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Written only by `services.record_product_view` (the public beacon, `API.md` §12.6), for published products: `UPDATE … SET count = count + 1`, inserting the day's row on the first view; a lost insert race falls back to the increment.
- No visitor field of any kind may be added without revisiting the owner decision (a count, not a tracking log).
- **Migration & rollback (0003):** a new table; reversing drops it and the view history with it.

**Indexes:**
- `uniq_product_view_day` — unique `(product, day)`: the increment's key.
- `idx_product_view_day` — `(day)`: the trading report's sum across all products for one day or window (`selectors.count_product_views`).

**Soft Delete:** N/A — counts are kept; there is no retention job yet (one row per product per day with any views).

**Example:**
```json
{ "id": "…", "product": "…", "day": "2026-09-26", "count": 37 }
```

**Cross-App Dependencies:** read (summed) by `orders` through `selectors.count_product_views`; documented in `orders/docs/INTEGRATION.md` §2.

---

## Derived / cached values (summary)

| Value | Lives on | Source of truth | Rebuild |
|-------|----------|-----------------|---------|
| `ProductVariant.stock_cached` | variant row | `StockMovement` ledger sum | `python manage.py rebuild_stock_cache` |
| `StockMovement.balance_after` | ledger row | running sum of the variant's `quantity` in `(created_at, id)` order | `python manage.py rebuild_stock_cache` (same run, same lock) |
| `ProductVariant.coordinates_key` | variant row | its `VariantAttributeValue` rows | recomputed by the service on coordinate change |
| `AttributeValue.value_number` | value row | `value_text` + attribute type | recomputed by the service on write |
| Availability (`in_stock` / `low_stock` / `out_of_stock`) | serialized only | `stock_cached` vs `low_stock_threshold` | derived at read; never stored |
| `Category.product_count` / `product_count_total` | serialized only (admin) | `Product.category` (direct / category + two descendant levels), every status | correlated subquery at read; never stored |
| `Brand.product_count` | serialized only (admin) | `Product.brand`, every status | correlated subquery at read; never stored |
| `AttributeValue.usage_count` | serialized only (admin) | distinct products via `ProductAttributeValue` or `VariantAttributeValue` (a product reaching the value both ways counts once) | two correlated subqueries keyed on `attribute_value_id` (product links, plus coordinates of products without such a link) at read; never stored |
| `Product.rating_average` / `rating_count` | product row | published `customers.Review` rows of the product (any product status) | `customers.services.refresh_rating_copy(product_id)` per product, or re-run migration `customers.0004`'s backfill |
| Product image WebP copies (`<name>_w320/640/1024.webp`) | media files beside the original | the `ProductImage` file | `python manage.py build_image_derivatives` (`--force` rewrites); an original over 40 megapixels is skipped and reported, never decoded |
| Public card `default_variant` / `price_min` / `price_max` | serialized only (storefront) | the product's active variants (`is_default` else the first; min/max `price`) | computed from prefetched rows at read; never stored |
| Admin product row `price_min` / `price_max` / `stock_total` / `primary_image_url` | serialized only (admin) | active variants' `price`; all variants' `stock_cached`; primary-else-first `ProductImage` | computed from prefetched rows at read; never stored |

## Foreign-Key Indexes

These foreign keys have no single-column index of their own (`db_index=False`). Each is the leading column of a full B-tree index on the same table, and that index serves every lookup, join and `ON DELETE` check on the column. Migration `0008_tidy_fk_indexes` dropped the redundant single-column indexes. `core/tests/test_schema_indexes.py` fails if any of these foreign keys stops leading an index.

| Foreign key | Covering index | Main query served |
|---|---|---|
| `Category.department` | `idx_category_tree` (`department`, `parent`, `display_order`) | the tree build |
| `Category.parent` | `uniq_category_name_per_parent` (`parent`, `name`) | children of a category and the subtree filter |
| `Attribute.product_type` | `uniq_attribute_code_per_type` (`product_type`, `code`) | a type's attributes |
| `AttributeValue.attribute` | `uniq_value_per_attribute` (`attribute`, `value_text`) | an attribute's values |
| `Product.brand` | `idx_product_brand_status` (`brand`, `status`) | the brand filter |
| `Product.category` | `idx_product_category_status` (`category`, `status`) | the category filter |
| `ProductVariant.product` | `uniq_variant_coordinates_per_product` (`product`, `coordinates_key`) | a product's variants |
| `VariantAttributeValue.variant` | `uniq_axis_per_variant` (`variant`, `attribute`) | a variant's axis values |
| `ProductAttributeValue.product` | `uniq_product_attribute_value` (`product`, `attribute_value`) | a product's attribute values |
| `ProductAttributeValue.attribute_value` | `idx_pav_value_product` (`attribute_value`, `product`) | the facet-filter join |
| `ProductSpecification.product` | `uniq_spec_row_per_product` (`product`, `group`, `label`) | a product's specification rows |
| `ProductImage.product` | `idx_image_order` (`product`, `display_order`) | a product's gallery |
| `StockMovement.variant` | `idx_movement_variant_time` (`variant`, `created_at`) | a variant's ledger |
| `RelatedProduct.from_product` | `uniq_related_pair` (`from_product`, `to_product`) | a product's related list |
| `ProductViewDaily.product` | `uniq_product_view_day` (`product`, `day`) | the view-count increment |

**Migration & rollback (0008):** index-only. Each `AlterField` changes Django's state only; the database drops exactly one index per row (`DROP INDEX IF EXISTS`), so no foreign-key constraint is re-validated and no other index is touched. No data change. Reversing recreates each single-column index.
