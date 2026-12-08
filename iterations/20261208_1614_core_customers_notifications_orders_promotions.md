# Session 20261208_1614 — core, customers, notifications, orders, promotions

Branch: `feature/promotions_coupons_20261208_1614`
Scope: Phase 2 of promotions and content (ROADMAP.md §20): coupons (storefront request PRO-2). Staff create coupon codes in the promotions module, and shoppers apply them to the orders cart. A coupon takes money off the lines not on a deal. Checkout records each use, a cancellation gives it back, and revenue is reported net of coupons.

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
- Times: the promotions module reads offset-less coupon windows as Nepal time, as it already did for campaign windows.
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

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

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

## Orders

## 1. Module

- Name: Orders
- Base path: `/api/v1/orders/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: the cart coupon endpoint also returns the promotions module's `PROMOTIONS_COUPON_*` codes, all 400, with `details.code` (and `details.amount_needed` on `PROMOTIONS_COUPON_MIN_SPEND`) as one-item lists of strings.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

- **Cart** — gains `coupon?:json`, `discount`, `payable_total`. `coupon` is `{ code, is_applicable, reason?, message?, amount_needed? }` or null; `payable_total = orderable_total − discount`.
- **OrderDetail** — gains `coupon_code` (`""` when none), `discount_amount`.
  - `grand_total = subtotal − discount_amount + delivery_fee`; `vat_amount` is taken from `subtotal − discount_amount`.
- **OrderItem** — gains `discount_amount` (the line's share of the order's discount; `"0.00"` on a deal line).
- **TradingReport** — each `series` entry and **DayFigures** gain `discount`; `revenue` is net of coupon discounts in every report.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- A cart coupon needs a non-empty cart and a published coupon code (external module: promotions).

**Start here:** unchanged.

## 6. Endpoints

### Cart coupon — `/api/v1/orders/cart/coupon/`

**Use it when:** the coupon-code field on the cart or checkout screen.
**Methods:**
- `POST /api/v1/orders/cart/coupon/`
- `DELETE /api/v1/orders/cart/coupon/`
**Send (create/update):**
- apply: `code` (≤ 40, any letter case)
**Returns:** Cart
**Notes:**
- One code per cart; applying another replaces it. Nothing is spent until checkout.
- A coupon takes nothing off a deal-priced line.
- The code stays on the cart and is re-checked on every cart read; `coupon.is_applicable` false means it does not apply now.
**Errors:**
- `ORDERS_CART_EMPTY` (400) — apply on an empty cart.
- `PROMOTIONS_COUPON_UNKNOWN` (400) — no published coupon has this code.
- `PROMOTIONS_COUPON_NOT_STARTED` (400) — the coupon has not started.
- `PROMOTIONS_COUPON_EXPIRED` (400) — the coupon has ended.
- `PROMOTIONS_COUPON_EXHAUSTED` (400) — its total uses ran out.
- `PROMOTIONS_COUPON_ALREADY_USED` (400) — this customer's uses ran out.
- `PROMOTIONS_COUPON_NOTHING_ELIGIBLE` (400) — every orderable line is on a deal.
- `PROMOTIONS_COUPON_MIN_SPEND` (400) — below the minimum spend; `error.details.amount_needed` is how much more.
- `VALIDATION_ERROR` (400) — `code` missing, blank or too long.

### Cart and checkout — `/api/v1/orders/cart/`, `/api/v1/orders/checkout/`

**Use it when:** showing the discount and placing an order with a coupon.
**Methods:**
- `GET /api/v1/orders/cart/`
- `POST /api/v1/orders/checkout/`
**Send (create/update):**
- checkout: `expected_total` is now the cart's `payable_total` (equal to `total` without a coupon).
**Returns:** Cart | OrderDetail
**Notes:**
- Checkout with an applicable coupon records `coupon_code`, `discount_amount` and each line's share, spends one use, and clears the code from the cart. A code that no longer applies is ignored and stays on the cart.
**Errors:**
- `ORDERS_CHECKOUT_PRICE_CHANGED` (409) — unchanged code; now also raised when the coupon stopped applying after the cart was read.
- `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (409) — unchanged code; a line the cart shows as `insufficient_stock` is now refused with it before the total is compared.

### Cancel and transition — `/api/v1/orders/mine/<id>/cancel/`, `/api/v1/orders/admin/<id>/transition/`

**Use it when:** cancelling an order placed with a coupon.
**Methods:**
- `POST /api/v1/orders/mine/<id>/cancel/`
- `POST /api/v1/orders/admin/<id>/transition/`
**Send (create/update):** unchanged.
**Returns:** OrderDetail | OrderAdminDetail
**Notes:**
- Cancelling gives the coupon use back, so the code can be used again. A returned order keeps it.
**Errors:**
- none new.

### Delivery fee — `/api/v1/orders/admin/<id>/`

**Use it when:** setting the fee on an order placed with a coupon.
**Methods:**
- `PATCH /api/v1/orders/admin/<id>/`
**Send (create/update):** unchanged.
**Returns:** OrderAdminDetail
**Notes:**
- `grand_total` is recomputed as `subtotal − discount_amount + delivery_fee`.
**Errors:**
- none new.

### Sales reports — `/api/v1/orders/admin/reports/`

**Use it when:** the Today board and the sales columns, now net of coupons.
**Methods:**
- `GET /api/v1/orders/admin/reports/trading/`
- `GET /api/v1/orders/admin/reports/top-sellers/`
- `GET /api/v1/orders/admin/reports/products/`
- `GET /api/v1/orders/admin/reports/products/<product_id>/`
- `GET /api/v1/orders/admin/reports/brands/`
- `GET /api/v1/orders/admin/reports/customers/<customer_id>/`
**Send (create/update):** none
**Returns:** TradingReport | TopSellersReport | ProductSalesReport | ProductStats | BrandSalesReport | CustomerStats
**Notes:**
- Revenue is `line_total − discount_amount`; the trading report also shows `discount`.
**Errors:**
- none new.

## 7. Flows

**Build a cart and place the order**
1. `GET /api/v1/orders/cart/` → lines and `payable_total`.
2. `POST /api/v1/orders/cart/coupon/` `{ code }` → Cart with `discount` and the new `payable_total`.
   - `PROMOTIONS_COUPON_MIN_SPEND` → show `error.message`; `error.details.amount_needed`.
   - Other `PROMOTIONS_COUPON_*` → show `error.message` under the field.
3. `POST /api/v1/orders/checkout/` `{ address, expected_total: <payable_total> }` → 201 OrderDetail with `coupon_code` and `discount_amount`.
   - `ORDERS_CHECKOUT_PRICE_CHANGED` (409) → the coupon or a price changed; re-read the cart and re-confirm.

**Cancel an order**
1. `POST /api/v1/orders/mine/<id>/cancel/` → `cancelled`; the coupon use is given back.

## 8. Gaps

- Staff placement takes no coupon; a phone or walk-in order is placed without one.
- The cart shows only the total `discount`; each line's share appears on the order after checkout.
- An order names its coupon by `coupon_code` only, no coupon id.
- The cart coupon endpoint has no throttle of its own (project default, 1000/hour per customer).

## Promotions

## 1. Module

- Name: Promotions
- Base path: `/api/v1/promotions/`
- Auth: unchanged this session; the coupon endpoints are under `admin/…` and need a staff token (`is_staff`).

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: the staff coupon list and a coupon's redemptions also paginate — `?page=`, `?page_size=` (default 20, max 100); `data` is a bare array.
- IDs: coupons and redemptions are UUID strings; a coupon also has a `code` in the campaign code format, in a separate set, stored upper-case.
- Times: a coupon's `starts_at` / `ends_at` are read as Nepal time without an offset; either may be null; no 90-day limit.
- List/search/filter/order params: staff coupon list — `?state=`, `?q=`; newest created first. Redemptions newest first.

## 3. Models

- **CouponAdmin** — `{ id, code, description, kind:[enum], value, max_discount?, min_spend?, starts_at?, starts_at_bs?:json, ends_at?, ends_at_bs?:json, usage_limit?, per_customer_limit, is_published, first_published_at?, state:[enum], net_uses, discount_given, created_at, updated_at }`
  - `max_discount` only on a `percent` coupon. The code is frozen once `first_published_at` is set.
- **CouponRedemption** — `{ id, kind:[enum], customer, customer_email, order, order_number, amount, created_at }`
- **Coupon on a cart** — `{ code, is_applicable, reason?, message?, amount_needed? }` (shown by the orders module's Cart)

## 4. Enums

- `CouponAdmin.state: draft | scheduled | active | ended`
- `CouponAdmin.kind: percent | fixed`
- `CouponRedemption.kind: redemption | reversal`

## 5. Dependency order

- `CouponRedemption` needs `Coupon` and an order placed with it (external module: orders).

**Start here:** `POST /api/v1/promotions/admin/coupons/`

## 6. Endpoints

### Coupons — `/api/v1/promotions/admin/coupons/`

**Use it when:** the admin coupons list, create and edit forms, and the publish switch.
**Methods:**
- `GET /api/v1/promotions/admin/coupons/`
- `POST /api/v1/promotions/admin/coupons/`
- `GET /api/v1/promotions/admin/coupons/<id>/`
- `PATCH /api/v1/promotions/admin/coupons/<id>/`
- `DELETE /api/v1/promotions/admin/coupons/<id>/`
**Send (create/update):**
- create: `code`, `kind`, `value` (required); `max_discount`, `min_spend`, `starts_at`, `ends_at`, `usage_limit`, `per_customer_limit` (default 1), `description`, `is_published` (default `false`)
- update: any subset of the same fields
**Returns:** CouponAdmin | list[CouponAdmin]
**Notes:**
- A published coupon can be applied to carts at once; changes reach carts on their next read.
- Delete only a coupon that was never used.
**Errors:**
- `PROMOTIONS_COUPON_VALUE_INVALID` (400) — a bad value, cap or minimum spend; `error.details` names the field.
- `PROMOTIONS_COUPON_WINDOW_INVALID` (400) — `ends_at` not after `starts_at`.
- `PROMOTIONS_COUPON_CODE_TAKEN` (409) — another coupon has this code.
- `PROMOTIONS_COUPON_CODE_LOCKED` (409) — a code change after publishing.
- `PROMOTIONS_COUPON_DELETE_BLOCKED` (409) — the coupon has been used.
- `VALIDATION_ERROR` (400) — missing or malformed fields.
- `NOT_FOUND` (404) — no such coupon.

### Coupon redemptions — `/api/v1/promotions/admin/coupons/<id>/redemptions/`

**Use it when:** the coupon's redemptions tab.
**Methods:**
- `GET /api/v1/promotions/admin/coupons/<id>/redemptions/`
**Send (create/update):** none
**Returns:** list[CouponRedemption]
**Notes:**
- One `redemption` row per order placed with the coupon and one `reversal` row per cancelled one; a returned order keeps its redemption.
**Errors:**
- `NOT_FOUND` (404) — no such coupon.

## 7. Flows

**Run a coupon**
1. `POST /api/v1/promotions/admin/coupons/` `{ code, kind, value, … , is_published: true }` → CouponAdmin.
   - `PROMOTIONS_COUPON_VALUE_INVALID` → fix the named field.
   - `PROMOTIONS_COUPON_CODE_TAKEN` → choose another code.
2. `GET /api/v1/promotions/admin/coupons/<id>/redemptions/` → who used it and on which order.
3. `PATCH /api/v1/promotions/admin/coupons/<id>/` `{ is_published: false }` → stops it; carts holding it show it as `PROMOTIONS_COUPON_UNKNOWN`.

**Use a coupon at checkout**
1. `POST /api/v1/orders/cart/coupon/` `{ code }` → Cart with `discount` (orders module).
2. `POST /api/v1/orders/checkout/` `{ address, expected_total: <payable_total> }` → the order records the coupon; one use is written.

## 8. Gaps

- One coupon per cart; codes do not stack.
- Coupons are online-only; staff-placed orders take none.
- No bulk single-use codes, free-shipping coupons, or category and brand restrictions.
- Shoppers cannot read a coupon's terms; a not-started coupon's start date is only in the refusal `message`.
- The ledger's `discount_given` keeps returned orders' discounts, so it does not equal the orders report's `discount`.
