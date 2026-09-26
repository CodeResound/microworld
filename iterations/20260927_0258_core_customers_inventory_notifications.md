# Session 20260927_0258 — core, customers, inventory, notifications

Branch: `feature/storefront_stock_alerts_20260927_0258`
Scope: Phase 6 of the storefront-requests track (ROADMAP.md §18): back-in-stock alerts (storefront 6.7) — the alert endpoints, the `send_stock_alerts` job and its timer, and the email.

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none — a new transactional email template (`customer_back_in_stock`) is sent on the customers module's behalf.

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

**StockAlert** — `{ id, variant, product_name, product_slug, variant_suffix, notified_at?, created_at }`
- New. `notified_at` is null while the alert is pending.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- A `StockAlert` needs a signed-in customer with a verified email and an out-of-stock variant `(inventory module)`.

**Start here:** unchanged.

## 6. Endpoints

### Back-in-stock alerts — `/api/v1/customers/me/stock-alerts/`

**Use it when:** "Notify me" on an out-of-stock variant, and the account's list of alerts.
**Methods:**
- `GET /api/v1/customers/me/stock-alerts/`
- `POST /api/v1/customers/me/stock-alerts/`
- `DELETE /api/v1/customers/me/stock-alerts/<id>/`
**Send (create/update):**
- create: `variant`
**Returns:** list[StockAlert] | StockAlert (201) | message-only
**Notes:**
- One email per alert, within about 30 minutes of the restock; `notified_at` is then set.
- Account deletion deletes the alerts.
**Errors:**
- `CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED` (403) — verify the email first.
- `CUSTOMERS_STOCK_ALERT_VARIANT_UNAVAILABLE` (400) — the variant is off sale.
- `CUSTOMERS_STOCK_ALERT_IN_STOCK` (400) — it can be bought now.
- `CUSTOMERS_STOCK_ALERT_DUPLICATE` (400) — already waiting.
- `VALIDATION_ERROR` (400) — `variant` missing or malformed.
- `NOT_FOUND` (404) — unknown variant, or not the caller's alert.

## 7. Flows

**Back in stock**
1. `POST /api/v1/customers/me/stock-alerts/` with the out-of-stock variant → StockAlert.
   - `CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED` → offer the verification resend.
2. The variant is restocked → one email arrives; `GET /api/v1/customers/me/stock-alerts/` shows `notified_at`.

## 8. Gaps

- Alerts are not capped per customer, and are checked every 30 minutes rather than at the moment of restock.
