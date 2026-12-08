# Session 20260926_1806 — core, notifications, orders

Branch: `feature/order_lifecycle_emails_20260926_1806`
Scope: Phase 4 of the email and recovery track (ROADMAP.md §17). Customer email at each step of an order and for each payment or refund; date filters on "my orders"; an optional billing address at checkout.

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

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added, changed, or retired this session. The delivery log now also lists order emails (template `order_update`, category `transactional`, entity `order`).

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.

## Orders

## 1. Module

- Name: Orders
- Base path: `/api/v1/orders/`
- Auth: Bearer customer token on the customer surface; Bearer staff token on `admin/…`.

## 2. Conventions

- Response: `{ success, message, data, meta }`.
- Error: `{ success: false, error: { code, message, details }, meta }`.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: UUID.
- Times: ISO 8601 UTC with BS twins.
- List/search/filter/order params: "my orders" gains `date_from`, `date_to` (Nepal-time days, inclusive) and `fiscal_year`.
- The customer is emailed when an order is placed, confirmed, shipped, delivered, cancelled, when a return is requested, approved or declined, and for each payment or refund; only if their email is verified.

## 3. Models

**OrderDetail** — unchanged shape
- `billing_address` is now filled when checkout sent a different address-book entry; null still means "same as shipping".

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- A billing address needs a second entry in the customer's address book `(external module)`.

**Start here:** unchanged.

## 6. Endpoints

### Checkout — `/api/v1/orders/checkout/`

**Use it when:** the checkout screen's place-order action.
**Methods:**
- `POST /api/v1/orders/checkout/`
**Send (create/update):**
- adds optional `billing_address` (address-book id)
**Returns:** OrderDetail (unchanged)
**Notes:**
- Emails the customer an order confirmation.
**Errors:**
- `ORDERS_CHECKOUT_ADDRESS_INVALID` (400) — also for a billing address not in the caller's book (`details.billing_address`).

### My orders — `/api/v1/orders/mine/`

**Use it when:** the order history with a date-range picker.
**Methods:**
- `GET /api/v1/orders/mine/`
**Send (create/update):** none
**Returns:** list[OrderRow] (unchanged)
**Notes:**
- New params: `date_from`, `date_to`, `fiscal_year`.
**Errors:**
- `VALIDATION_ERROR` (400) — a bad date or fiscal year.

### Order changes that now email — cancel, request return, place, transition, payments

**Use it when:** as before.
**Methods:**
- `POST /api/v1/orders/mine/<id>/cancel/`
- `POST /api/v1/orders/mine/<id>/return/`
- `POST /api/v1/orders/admin/`
- `POST /api/v1/orders/admin/<id>/transition/`
- `POST /api/v1/orders/admin/<id>/payments/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Each customer-facing step emails the customer; moving to `processing` does not.
- A payment emails a receipt; a negative amount a refund notice.
**Errors:**
- none new.

## 7. Flows

**Check out with a billing address**
1. `POST /api/v1/orders/checkout/` `{ address, billing_address }` → OrderDetail with `billing_address` set.
   - `ORDERS_CHECKOUT_ADDRESS_INVALID` → pick addresses from the caller's own book.

**Find last month's orders**
1. `GET /api/v1/orders/mine/?date_from=2026-08-01&date_to=2026-08-31` → list[OrderRow].
   - `VALIDATION_ERROR` → fix the date.

## 8. Gaps

- Staff placements take no billing address.
- Order emails cannot be turned off per customer; staff get no order alerts.
