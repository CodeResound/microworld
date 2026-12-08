# Session 20261209_0036 — content, core, inventory

Branch: `feature/home_hero_slides_20261209_0036`
Scope: ROADMAP.md §21 Phase 6 — the home hero slides in `content`, per `concepts/content.txt` revision 2026-12-09 (home hero).

## Content

## 1. Module

- Name: Content
- Base path: `/api/v1/content/`
- Auth: `admin/hero/…` needs a Bearer staff token with `is_staff`; `public/hero/` needs none and ignores any token.

## 2. Conventions

- Response: `{ success, message, data, meta }`; a delete answers `data: {}` with a `message`.
- Error: `{ success: false, error: { code, message, details }, meta }`; `details` maps a field to a list of strings.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401, `details.reason`), `PERMISSION_DENIED` (403) on admin endpoints.
- Pagination: `?page=` / `?page_size=` on the staff hero list; `public/hero/` is unpaginated.
- IDs: UUID strings.
- Times: ISO 8601 UTC; `shows_from` / `shows_until` sent without an offset are Nepal time; `_bs` twins `{ year, month, day, month_name, display }` or `null`.
- List/search/filter/order params: display order (`position`, then creation); no filters.

## 3. Models

**HeroSlideAdmin** `{ id, product: { id, name, slug, status[enum] }, is_visible, youtube_url, youtube_video_id?, quote, display_price?, is_published, shows_from?, shows_from_bs?:json, shows_until?, shows_until_bs?:json, is_live, position, created_at, updated_at }`
- `display_price` is display-only, never charged.

**HeroSlidePublic** `{ id, youtube_url, youtube_video_id, quote, display_price?, product: ProductCard }`
- `product` is the inventory ProductCard.

## 4. Enums

- `HeroSlideAdmin.product.status`: draft | published | archived

## 5. Dependency order

- `HeroSlide` needs `Product` (external module: inventory).

**Start here:** `POST /api/v1/content/admin/hero/` with an inventory product id.

## 6. Endpoints

### Hero slides — `/api/v1/content/admin/hero/`

**Use it when:** the admin home hero screen.
**Methods:**
- `GET /api/v1/content/admin/hero/`
- `POST /api/v1/content/admin/hero/`
- `GET /api/v1/content/admin/hero/<id>/`
- `PATCH /api/v1/content/admin/hero/<id>/`
- `DELETE /api/v1/content/admin/hero/<id>/`
**Send (create/update):**
- create: `product`, `youtube_url`, `quote`, `display_price`, `is_published`, `shows_from`, `shows_until`, `position`
- update: any subset; `null` clears `display_price`, `shows_from`, `shows_until`
**Returns:** HeroSlideAdmin | list[HeroSlideAdmin]
**Notes:**
- `youtube_url` must be an https YouTube watch, shorts, embed, live or youtu.be link.
- At most 20 slides; `position` omitted goes last.
- A slide is on the public hero exactly when `is_live && is_visible`.
**Errors:**
- `VALIDATION_ERROR` (400) — invalid fields
- `CONTENT_HERO_PRODUCT_INVALID` (400) — unknown product
- `CONTENT_HERO_WINDOW_INVALID` (400) — end not after start
- `CONTENT_HERO_FULL` (400) — 20 slides exist
- `NOT_FOUND` (404) — unknown id

### Home hero — `/api/v1/content/public/hero/`

**Use it when:** the storefront home page hero.
**Methods:**
- `GET /api/v1/content/public/hero/`
**Send (create/update):** none
**Returns:** list[HeroSlidePublic]
**Notes:**
- Live slides whose product the storefront shows, in display order, unpaginated; `Cache-Control: public, max-age=60`.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429)

## 7. Flows

**Set up the home hero**
1. Pick a product from the inventory staff product list; keep its `id`.
2. `POST /api/v1/content/admin/hero/` → HeroSlideAdmin.
   - `CONTENT_HERO_FULL` → delete an old slide.
3. `GET /api/v1/content/public/hero/` → the slide appears once live and its product is shown.

## 8. Gaps

- A slide has no image or link of its own; the server does not check that the video exists.
- No rotation interval, autoplay or sound hint; the storefront decides.
- `display_price` is not compared with the product's price.
- No `start_seconds`; a start time lives only in `youtube_url` (`&t=`).

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: the `VALIDATION_ERROR` example now shows the real message, `Validation failed.`.
- Times: a hero slide's `shows_from` / `shows_until` sent without an offset are read as Nepal time.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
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
- Base path: unchanged this session.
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
