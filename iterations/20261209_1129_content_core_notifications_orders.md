# Session 20261209_1129 — content, core, notifications, orders

Branch: `chore/optional_smtp_fee_log_20261209_1129`
Scope: two owner decisions of 2026-12-09 (ROADMAP.md §21.2 Phase 8). SMTP becomes optional in staging and production: without `EMAIL_HOST`, email delivery is off and every message stays queued. A delivery-fee change no longer writes a row on the order timeline (ROADMAP.md §3.13 item 3). No new endpoints, no migrations. A flaky `content` test (blog cover file name) was fixed.

## Content


## 1. Module

- Name: Content
- Base path: `/api/v1/content/`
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

- None new.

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

- None new. `EMAIL_HOST` and `DEFAULT_FROM_EMAIL` are optional in production (`DEFAULT_FROM_EMAIL` required only with `EMAIL_HOST`); the CHANGELOG deferral is retired.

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

### Delivery log — /api/v1/notifications/admin/emails/

**Use it when:** the staff delivery log and the superadmin test email on a deployment with no SMTP relay.

**Methods:**

- unchanged this session

**Send (create/update):** none

**Returns:** unchanged

**Notes:**

- With no SMTP relay configured, every message, the test email included, stays `queued` with no attempts; it is sent once a relay is configured.

**Errors:** none

## 7. Flows

No flows changed this session.

## 8. Gaps

- The API does not say whether email delivery is configured; a client sees only messages that stay `queued`.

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

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Order timeline — /api/v1/orders/mine/<id>/ and /api/v1/orders/admin/<id>/

**Use it when:** showing an order's tracking timeline after staff change the delivery fee.

**Methods:**

- unchanged this session

**Send (create/update):** none

**Returns:** unchanged

**Notes:**

- `timeline` rows are status changes only: a delivery-fee change writes no row (it used to write one whose `from_status` equalled `to_status`). Read `delivery_fee` and `grand_total` on the order; the shopper is emailed.

**Errors:** none

## 7. Flows

**Fee change seen by the shopper**

1. Staff `PATCH /api/v1/orders/admin/<id>/` with `delivery_fee` while the order is `pending` or `confirmed`.
2. The order's `delivery_fee` and `grand_total` change; no timeline row is added.
3. The shopper is emailed the new totals when the amount actually changed.
   - Order already `processing` or later: `ORDERS_ORDER_FEE_LOCKED` (400).

## 8. Gaps

- None new.
