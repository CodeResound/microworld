# Session 20260926_1326 — core, inventory, orders

Branch: `feature/order_admin_console_20260926_1326`
Scope: Phase 5 of the admin-portal request plan (items 2.7, 4.1, 4.2, 4.3, 4.6, 4.8, 4.10, 4.11, 4.12).
- Order-number lookup.
- Queue filters and money columns.
- Staff-note writes.
- Walk-in sales without a customer.
- Linked payment reversals.

Inventory's stock-ledger date filter now shares a parser in `core` with orders. Its behavior is unchanged.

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
- List/search/filter/order params:
  - Date-window filters now return the same messages in every app:
    - "Must be a date in YYYY-MM-DD form."
    - "Must not be earlier than date_from."
    - the fiscal-year message.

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

- None introduced this session.

## Inventory

## 1. Module

- Name: `inventory`
- Base path: `/api/v1/inventory/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged. The stock-ledger `date_from`/`date_to` parsing moved to a shared helper with identical messages.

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

- None introduced this session.

## Orders

## 1. Module

- Name: `orders`
- Base path: `/api/v1/orders/`
- Auth: unchanged. Staff endpoints need an `is_staff` token.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: UUIDs. The one exception is `admin/by-number/<order_number>/`, addressed by `MW-…` number.
- Times: unchanged this session.
- List/search/filter/order params:
  - Staff queue adds `?variant=`, `?product=`, `?date_from=`, `?date_to=` (inclusive NPT days on the placement time) and `?fiscal_year=`.

## 3. Models

- **OrderItem** — adds `{ product }`, on the customer and staff views.
- **OrderAdminRow** — adds `{ amount_paid, balance_due, delivered_at?, delivered_at_bs? }`
  - `customer`, `customer_email` and `customer_name` are nullable, for walk-in sales.
- **OrderAdminDetail** — adds `{ customer_phone? }`; the `customer*` fields are nullable.
- **PaymentRecord** — adds `{ reverses?, note }`

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- A walk-in order no longer needs a customer.

**Start here:** unchanged.

## 6. Endpoints

### Order by number — /api/v1/orders/admin/by-number/<order_number>/

**Use it when:** opening an order from a link or search that carries its number.

**Methods:**
- `GET /api/v1/orders/admin/by-number/<order_number>/` (`orders.order.read_by_number`)

**Send (create/update):** none

**Returns:** OrderAdminDetail

**Notes:**
- Case-insensitive exact match.

**Errors:** none beyond `NOT_FOUND` (404)

### Staff note — /api/v1/orders/admin/<id>/staff-note/

**Use it when:** editing the internal note on an order.

**Methods:**
- `PATCH /api/v1/orders/admin/<id>/staff-note/` (`orders.order.set_staff_note`)

**Send (create/update):**
- `staff_note` (≤ 500; empty clears)

**Returns:** OrderAdminDetail

**Notes:**
- Overwrite at any status; audited with old and new text; never customer-visible.

**Errors:**
- `VALIDATION_ERROR` (400) — missing or over-long note

### Staff placement — /api/v1/orders/admin/

**Use it when:** ringing up a counter sale with no customer record.

**Methods:**
- `POST /api/v1/orders/admin/` (`orders.order.place`)

**Send (create/update):**
- `customer` may be omitted or null when `channel` is `walk_in`

**Returns:** OrderAdminDetail (the `customer*` fields are null)

**Errors:**
- `VALIDATION_ERROR` (400) — `details.customer` when a non-walk-in order has no customer

### Payment facts — /api/v1/orders/admin/<id>/payments/

**Use it when:** reversing a payment ("customer charged twice").

**Methods:**
- `POST /api/v1/orders/admin/<id>/payments/` (`orders.payment_record.create`)

**Send (create/update):**
- `reverses` — the payment being undone
- `note`

**Returns:** PaymentRecord

**Notes:**
- A reversal is negative, keeps the original's method, and all reversals of one payment total at most its amount.

**Errors:**
- `ORDERS_PAYMENT_REVERSAL_INVALID` (400) — a reversal rule is broken, or `reverses` is not a payment on this order

## 7. Flows

**Reverse a mistaken payment**
1. `GET /api/v1/orders/admin/by-number/MW-2026-000042/` → find the payment id in `payments`.
2. `POST /api/v1/orders/admin/<id>/payments/` with `{ amount: -<x>, method: <same>, reverses: <payment id>, note }`.
   - `ORDERS_PAYMENT_REVERSAL_INVALID` → the amount exceeds what is left, or the method differs.

**Counter sale without a customer**
1. `GET /api/v1/inventory/variants/?q=<sku>` (`inventory.variant.list`) → the line's variant.
2. `POST /api/v1/orders/admin/` with `{ channel: "walk_in", items, shipping_address }` → 201, no customer.

## 8. Gaps

- Sales reports (trading, top sellers, summary, per-product and per-customer figures) come in Phase 6.
