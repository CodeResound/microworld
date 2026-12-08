# Session 20261208_1715 — content, core, inventory

Branch: `feature/content_collections_20261208_1715`
Scope: Phase 4 of promotions and content (ROADMAP.md §20): curated collections (storefront request CON-1). Staff build hand-picked, ordered collections with texts, colours, two images and an optional window; the storefront reads the live ones as home cards and a page header, and loads the products from the inventory listing scoped to the collection.

## Content

## 1. Module

- Name: Content
- Base path: `/api/v1/content/`
- Auth: `admin/…` needs a staff token (`is_staff`); `public/…` is anonymous (a sent token is ignored); `collections/<id>/images/<kind>/` is public and also accepts a staff token, for previews.

## 2. Conventions

- Response: `{ success, message, data, meta }`; a delete or item removal answers `data: {}` with a `message`.
- Error: `{ success: false, error: { code, message, details }, meta }`; `details` maps a field to a list of strings.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401, `error.details.reason`), `PERMISSION_DENIED` (403).
- Pagination: staff collection list — `?page=`, `?page_size=` (default 20, max 100); `data` is a bare array; `meta` has `count`, `page`, `page_size`, `next`, `previous`. The item list and `public/collections/` are unpaginated arrays.
- IDs: UUID strings on the staff surface; the public surface uses the collection `slug` (the page slug rules, its own namespace).
- Times: ISO 8601 UTC; `shows_from` / `shows_until` sent without an offset are Nepal time; `shows_from_bs` / `shows_until_bs` are `{ year, month, day, month_name, display }` or null.
- List/search/filter/order params: staff collection list — `?q=` (card title, label or slug, at most 100 characters); collections by `position`, then card title, then slug; items by `position`.

## 3. Models

- **CollectionAdmin** — `{ id, slug, label, card_title, page_title, tagline, description, header_image_url?, card_image_url?, text_color, action_color, is_published, shows_from?, shows_from_bs?:json, shows_until?, shows_until_bs?:json, is_live, position, item_count, visible_item_count, created_at, updated_at }`
  - Live: published, and `shows_from` ≤ now < `shows_until` where set.
  - Image URLs are API paths with `?v=`; they change on every edit.
- **CollectionItem** — `{ id, product: { id, name, slug, status[enum] }, position, is_visible, created_at }`
- **CollectionCard** — `{ slug, label, card_title, tagline, card_image_url?, text_color, action_color, product_count }`
- **CollectionPublic** — `{ slug, label, card_title, page_title, tagline, description, header_image_url?, card_image_url?, text_color, action_color, product_count }`

## 4. Enums

- `CollectionItem.product.status`: `draft | published | archived`
- Collection image `kind`: `header | card`

## 5. Dependency order

- `CollectionItem` needs a `Collection` and an inventory product (external module).
- A public collection read, its image and the collection grid need a live `Collection`; a home card also needs a visible product in it.

**Start here:** `POST /api/v1/content/admin/collections/`

## 6. Endpoints

### Collections — `/api/v1/content/admin/collections/`

**Use it when:** the admin collections list and the collection form (texts, colours, images, schedule).
**Methods:**
- `GET /api/v1/content/admin/collections/`
- `POST /api/v1/content/admin/collections/`
- `GET /api/v1/content/admin/collections/<id>/`
- `PATCH /api/v1/content/admin/collections/<id>/`
- `DELETE /api/v1/content/admin/collections/<id>/`
**Send (create/update):**
- create: `slug`, `label`, `card_title`, `page_title` (required); `tagline`, `description`, `text_color`, `action_color`, `is_published`, `shows_from`, `shows_until`, `position`; one of `header_image` / `card_image` as a multipart file
- update: any subset; `null` clears `shows_from`, `shows_until` or an image
**Returns:** CollectionAdmin | list[CollectionAdmin]
**Notes:**
- One file per request; send the second image in its own PATCH.
- Images: JPEG, PNG or WEBP, at most 5 MB and 40 megapixels; stored without metadata, not resized. A replaced or cleared file is deleted.
- `null` clears only `shows_from`, `shows_until` and the images; send `""` to clear a text or colour.
- Deleting a collection deletes its items and images, never the products.
**Errors:**
- `VALIDATION_ERROR` (400) — missing or blank required text, bad slug, over-long text, colour not `#RRGGBB`, bad datetime, negative position, bad image.
- `BAD_REQUEST` (400) — more than one file in one request.
- `CONTENT_COLLECTION_WINDOW_INVALID` (400) — `shows_until` not after `shows_from`.
- `CONTENT_COLLECTION_SLUG_TAKEN` (409) — another collection has this slug.
- `NOT_FOUND` (404) — no such collection.

### Collection items — `/api/v1/content/admin/collections/<id>/items/`

**Use it when:** the collection form's products tab: picker and list.
**Methods:**
- `GET /api/v1/content/admin/collections/<id>/items/`
- `POST /api/v1/content/admin/collections/<id>/items/`
- `DELETE /api/v1/content/admin/collections/<id>/items/<item_id>/`
**Send (create/update):**
- add: `product` (an inventory product id, any status)
**Returns:** list[CollectionItem] | CollectionItem
**Notes:**
- An added product goes to the end; at most 200 per collection.
- A draft or archived product stays hidden (`is_visible: false`) until the storefront shows it.
**Errors:**
- `VALIDATION_ERROR` (400) — `product` missing or not a UUID.
- `CONTENT_COLLECTION_ITEM_PRODUCT_INVALID` (400) — no such product.
- `CONTENT_COLLECTION_ITEMS_FULL` (400) — already 200 products.
- `CONTENT_COLLECTION_ITEM_DUPLICATE` (409) — already in the collection.
- `NOT_FOUND` (404) — no such collection or item.

### Reorder items — `/api/v1/content/admin/collections/<id>/items/order/`

**Use it when:** the admin drops a dragged product.
**Methods:**
- `PUT /api/v1/content/admin/collections/<id>/items/order/`
**Send (create/update):**
- `items`: every item id of the collection, exactly once, in the new order
**Returns:** list[CollectionItem]
**Notes:**
- Positions become 0, 1, 2, …; the storefront grid's default order follows at once.
**Errors:**
- `VALIDATION_ERROR` (400) — `items` missing or malformed.
- `CONTENT_COLLECTION_ORDER_INVALID` (400) — an item missing, repeated or foreign.
- `NOT_FOUND` (404) — no such collection.

### Live collections — `/api/v1/content/public/collections/`

**Use it when:** the storefront home featured cards.
**Methods:**
- `GET /api/v1/content/public/collections/`
**Send (create/update):** none
**Returns:** list[CollectionCard]
**Notes:**
- Live collections with at least one visible product, by position. Cacheable for 60 seconds.
**Errors:**
- none

### Live collection — `/api/v1/content/public/collections/<slug>/`

**Use it when:** the `/featured/<slug>` page header.
**Methods:**
- `GET /api/v1/content/public/collections/<slug>/`
**Send (create/update):** none
**Returns:** CollectionPublic
**Notes:**
- The grid is `GET /api/v1/inventory/public/products/?collection=<slug>` (inventory module). Cacheable for 60 seconds.
**Errors:**
- `NOT_FOUND` (404) — unknown slug, or not live.

### Collection image — `/api/v1/content/collections/<id>/images/<kind>/`

**Use it when:** an `<img src>` for a card or header (use the `_url` field).
**Methods:**
- `GET /api/v1/content/collections/<id>/images/<kind>/`
**Send (create/update):** none
**Returns:** the raw image bytes
**Notes:**
- Public while the collection is live (cached a day); a staff token previews a not-live one.
**Errors:**
- `NOT_FOUND` (404) — unknown collection or kind, no such image, or not live for a non-staff caller.

## 7. Flows

**Build a collection**
1. `POST /api/v1/content/admin/collections/` `{ slug, label, card_title, page_title }` → CollectionAdmin `id`.
   - `CONTENT_COLLECTION_SLUG_TAKEN` → edit the existing one.
2. `PATCH /api/v1/content/admin/collections/<id>/` multipart `header_image`, then `card_image`.
   - `BAD_REQUEST` → one file per request.
3. `POST /api/v1/content/admin/collections/<id>/items/` `{ product }` per product.
   - `CONTENT_COLLECTION_ITEM_DUPLICATE` → skip.
4. `PUT /api/v1/content/admin/collections/<id>/items/order/` `{ items }` after a drag.
   - `CONTENT_COLLECTION_ORDER_INVALID` → reload items, retry.
5. `PATCH /api/v1/content/admin/collections/<id>/` `{ is_published: true, shows_from?, shows_until? }` → live in its window.

**Browse a collection**
1. `GET /api/v1/content/public/collections/` → cards by `slug`.
2. `GET /api/v1/content/public/collections/<slug>/` → header; with `GET /api/v1/inventory/public/products/?collection=<slug>&include_facets=true` → grid in the admin's order.
   - `NOT_FOUND` or `VALIDATION_ERROR` on `collection` → ended; show not-found.

## 8. Gaps

- Collections are hand-picked only; no saved-filter collections and no bulk add.
- CON-3 (storefront merchandising) waits for the storefront's field lists.

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: `BAD_REQUEST` (400, `Bad request.`, `details: {}`) also answers a request refused while its body is read: more than one uploaded file, or over Django's body or field-count limits. It answered `INTERNAL_SERVER_ERROR` (500) before.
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

Unchanged this session. In the app inventory, content gains collections and now depends on inventory. Content's two new public reads share `storefront_read` and the 60-second public cache. Its collection image stream shares `storefront_media`.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session.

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
- List/search/filter/order params: the public product listing gains `?collection=<slug>` (a live content collection's products; filters, `q` and facets work within it) and `ordering=curated` (the collection's own order; the default with `collection`, refused without it).

## 3. Models

No models were created or modified this session.

## 4. Enums

- Public listing `ordering`: `newest | price_asc | price_desc | featured | name | rating | popular | discount | curated`

## 5. Dependency order

- A `?collection=` listing needs a live content collection (external module).

**Start here:** unchanged.

## 6. Endpoints

### Storefront product listing — `/api/v1/inventory/public/products/`

**Use it when:** a collection page's product grid, besides the category and search listings.
**Methods:**
- `GET /api/v1/inventory/public/products/`
**Send (create/update):** none
**Returns:** list[ProductCard]
**Notes:**
- `collection=<slug>` scopes the listing to that live collection's visible products; `ordering=curated` (default there) keeps the admin's order.
**Errors:**
- `VALIDATION_ERROR` (400) — `details.collection`: unknown or not-live collection; `details.ordering`: `curated` without `collection`.

## 7. Flows

**Browse a collection's grid**
1. `GET /api/v1/inventory/public/products/?collection=<slug>&include_facets=true` → cards in the admin's order, with facets.
   - `VALIDATION_ERROR` on `collection` → the collection ended; show not-found.
2. Add `brands=`, `price_max=`, `ordering=price_asc`, … with `collection` kept.

## 8. Gaps

- None new this session.
