# Session 20261208_1229 — core, customers, inventory, notifications

Branch: `feature/storefront_swatches_sale_years_20261208_1229`
Scope: Phase 1 of the storefront requests, round 2 (ROADMAP.md §19): colour swatches, the card-consistent sale filter and discount sort, the release-year list filter and facet, and units on variant coordinates.

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

- **WishlistItem**, **RecentlyViewed**: the embedded `product` (inventory ProductCard) gains `swatches` — `{ …ProductCard, swatches:json }`.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Wishlist and recently viewed — `/api/v1/customers/me/wishlist/`, `/api/v1/customers/me/recently-viewed/`

**Use it when:** the wishlist and recently-viewed grids show colour dots under each card.

**Methods:**

- `GET /api/v1/customers/me/wishlist/`
- `POST /api/v1/customers/me/wishlist/`
- `GET /api/v1/customers/admin/<id>/wishlist/`
- `GET /api/v1/customers/me/recently-viewed/`

**Send (create/update):** none changed.

**Returns:** WishlistItem | list[WishlistItem] | list[RecentlyViewed]

**Notes:**

- Each card's `swatches` is `[ { id, code, value, swatch_hex } ]`, at most 6; `[]` without a colour axis.

**Errors:** none new.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Inventory

## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: the public listing gains `release_years` (comma-separated four-digit years, OR, at most 10) and `ordering=discount`; `on_sale` now means the card's own variant is discounted and in stock.

## 3. Models

- **Attribute**: `{ …, display_as:[enum], … }`
- **AttributeValue**: `{ …, swatch_hex, … }`
  - `swatch_hex` is `#RRGGBB` (uppercase) or `""`.
- **ProductCard**: `{ …, swatches:json }`
  - `swatches` items `{ id, code, value, swatch_hex }`, at most 6, from swatch-displayed axes of active variants (in stock or not); `id` is the attribute value's (feeds `?values=`), `code` the axis's.
- **VariantPublic**: `coordinates` items `{ attribute, code, value, unit, display_as:[enum], swatch_hex }`
  - `swatch_hex` is `""` unless the attribute displays as a swatch.
- **Facets**: `{ brands:json, price:json, release_years:json, attributes:json }`
  - `release_years` items `{ year, product_count }`, newest first, counted without any release-year filter.
  - `attributes` items gain `display_as:[enum]`, and each of their `values` gains `swatch_hex` (`""` unless the attribute displays as a swatch).

## 4. Enums

- `Attribute.display_as`: `text` | `swatch`
- Public listing `ordering`: `newest` | `price_asc` | `price_desc` | `featured` | `name` | `rating` | `popular` | `discount`

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Storefront product listing — `/api/v1/inventory/public/products/`

**Use it when:** the home sale strip (`on_sale=true&ordering=discount`), the release-year filter group, and colour dots on every card.

**Methods:**

- `GET /api/v1/inventory/public/products/`

**Send (create/update):** none.

**Returns:** list[ProductCard]; with `include_facets=true`, Facets under `meta.facets`.

**Notes:**

- `on_sale=true`: the variant the card shows is discounted and in stock (changed in place).
- `ordering=discount`: largest percentage off on the card's variant first; undiscounted last.
- `release_years`: ANDs with `release_year` and `release_year_min`.

**Errors:**

- `VALIDATION_ERROR` (400) — a `release_years` entry that is not a four-digit year, more than 10 years, or an unknown `ordering`.

### Storefront product detail — `/api/v1/inventory/public/products/<slug>/`

**Use it when:** the variant picker labels axes with units and draws colour swatches.

**Methods:**

- `GET /api/v1/inventory/public/products/<slug>/`

**Send (create/update):** none.

**Returns:** ProductDetailPublic (cards, related cards and variant coordinates as in §3).

**Errors:** none new.

### Attributes and attribute values — `/api/v1/inventory/attributes/`, `/api/v1/inventory/attribute-values/`

**Use it when:** an administrator marks a colour axis as a swatch and sets each value's colour.

**Methods:**

- `GET /api/v1/inventory/attributes/`
- `POST /api/v1/inventory/attributes/`
- `GET /api/v1/inventory/attributes/<id>/`
- `PATCH /api/v1/inventory/attributes/<id>/`
- `GET /api/v1/inventory/attribute-values/`
- `POST /api/v1/inventory/attribute-values/`
- `GET /api/v1/inventory/attribute-values/<id>/`
- `PATCH /api/v1/inventory/attribute-values/<id>/`

**Send (create/update):**

- attribute: `display_as` (`text` default, or `swatch`)
- attribute value: `swatch_hex` (`#RRGGBB` in either case, stored uppercase; `""` clears)

**Returns:** Attribute | list[Attribute] | AttributeValue | list[AttributeValue]

**Errors:**

- `VALIDATION_ERROR` (400) — `display_as` not `text`/`swatch`, or `swatch_hex` not `#RRGGBB`.

## 7. Flows

**Sale strip**

1. `GET /api/v1/inventory/public/products/?on_sale=true&ordering=discount&page_size=5` → cards, each with `compare_at_price` above `price`.
   - Empty `data` → hide the strip.

**Colour swatches**

1. Admin `PATCH /api/v1/inventory/attributes/<colour_id>/` `{ display_as: "swatch" }`.
2. Admin `PATCH /api/v1/inventory/attribute-values/<value_id>/` `{ swatch_hex: "#1C2433" }` per colour.
3. Storefront cards carry `swatches`; the detail's `variants[].coordinates` carry `display_as` and `swatch_hex`.
   - A value without a colour shows `swatch_hex: ""`.

## 8. Gaps

- Card `swatches` stop at six with no total; the detail's `coordinates` carry every value.
- A colour recorded as a product-level value (detail `attributes[]`) has no swatch; only a variant axis does.
- No discount figure on cards; the client computes `1 − price ÷ compare_at_price`. A discount on a non-card variant does not make a product `on_sale`.
- Variant `coordinates` carry no value id.

## Notifications

## 1. Module

- Name: Notifications
- Base path: `/api/v1/notifications/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

- **Announcement**: `products` snapshots taken from 2026-12-08 carry the ProductCard's `swatches`; earlier snapshots do not.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints' request or error behaviour changed this session; announcement create, read and list return the larger card snapshot described in §3.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.
