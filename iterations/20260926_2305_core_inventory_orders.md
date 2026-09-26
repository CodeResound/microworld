# Session 20260926_2305 — core, inventory, orders

Branch: `feature/storefront_cart_and_orders_20260926_2305`
Scope: Phase 4 of the storefront-requests track (ROADMAP.md §18): cart and my orders (storefront 4.3, 4.4, 4.5, 4.6, 4.7, 5.3, 5.4, 5.5, 5.7).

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none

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
- List/search/filter/order params: `GET /api/v1/orders/mine/` gains `status`.

## 3. Models

**CartItem** — `{ id, variant, product_name, product_slug, category_slug, primary_image?:json, sku, variant_suffix, unit_price, quantity, line_total, is_available, unavailable_reason?:[enum], available_quantity? }`
- `category_slug`, `primary_image`, `unavailable_reason` and `available_quantity` are new.
- `available_quantity` is set only when `unavailable_reason` is `insufficient_stock`.

**Cart** — `{ items:[CartItem], total, orderable_total }`
- `orderable_total` is new: the sum over available lines.

**OrderItem** — gains `product_slug` and `primary_image?:json`, read live.

## 4. Enums

- CartItem.unavailable_reason: inactive | unpublished | insufficient_stock
- Add-to-cart mode: set | increment
- Reorder skipped[].reason: inactive | unpublished

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Cart items — `/api/v1/orders/cart/items/`

**Use it when:** adding to the cart, and emptying it.
**Methods:**
- `POST /api/v1/orders/cart/items/`
- `DELETE /api/v1/orders/cart/items/`
**Send (create/update):**
- add: `variant`, `quantity`, optional `mode` (`set` | `increment`)
**Returns:** CartItem (add, 201) | Cart (clear)
**Notes:**
- `increment` adds to a carted quantity; two tabs incrementing together both count.
- Clear returns the empty cart.
**Errors:**
- `ORDERS_CART_QUANTITY_INVALID` (400) — the result would pass 20; nothing changes.
- `VALIDATION_ERROR` (400) — an unknown `mode`.

### Reorder — `/api/v1/orders/mine/<id>/reorder/`

**Use it when:** "Buy again" on an order.
**Methods:**
- `POST /api/v1/orders/mine/<id>/reorder/`
**Send (create/update):** none
**Returns:** Cart plus `skipped:[{ variant, product_name, reason:[enum] }]`
**Notes:**
- Quantities add to what is carted, capped at 20; prices are today's.
**Errors:**
- `NOT_FOUND` (404) — another customer's order or an unknown id.

### My orders — `/api/v1/orders/mine/`

**Use it when:** the order history with a status filter.
**Methods:**
- `GET /api/v1/orders/mine/?status=<status>`
**Send (create/update):** none
**Returns:** list[OrderRow]
**Errors:**
- `VALIDATION_ERROR` (400) — an unknown `status`.

## 7. Flows

**Buy again**
1. `POST /api/v1/orders/mine/<id>/reorder/` → Cart with `skipped`.
2. Show the cart; mention each skipped line.
   - `NOT_FOUND` → back to the order list.

**Fix an unavailable cart line**
1. `GET /api/v1/orders/cart/` → a line with `unavailable_reason: "insufficient_stock"`, `available_quantity: 3`.
2. `PATCH /api/v1/orders/cart/items/<id>/` with `quantity: 3` → the line is available; `orderable_total` includes it.

## 8. Gaps

- A delivery-fee change is emailed, but the fee itself is still staff-set after placement.
