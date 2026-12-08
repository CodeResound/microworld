# Session 20261208_1544 — core, customers, inventory, notifications, orders, promotions

Branch: `feature/promotions_deals_20261208_1544`
Scope: Phase 1 of promotions and content (ROADMAP.md §20): deals with a countdown (storefront request PRO-1). A new promotions module holds time-boxed campaigns with hand-picked deal prices; cards, variants, cart lines, checkout and staff-placed orders show and charge them.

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

Unchanged this session. The app inventory gains the promotions module, mounted at `/api/v1/promotions/`.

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

- **WishlistItem**, **RecentlyViewed** — the embedded `product` (inventory ProductCard) gains `deal?:json`: `{ campaign, code, price, ends_at, ends_at_bs }` or null.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Wishlist and recently viewed — `/api/v1/customers/me/wishlist/`, `/api/v1/customers/me/recently-viewed/`, `/api/v1/customers/admin/<id>/wishlist/`

**Use it when:** the wishlist grid and the recently-viewed strip show a deal price and countdown on a card.
**Methods:**
- `GET /api/v1/customers/me/wishlist/`
- `POST /api/v1/customers/me/wishlist/`
- `GET /api/v1/customers/me/recently-viewed/`
- `GET /api/v1/customers/admin/<id>/wishlist/`
**Send (create/update):** unchanged.
**Returns:** WishlistItem | list[WishlistItem] | list[ProductCard]
**Notes:**
- Each embedded card carries `deal`, the live campaign deal on the card's variant, or null.
**Errors:**
- none new.

## 7. Flows

**Wishlist**
1. `GET /api/v1/customers/me/wishlist/` → each card's `deal` shows a live campaign price as on the catalogue grid.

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
- Times: `deal.ends_at` is UTC (`…Z`); `deal.ends_at_bs` is the BS date in Nepal time.
- List/search/filter/order params: unchanged — price filters and price ordering keep the regular price.

## 3. Models

- **Deal** — `{ campaign, code, price, ends_at, ends_at_bs:json }`
- **ProductCard** — gains `deal?:json` (the Deal on the card's variant, or null). `price` stays the regular price.
- **VariantPublic** — gains `deal?:json`.
- A deal applies only while its price is below the variant's regular price.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Storefront products — `/api/v1/inventory/public/products/`

**Use it when:** listing grids, the product page and its related strip show a deal price, the struck-through regular price and a countdown.
**Methods:**
- `GET /api/v1/inventory/public/products/`
- `GET /api/v1/inventory/public/products/<slug>/`
**Send (create/update):** none
**Returns:** list[ProductCard] | ProductDetail (each variant and each related card with `deal`)
**Notes:**
- `deal` is supplied by the promotions module's live campaigns.
- A deal takes the strike-through over `compare_at_price`.
**Errors:**
- none new.

## 7. Flows

**Shop the catalogue**
1. `GET /api/v1/inventory/public/products/?category=<slug>` → when a card has `deal`, show `deal.price`, strike through `price`, count down to `deal.ends_at`.
2. `GET /api/v1/inventory/public/products/<slug>/` → show the selected variant's `deal`; `deal.code` is the offer code.

## 8. Gaps

- None new this session.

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

- **Announcement** — each snapshotted `products` card created from 2026-12-08 carries `deal?:json` as it stood when the announcement was created.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Announcements — `/api/v1/notifications/admin/announcements/`

**Use it when:** the announcement form and its preview show product cards with their deal.
**Methods:**
- `POST /api/v1/notifications/admin/announcements/`
- `GET /api/v1/notifications/admin/announcements/`
- `GET /api/v1/notifications/admin/announcements/<id>/`
**Send (create/update):** unchanged.
**Returns:** Announcement | list[Announcement]
**Notes:**
- A snapshot's `deal` may have ended since; compare `deal.ends_at` with now before a countdown.
**Errors:**
- none new.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Orders

## 1. Module

- Name: Orders
- Base path: `/api/v1/orders/`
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

- **CartItem** — gains `regular_price`, `deal?:json`. `unit_price` is now the price charged: the live deal price while one applies, else the regular price.
- **OrderItem** — gains `regular_unit_price`, `campaign_name`, `campaign_code` (`""` when no deal applied).

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Cart — `/api/v1/orders/cart/`

**Use it when:** the cart shows a deal line's price, the struck-through regular price and the countdown.
**Methods:**
- `GET /api/v1/orders/cart/`
- `POST /api/v1/orders/cart/items/`
- `PATCH /api/v1/orders/cart/items/<id>/`
**Send (create/update):** unchanged.
**Returns:** Cart | CartItem
**Notes:**
- `line_total`, `total` and `orderable_total` follow the deal price.
**Errors:**
- none new.

### Checkout and staff placement — `/api/v1/orders/checkout/`, `/api/v1/orders/admin/`

**Use it when:** placing an order that contains deal lines.
**Methods:**
- `POST /api/v1/orders/checkout/`
- `POST /api/v1/orders/admin/`
**Send (create/update):** unchanged.
**Returns:** OrderDetail | OrderAdminDetail
**Notes:**
- Each line is charged the live deal price and snapshots the regular price and the campaign.
- A deal starting or ending after the cart was read trips the existing `expected_total` guard.
**Errors:**
- `ORDERS_CHECKOUT_PRICE_CHANGED` (409) — unchanged code; now also raised when a deal began or ended.

### Order reads — `/api/v1/orders/mine/`, `/api/v1/orders/admin/`

**Use it when:** order detail shows each line's paid and regular price and its campaign.
**Methods:**
- `GET /api/v1/orders/mine/<id>/`
- `GET /api/v1/orders/mine/by-number/<order_number>/`
- `GET /api/v1/orders/admin/<id>/`
- `GET /api/v1/orders/admin/by-number/<order_number>/`
**Send (create/update):** none
**Returns:** OrderDetail | OrderAdminDetail
**Errors:**
- none new.

## 7. Flows

**Build a cart and place the order**
1. `GET /api/v1/orders/cart/` → a deal line shows `unit_price` with `regular_price` struck through and a countdown to `deal.ends_at`.
2. `POST /api/v1/orders/checkout/` `{ address, expected_total }` → 201 OrderDetail; lines keep the deal snapshot.
   - `ORDERS_CHECKOUT_PRICE_CHANGED` (409) → the deal ended meanwhile; re-read the cart and re-confirm.

## 8. Gaps

- None new this session.

## Promotions

## 1. Module

- Name: Promotions
- Base path: `/api/v1/promotions/`
- Auth: `admin/…` needs a staff token (`is_staff`); `public/…` is anonymous (a sent token is ignored).

## 2. Conventions

- Response: `{ success, message, data, meta }`; deletes answer `data: null` with a `message`.
- Error: `{ success: false, error: { code, message, details }, meta }`; `details.overlaps` lists clashing variants on `PROMOTIONS_CAMPAIGN_OVERLAP`.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401, `error.details.reason`), `PERMISSION_DENIED` (403).
- Pagination: staff campaign list, campaign items and live campaign products — `?page=`, `?page_size=` (default 20, max 100); `data` is a bare array; `meta` has `count`, `page`, `page_size`, `next`, `previous`. `public/campaigns/` is an unpaginated array.
- IDs: UUID strings; a campaign also has an ASCII `code` (3–40, hyphen-separated groups of capitals and digits), unique, stored upper-case.
- Times: ISO 8601, responses in UTC; a write without an offset is read as Nepal time; `*_bs` twins are `{ year, month, day, month_name, display }`. Live from `starts_at` (inclusive) to `ends_at` (exclusive).
- List/search/filter/order params: staff campaign list — `?state=`, `?q=`.

## 3. Models

- **CampaignAdmin** — `{ id, name, code, headline, starts_at, starts_at_bs:json, ends_at, ends_at_bs:json, is_published, first_published_at?, state:[enum], item_count, created_at, updated_at }`
  - `ends_at` after `starts_at`, at most 90 days later.
  - The code is frozen once `first_published_at` is set.
- **CampaignItem** — `{ id, variant, sku, variant_suffix, product, product_name, product_slug, regular_price, deal_price, is_variant_active, created_at }`
- **CampaignPublic** — `{ name, code, headline, starts_at, ends_at, ends_at_bs:json, product_count }`
- **Deal** — `{ campaign, code, price, ends_at, ends_at_bs:json }` (shown on inventory cards and variants and orders cart lines)

## 4. Enums

- `CampaignAdmin.state: draft | scheduled | live | ended`

## 5. Dependency order

- `CampaignItem` needs `Campaign`.
- `CampaignItem` needs an active inventory variant (external module).

**Start here:** `POST /api/v1/promotions/admin/campaigns/`

## 6. Endpoints

### Campaigns — `/api/v1/promotions/admin/campaigns/`

**Use it when:** the admin campaigns list, create and edit forms, and the publish switch.
**Methods:**
- `GET /api/v1/promotions/admin/campaigns/`
- `POST /api/v1/promotions/admin/campaigns/`
- `GET /api/v1/promotions/admin/campaigns/<id>/`
- `PATCH /api/v1/promotions/admin/campaigns/<id>/`
- `DELETE /api/v1/promotions/admin/campaigns/<id>/`
**Send (create/update):**
- create: `name`, `code`, `starts_at`, `ends_at`, `headline?`, `is_published?`
- update: any subset
**Returns:** CampaignAdmin | list[CampaignAdmin]
**Notes:**
- Publishing, or moving a published window, re-checks overlaps.
- Delete only while never published; removes the items.
- Every write is audited.
**Errors:**
- `PROMOTIONS_CAMPAIGN_WINDOW_INVALID` (400) — end not after start, or longer than 90 days.
- `PROMOTIONS_CAMPAIGN_CODE_TAKEN` (409) — the code is in use.
- `PROMOTIONS_CAMPAIGN_CODE_LOCKED` (409) — code change after first publish.
- `PROMOTIONS_CAMPAIGN_OVERLAP` (409) — a variant would be in two published campaigns at once.
- `PROMOTIONS_CAMPAIGN_DELETE_BLOCKED` (409) — the campaign has been published.
- `VALIDATION_ERROR` (400) — malformed fields.
- `NOT_FOUND` (404) — no such campaign.

### Campaign variants — `/api/v1/promotions/admin/campaigns/<id>/items/`

**Use it when:** the campaign's products tab: pick variants, set deal prices, remove them.
**Methods:**
- `GET /api/v1/promotions/admin/campaigns/<id>/items/`
- `POST /api/v1/promotions/admin/campaigns/<id>/items/`
- `PATCH /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/`
- `DELETE /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/`
**Send (create/update):**
- create: `variant`, `deal_price`
- update: `deal_price`
**Returns:** CampaignItem | list[CampaignItem]
**Notes:**
- The deal price must be above zero and below the regular price.
- On a live campaign a change is immediate on cards and carts.
**Errors:**
- `PROMOTIONS_ITEM_VARIANT_INVALID` (400) — no active variant with this id.
- `PROMOTIONS_ITEM_PRICE_INVALID` (400) — not between zero and the regular price.
- `PROMOTIONS_ITEM_DUPLICATE` (409) — already in this campaign.
- `PROMOTIONS_CAMPAIGN_OVERLAP` (409) — in another published campaign over overlapping dates.
- `VALIDATION_ERROR` (400) — malformed fields.
- `NOT_FOUND` (404) — no such campaign or item.

### Live campaigns — `/api/v1/promotions/public/campaigns/`

**Use it when:** the home deals strip header and countdown.
**Methods:**
- `GET /api/v1/promotions/public/campaigns/`
**Send (create/update):** none
**Returns:** list[CampaignPublic]
**Notes:**
- Soonest-ending first; only campaigns with a product the storefront shows.
- `Cache-Control: public, max-age=60`; `storefront_read` throttle.
**Errors:**
- none

### Live campaign products — `/api/v1/promotions/public/campaigns/<code>/products/`

**Use it when:** the products in a deals strip or deals page.
**Methods:**
- `GET /api/v1/promotions/public/campaigns/<code>/products/`
**Send (create/update):** none
**Returns:** list[ProductCard] (inventory module), each with `deal`
**Notes:**
- Paginated; in the order added; the code is matched case-insensitively.
**Errors:**
- `NOT_FOUND` (404) — no such campaign, or not live.

## 7. Flows

**Run a weekend sale**
1. `POST /api/v1/promotions/admin/campaigns/` → CampaignAdmin `id` (state `draft`).
   - `PROMOTIONS_CAMPAIGN_WINDOW_INVALID` → fix the dates.
2. `POST /api/v1/promotions/admin/campaigns/<id>/items/` `{ variant, deal_price }` per variant.
   - `PROMOTIONS_ITEM_PRICE_INVALID` → lower the deal price.
3. `PATCH /api/v1/promotions/admin/campaigns/<id>/` `{ is_published: true }` → `scheduled` or `live`.
   - `PROMOTIONS_CAMPAIGN_OVERLAP` → remove the named variant or move a window.

**Shop a deal**
1. `GET /api/v1/promotions/public/campaigns/` → `code` per strip.
2. `GET /api/v1/promotions/public/campaigns/<code>/products/` → cards with `deal`.
   - `NOT_FOUND` → the campaign just ended; drop the strip.
3. Add to cart and check out through the orders module; the cart line's `unit_price` is the deal price.

## 8. Gaps

- Coupons (PRO-2) are not built yet; they are Phase 2 of ROADMAP.md §20.
- Public responses are cached for 60 seconds, so a campaign can appear or end up to a minute late on a cached page; checkout always charges the live price.
