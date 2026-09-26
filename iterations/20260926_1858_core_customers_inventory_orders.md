# Session 20260926_1858 — core, customers, inventory, orders

Branch: `feature/report_history_and_views_20260926_1858`
Scope: Phase 6 of the email and recovery track (ROADMAP.md §17). A daily stock-at-risk snapshot and an identity-free product-view counter, so the trading report's "yesterday" stock figure and its product views are real.

## Core

## 1. Module

- Name: `core`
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
- A new throttle scope `storefront_view` (30/minute per IP) governs the product-view beacon.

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

- None new.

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

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added, changed, or retired this session. The orders trading report no longer reads customer `product_viewed` activity; recently viewed is unchanged.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.

## Inventory

## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
- Auth: the new endpoint is public (no auth).

## 2. Conventions

- Response: `{ success, message, data, meta }`.
- Error: `{ success: false, error: { code, message, details }, meta }`.
- Auth failures: none on public endpoints.
- Pagination: unchanged this session.
- IDs: products are addressed by slug on the storefront.
- Times: the view count is kept per Nepal-time day.
- List/search/filter/order params: unchanged this session.

## 3. Models

No client-visible models were created or modified this session. The view beacon returns an empty `data`.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- A product view needs a published product.

**Start here:** unchanged.

## 6. Endpoints

### Product view beacon — `/api/v1/inventory/public/products/<slug>/view/`

**Use it when:** the storefront product page has opened, once per page open, fire and forget.
**Methods:**
- `POST /api/v1/inventory/public/products/<slug>/view/`
**Send (create/update):** none
**Returns:** empty `data`, message `View recorded.`
**Notes:**
- Public; throttle `storefront_view`, 30 per minute per IP.
- Adds one to the product's count for today (Nepal time); nothing about the visitor is stored, and a token, if sent, is ignored.
- Do not retry it, block on it, or call it from prefetching.
**Errors:**
- `NOT_FOUND` (404) — no published product with that slug; nothing counted.
- `RATE_LIMIT_EXCEEDED` (429) — that view is not counted.

## 7. Flows

**Open a product page**
1. `GET /api/v1/inventory/public/products/<slug>/` → the product detail.
   - `NOT_FOUND` → show not-found; skip step 2.
2. `POST /api/v1/inventory/public/products/<slug>/view/` without waiting → counted.
   - Any failure → ignore it.

## 8. Gaps

- Views are page opens, not people: one visitor can count many times, up to the per-IP throttle.

## Orders

## 1. Module

- Name: Orders
- Base path: `/api/v1/orders/`
- Auth: Bearer staff token on the report.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

**DayFigures** — unchanged shape `{ revenue, orders, units, average_order?, stock_at_risk?, product_views }`
- `stock_at_risk` on `yesterday` is now that day's closing count; `null` only when no snapshot was taken.
- `product_views` now counts every product-page open, signed in or not.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Trading report — `/api/v1/orders/admin/reports/trading/`

**Use it when:** the admin Today board's chart and today-versus-yesterday tiles.
**Methods:**
- `GET /api/v1/orders/admin/reports/trading/`
**Send (create/update):** none
**Returns:** unchanged shape; DayFigures values as noted in §3.
**Errors:**
- none new.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- Revenue history is still recomputed on every read; cancelling an old order changes the days it counted in.
