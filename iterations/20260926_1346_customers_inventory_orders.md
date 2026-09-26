# Session 20260926_1346 — customers, inventory, orders

Branch: `feature/order_reports_20260926_1346`
Scope: Phase 6 of the admin-portal request plan (items 2.1, 2.2, 2.3, 2.4 units, 2.5, 2.6, 4.5): seven staff sales reports.
- Revenue follows the owner's rule: line totals of orders not cancelled or returned, by Nepal-time placement day.
- Customers and inventory gained no endpoints, only documented inbound selector reads.

## Customers

## 1. Module

- Name: `customers`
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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- Product views are recorded for signed-in customers only, so the orders trading report's view count covers them only.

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

- None introduced. Product and brand sales now come from the orders report endpoints.

## Orders

## 1. Module

- Name: `orders`
- Base path: `/api/v1/orders/`
- Auth: unchanged. The reports need a staff (`is_staff`) Bearer token.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: not applied. No report is paginated.
- IDs: UUID strings.
- Times:
  - Report windows are the last `days` Nepal-time days, today included (`date_from`/`date_to`, `YYYY-MM-DD`, with BS twins).
  - `last_sold_at`/`last_order_at` are ISO 8601 UTC, with BS twins.
- List/search/filter/order params:
  - `days` 1–90 (default 14).
  - `limit` 1–50 (default 10; top sellers).
  - `product` 1–100 ids, repeated or comma-separated (product sales; required).

## 3. Models

- **ReportWindow** — `{ date_from, date_to, date_from_bs:json, date_to_bs:json, days }`
- **TradingReport** — ReportWindow plus `{ series:[{ date, date_bs:json, revenue, orders, units }], today:DayFigures, yesterday:DayFigures, by_channel:[{ channel:[enum], orders, revenue }] }`
  - **DayFigures** — `{ revenue, orders, units, average_order?, stock_at_risk?, product_views }`. `stock_at_risk` is null on `yesterday`.
- **TopSellersReport** — ReportWindow plus `{ rows:[{ variant, sku, product, product_name, units, revenue }] }`
- **OrdersSummary** — `{ orders_by_status:json, orders_by_payment_status:json, owed_total, owed_orders }`
- **ProductSalesReport** — ReportWindow plus `{ rows:[{ product, units, revenue }] }`
- **ProductStats** — `{ product, windows:[{ days, units, revenue }], last_sold_at?, last_sold_at_bs?:json }`
- **BrandSalesReport** — ReportWindow plus `{ rows:[{ brand, brand_name, units, revenue }] }`
- **CustomerStats** — `{ customer, order_count, total_spent, last_order_at?, last_order_at_bs?:json }`

## 4. Enums

- `by_channel[].channel`: online | phone | walk_in (always all three).

## 5. Dependency order

- Product stats needs an existing product. Customer stats needs an existing customer.

**Start here:** unchanged.

## 6. Endpoints

### Sales reports — /api/v1/orders/admin/reports/

**Use it when:** the Today board, the sales columns on the product and brand lists, a product's hero stats, and a customer record's spend.

**Methods:**
- `GET /api/v1/orders/admin/reports/trading/` (`orders.report.trading`)
- `GET /api/v1/orders/admin/reports/top-sellers/` (`orders.report.top_sellers`)
- `GET /api/v1/orders/admin/reports/summary/` (`orders.report.summary`)
- `GET /api/v1/orders/admin/reports/products/` (`orders.report.product_sales`)
- `GET /api/v1/orders/admin/reports/products/<id>/` (`orders.report.product_stats`)
- `GET /api/v1/orders/admin/reports/brands/` (`orders.report.brand_sales`)
- `GET /api/v1/orders/admin/reports/customers/<id>/` (`orders.report.customer_stats`)

**Send (create/update):** none

**Returns:** TradingReport | TopSellersReport | OrdersSummary | ProductSalesReport | ProductStats | BrandSalesReport | CustomerStats

**Notes:**
- Revenue excludes delivery fees and cancelled/returned orders.
- Units follow the same rule.
- Every figure is bucketed by the Nepal-time day of placement.

**Errors:**
- `VALIDATION_ERROR` (400) — `days`/`limit` out of range, or `product` missing, malformed or over 100
- `NOT_FOUND` (404) — unknown product or customer

## 7. Flows

**Today board**
1. `GET /api/v1/orders/admin/reports/summary/` → tiles.
2. `GET /api/v1/orders/admin/reports/trading/?days=14` → chart and today against yesterday.
3. `GET /api/v1/orders/admin/reports/top-sellers/?days=14&limit=5` → top sellers.
   - `VALIDATION_ERROR` → fix `days`/`limit`.

**Product list with sales**
1. `GET /api/v1/inventory/products/?page=1` → the page's product ids.
2. `GET /api/v1/orders/admin/reports/products/?days=14&product=<ids>` → join by `product`.

## 8. Gaps

- There is no history for `stock_at_risk`, so yesterday's value is null.
- Product views cover signed-in customers only.
- Revenue is recomputed on every read: a cancellation changes the historic days that order counted in.
