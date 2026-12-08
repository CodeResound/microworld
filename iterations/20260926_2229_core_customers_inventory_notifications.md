# Session 20260926_2229 — core, customers, inventory, notifications

Branch: `feature/storefront_product_cards_20260926_2229`
Scope: Phase 2 of the storefront-requests track (ROADMAP.md §18): product cards and detail (storefront 2.1, 2.2, 2.3, 2.10, 2.11, 2.12). Cards carry the default variant, the price range and the rating; related products are cards; autocomplete returns linkable suggestions; categories and brands carry descriptions and a brand has its own public read.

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none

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

**WishlistItem**, **RecentlyViewed** — unchanged shape
- The embedded `product` ProductCard gains `default_variant`, `price_min`, `price_max`, `rating_average`, `rating_count` (see the Inventory block).

**ReviewPublic list meta** — `{ rating: { average?, count } }`
- `average` rounds halves up to one decimal, the same rule as the card's `rating_average`.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### My reviews — `/api/v1/customers/me/reviews/<id>/`

**Use it when:** a shopper edits or deletes their review.
**Methods:**
- `PATCH /api/v1/customers/me/reviews/<id>/`
- `DELETE /api/v1/customers/me/reviews/<id>/`
**Send (create/update):**
- update: unchanged
**Returns:** unchanged
**Notes:**
- Also updates the rating shown on the product's cards.
**Errors:**
- unchanged

### Moderate a review — `/api/v1/customers/admin/reviews/<id>/moderate/`

**Use it when:** staff approve or reject a pending review.
**Methods:**
- `POST /api/v1/customers/admin/reviews/<id>/moderate/`
**Send (create/update):**
- moderate: unchanged
**Returns:** unchanged
**Notes:**
- An approval also updates the rating shown on the product's cards.
**Errors:**
- unchanged

## 7. Flows

**One-tap add to cart from the wishlist**
1. `GET /api/v1/customers/me/wishlist/` → each row's `product.default_variant`.
2. `POST /api/v1/orders/cart/items/` with that id as `variant`.
   - `ORDERS_CART_ITEM_UNAVAILABLE` → the product left the storefront.

## 8. Gaps

- none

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
- List/search/filter/order params: unchanged this session.

## 3. Models

**ProductCard** — `{ id, name, slug, brand_name, category_slug, short_description, is_featured, default_variant?, price?, compare_at_price?, price_min?, price_max?, availability:[enum], primary_image?:json, rating_average?:number, rating_count }`
- `default_variant`, `price_min`, `price_max`, `rating_average`, `rating_count` are new.
- `price_min`/`price_max` span the active variants; `rating_average` is one decimal, halves up.

**VariantPublic** — gains `is_default`.

**ProductDetailPublic** — `related` entries are full ProductCards plus `product_id` and `relation`.

**NavDepartment** — each category gains `description`.

**BrandPublic** — `{ id, name, slug, logo_url?, description }`
- `description` is new.

**Autocomplete** — `{ products:[{ id, name, slug, category_slug, primary_image?:json, price? }], categories:[{ name, slug }], brands:[{ name, slug }] }`
- Replaces the bare list of product names.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Storefront brand — `/api/v1/inventory/public/brands/<slug>/`

**Use it when:** the header of a brand's filtered listing.
**Methods:**
- `GET /api/v1/inventory/public/brands/<slug>/`
**Send (create/update):** none
**Returns:** BrandPublic
**Notes:**
- Public; a sent token is ignored.
**Errors:**
- `NOT_FOUND` (404) — no such brand, or it is inactive.

### Search autocomplete — `/api/v1/inventory/public/search/autocomplete/`

**Use it when:** the search box suggestions.
**Methods:**
- `GET /api/v1/inventory/public/search/autocomplete/?q=<term>`
**Send (create/update):** none
**Returns:** Autocomplete
**Notes:**
- Up to 10 products, 5 categories and 5 brands.
- Under 2 characters, all three lists are empty.
**Errors:**
- none

### Listing and detail — `/api/v1/inventory/public/products/`

**Use it when:** product grids and the product page.
**Methods:**
- `GET /api/v1/inventory/public/products/`
- `GET /api/v1/inventory/public/products/<slug>/`
**Send (create/update):** none
**Returns:** list[ProductCard] | ProductDetailPublic
**Notes:**
- Cards carry the new fields; the detail's variants carry `is_default` and related entries are cards.
**Errors:**
- unchanged

## 7. Flows

**Pick a suggestion**
1. `GET /api/v1/inventory/public/search/autocomplete/?q=mac` → Autocomplete.
2. A product pick → `GET /api/v1/inventory/public/products/<slug>/`; a category pick → `GET /api/v1/inventory/public/products/?category=<slug>`; a brand pick → `?brands=<slug>` plus `GET /api/v1/inventory/public/brands/<slug>/` for the header.

## 8. Gaps

- none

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

**Announcement** — unchanged shape
- `products` snapshots taken from now on carry the larger ProductCard shape; older snapshots keep theirs.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added or retired; the announcement responses' snapshots grow as described in §3.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- Snapshots taken before this session lack the newer card fields; treat them as optional.
