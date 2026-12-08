# Session 20261208_1252 — core, inventory, orders

Branch: `feature/order_lookup_bestsellers_20261208_1252`
Scope: Phase 2 of the storefront requests, round 2 (ROADMAP.md §19): the customer's order lookup by number (ORD-5) and the public bestsellers strip (INV-7).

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

No models were created or modified this session. The orders module's bestsellers return this module's **ProductCard** unchanged.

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

## Orders

## 1. Module

- Name: Orders
- Base path: `/api/v1/orders/`
- Auth: customer Bearer token on `cart/…`, `checkout/`, `mine/…`; staff Bearer token with `is_staff` on `admin/…`; **none** on `public/bestsellers/` (a sent token is ignored).

## 2. Conventions

- Response: project envelope `{ success, message, data, meta }`; unchanged this session.
- Error: `{ success: false, error: { code, message, details }, meta }`; unchanged this session.
- Auth failures: `AUTHENTICATION_REQUIRED` (401) with no token, `AUTHENTICATION_FAILED` (401) for a rejected or wrong-kind token; the public bestsellers return neither.
- Pagination: unchanged; `public/bestsellers/` returns a bare, unpaginated array.
- IDs: UUID strings; an order is also addressable by its `order_number` (`MW-2026-000042`) on `mine/by-number/<order_number>/`.
- Times: unchanged this session.
- List/search/filter/order params:
  - Bestsellers: `days` 1–90 (default 30), `limit` 1–24 (default 12).
- Throttling and caching: `public/bestsellers/` uses `storefront_read` (120/minute/IP, shared with the inventory storefront) and carries `Cache-Control: public, max-age=60`.

## 3. Models

- **OrderDetail**: unchanged; now also returned by `mine/by-number/<order_number>/`.
- **Bestseller**: the inventory module's **ProductCard**, unchanged — no unit, revenue or order figure.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- `mine/by-number/` needs an order placed by the caller.
- `public/bestsellers/` needs sales in the window on products the storefront shows (inventory module).

**Start here:** `GET /api/v1/orders/public/bestsellers/` (anonymous).

## 6. Endpoints

### My order by number — `/api/v1/orders/mine/by-number/<order_number>/`

**Use it when:** the shopper opens an order from an email, the confirmation page or a typed number.

**Methods:**

- `GET /api/v1/orders/mine/by-number/<order_number>/` (`orders.order.read_own_by_number`)

**Send (create/update):** none.

**Returns:** OrderDetail

**Notes:**

- Exact match, case-insensitive; a malformed number is simply `NOT_FOUND`.
- Ownership-scoped: another customer's number reads as not found.

**Errors:**

- `NOT_FOUND` (404) — no such number, or another customer's order.

### Bestsellers — `/api/v1/orders/public/bestsellers/` — PUBLIC

**Use it when:** the storefront home page's bestseller strip.

**Methods:**

- `GET /api/v1/orders/public/bestsellers/?days=&limit=` (`orders.bestseller.list`)

**Send (create/update):** none.

**Returns:** list[ProductCard]

**Notes:**

- Ranked by units sold, then revenue, then product id; every variant of a product adds up.
- Cancelled and returned orders do not count; a sale counts from placement.
- Only products the storefront shows now, skipped before `limit` applies; the list is shorter than `limit` only when fewer products sold, and `[]` with no sales.
- No sales figure is returned.

**Errors:**

- `VALIDATION_ERROR` (400) — `days` or `limit` out of range or not a whole number.

## 7. Flows

**Open an order from its number (shopper)**

1. `GET /api/v1/orders/mine/by-number/MW-2026-000042/` with the customer token → OrderDetail.
   - `NOT_FOUND` → offer the "my orders" list.
   - `AUTHENTICATION_REQUIRED` → sign in, then retry.
   - `AUTHENTICATION_FAILED` with `details.reason: "token_not_valid"` → refresh and retry once.

**Home bestseller strip (anonymous)**

1. `GET /api/v1/orders/public/bestsellers/?limit=12` → list[ProductCard].
   - `[]` → hide the strip.
2. A card opens `GET /api/v1/inventory/public/products/<slug>/` (inventory module).
3. Signed in, "Add to cart" posts the card's `default_variant` to `POST /api/v1/orders/cart/items/`.

## 8. Gaps

- Bestsellers count an order from placement, so a later cancellation leaves the strip only then; the strip can be a minute stale.
- The rank order of the store's sales is public by design; no figure is, though a short window's row count shows how many distinct products sold.
