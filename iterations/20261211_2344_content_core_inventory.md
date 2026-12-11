# Session 20261211_2344 — content, core, inventory

Branch: `feature/pin_home_browse_categories_20261211_2344`
Scope: home Browse sections. Staff pin categories to the storefront home page; the public read returns each pinned category with its top 16 product cards. Inventory gains no endpoint; it supplies the category rule, the ranking and the category header to content. Core's project-level contract lists the new public read.

## Content


## 1. Module

- Name: Content
- Base path: `/api/v1/content/`
- Auth: staff Bearer token on `admin/…`; `public/…` needs none, and a sent token is ignored.

## 2. Conventions

- Response: `{ success, message, data, meta }`.
- Error: `{ success: false, error: { code, message, details }, meta }`; `details` maps a field to a list of strings.
- Auth failures: 401 without a valid staff token, 403 for a non-staff token, on `admin/…` only.
- Pagination: the staff section list takes `?page=` / `?page_size=` (default 20, max 100); `data` is a bare array with `meta` `count`, `page`, `page_size`, `next`, `previous`. The public read is an unpaginated bare array.
- IDs: UUID strings; a malformed id is `NOT_FOUND` (404).
- Times: ISO 8601, UTC (`created_at`, `updated_at`).
- List/search/filter/order params: none beyond pagination; display order is `position`, then creation.

## 3. Models

**HomeSectionAdmin** `{ id, category: { id, name, slug, is_active }, is_visible, heading, position, is_published, created_at, updated_at }`
- `is_visible`: the category and its department are active.
- One section per category; at most 12 sections.

**HomeSectionPublic** `{ id, heading, category: { id, name, slug, image_url? }, products: list[ProductCard] }`
- `heading` falls back to the category's name; `products` holds 1 to 16 inventory ProductCards: featured first, then 30-day page views, then newest, subcategories included.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- `HomeSection` needs an inventory `Category` (external module).

**Start here:** pick a category from the inventory staff category list, then `POST /api/v1/content/admin/home-sections/`.

## 6. Endpoints

### Home Browse sections — `/api/v1/content/admin/home-sections/`

**Use it when:** the admin home page screen's Browse panel: pin, rename, order, publish and unpin categories.
**Methods:**
- `GET /api/v1/content/admin/home-sections/`
- `POST /api/v1/content/admin/home-sections/`
- `GET /api/v1/content/admin/home-sections/<id>/`
- `PATCH /api/v1/content/admin/home-sections/<id>/`
- `DELETE /api/v1/content/admin/home-sections/<id>/`
**Send (create/update):**
- create: `category` (required), `heading`, `is_published`, `position`
- update: any subset of the same fields
**Returns:** HomeSectionAdmin | list[HomeSectionAdmin]
**Notes:**
- `position` defaults to last; `heading` defaults to `""`.
- Deleting the category deletes its section.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or malformed field.
- `CONTENT_HOME_SECTION_CATEGORY_INVALID` (400) — no category with this id.
- `CONTENT_HOME_SECTION_CATEGORY_TAKEN` (409) — the category is already pinned.
- `CONTENT_HOME_SECTIONS_FULL` (400) — 12 sections already exist.
- `NOT_FOUND` (404) — no section with this id.

### Home Browse — `/api/v1/content/public/home-sections/`

**Use it when:** the storefront home page's Browse section.
**Methods:**
- `GET /api/v1/content/public/home-sections/`
**Send (create/update):** none
**Returns:** list[HomeSectionPublic]
**Notes:**
- Public, cacheable for 60 seconds; unpaginated, at most 12 rows.
- Rows on a hidden category, or with no listed product, are left out.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — too many requests.

## 7. Flows

**Pin categories (staff)**
1. `POST /api/v1/content/admin/home-sections/` `{ category: <category id>, is_published: true }` → `id`.
   - `CONTENT_HOME_SECTION_CATEGORY_TAKEN` → edit the existing section.
   - `CONTENT_HOME_SECTIONS_FULL` → unpin one first.
2. `PATCH /api/v1/content/admin/home-sections/<id>/` `{ position: <n> }` to reorder.

**Browse from the home page (visitor)**
1. `GET /api/v1/content/public/home-sections/` → one row per section.
   - `[]` → hide the section.
2. A card opens the product by `product.slug`; "see all" opens the inventory listing with `?category=<category.slug>`.

## 8. Gaps

- No hand-picked products in a row; a curated list is a collection.
- No per-row product count; every row holds up to 16 cards.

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
