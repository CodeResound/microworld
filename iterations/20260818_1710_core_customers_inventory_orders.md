# Session 20260818_1710 — core, customers, inventory, orders

Branch `build_orders_app_20260818_1634` (from the session-branch chain tip, §34 exception). The `orders` app built new, contract-first; `core` and `customers` received §19.5 consumer-review documentation corrections; `inventory` documentation-only changes.

## Core

## 1. Module
- Name: core — no endpoint changes this session
- Base path: `/api/v1/`

## 2. Conventions
- Corrections from the §19.5 review of the customers contract (`core/docs/INTEGRATION.md` 1.4.0): the stale "customer accounts do not exist" box replaced with the two-issuer rule; `AUTHENTICATION_FAILED` (401) added to the global code list; message strings declared non-contractual; the customers lockout 429 documented as carrying no `Retry-After` (only true throttle trips do). 1.5.0 adds `orders` to the inventory and dependency graph.

## 3. Models
- No changes.

## 4. Enums
- No changes.

## 5. Dependency order
- Unchanged.

## 6. Endpoints
- No core endpoint changes. Registry artifacts regenerated (110 → 125 registered endpoints after orders).

## 7. Flows
- No changes.

## 8. Gaps
- Unchanged beyond the corrections in §2.

## Customers

## 1. Module
- Name: customers — no endpoint changes this session
- Base path: `/api/v1/customers/`

## 2. Conventions
- `INTEGRATION.md` 1.0.1 (§19.5 review fixes): session lifetimes (7-day absolute / 12-hour idle; access 15 min, 24 h dev) and the 5-device ceiling stated; lockout semantics (per-account, no `Retry-After`) stated; password validator set listed; refresh single-flight guidance; `meta.rating.count` declared the aggregate's own count.

## 3. Models
- No model changes. `DATA_CONTRACT.md` records the inbound orders references (`Order.customer` PROTECT, `Cart.customer` OneToOne) and that orders writes `order_placed` `ActivityEvent` rows.

## 4. Enums
- No changes (`order_placed` was already reserved; it is now actually emitted).

## 5. Dependency order
- Unchanged.

## 6. Endpoints
- No endpoints added, changed, or retired this session.

## 7. Flows
- The account screens gain real order data: checkout uses the address book; the activity timeline now receives `order_placed` events (cross-app: orders).

## 8. Gaps
- Three residuals added to `INTEGRATION.md` §9: no account-deletion/data-erasure path; published reviews of archived products remain listed; approval-time moderation notes surface nowhere.

## Inventory

## 1. Module
- Name: inventory — no endpoint changes this session

## 2. Conventions
- Unchanged.

## 3. Models
- No model changes. `DATA_CONTRACT.md` updated: `orders.OrderItem` PROTECT / `orders.CartItem` CASCADE references are now live, and the orders app is recorded as the sole writer of `sale`/`cancellation_return` stock-ledger rows.

## 4. Enums
- No changes.

## 5. Dependency order
- Unchanged.

## 6. Endpoints
- No endpoints added, changed, or retired this session.

## 7. Flows
- No changes.

## 8. Gaps
- A variant referenced by any order line can no longer be hard-deleted (PROTECT) — deactivation is the only retirement path once sold.

## Orders

## 1. Module
- Name: orders (new this session)
- Base path: `/api/v1/orders/`
- Auth: customer surface (`cart/`, `checkout/`, `mine/`) via the customer Bearer JWT, ownership-scoped; staff fulfilment (`admin/`) via Bearer + `is_staff`

## 2. Conventions
- Response/error/pagination: project standard
- Domain error statuses: `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` and `ORDERS_CHECKOUT_PRICE_CHANGED` → 409; every other `ORDERS_*` code → 400; missing/foreign records → generic `NOT_FOUND` (404)
- Paginated: `mine/` and `admin/` lists; the cart is a single `{ items, total }` object
- User-facing dates carry BS twins (§39.4): `placed_at_bs`, `delivered_at_bs`, timeline `created_at_bs` — each `{ year, month, day, month_name, display }`
- Prices are VAT-inclusive; `vat_amount` is the extracted 13/113 share (informational); `grand_total = subtotal + delivery_fee`

## 3. Models
- **CartItem** — `{ id, variant, product_name, product_slug, sku, variant_suffix, unit_price, quantity, line_total, is_available }` (live values, nothing locked)
- Cart response — `{ items: [CartItem], total }`
- **OrderRow** — `{ id, order_number, status [enum], payment_status [enum], grand_total, item_count, placed_at, placed_at_bs:json }`
- **OrderDetail** — OrderRow plus `{ channel [enum], shipping_address:json, billing_address?:json, subtotal, vat_amount, delivery_fee, customer_note, delivered_at?, delivered_at_bs?:json, items:[OrderItem], timeline:[StatusLog], amount_paid }` (never `staff_note`/`payments`)
- **OrderItem** — `{ id, variant, product_name, variant_suffix, sku, unit_price, quantity, line_total }` (placement snapshots)
- **StatusLog** — `{ from_status, to_status, actor_type [enum], actor_label, note, created_at, created_at_bs:json }`
- **OrderAdminRow** — OrderRow plus `{ customer, customer_email, customer_name, channel }`
- **OrderAdminDetail** — OrderDetail plus `{ customer, customer_email, customer_name, staff_note, placed_by_username?, payments:[PaymentRecord] }`
- **PaymentRecord** — `{ id, amount, method [enum], reference, recorded_by_username?, created_at }`

## 4. Enums
- `Order.status: pending | confirmed | processing | shipped | delivered | cancelled | return_requested | returned`
- `Order.payment_status: unpaid | partial | paid | refunded` (derived, never client-set)
- `Order.channel: online | phone | walk_in`
- `PaymentRecord.method: cash | bank_transfer | cod | other`
- `StatusLog.actor_type: customer | staff | system`

## 5. Dependency order
- Cart items need an orderable inventory variant; checkout needs ≥ 1 cart item and an own address (customers app)
- **Start here:** `POST /api/v1/orders/cart/items/`

## 6. Endpoints
All 15 endpoints are new; full contract in `orders/docs/INTEGRATION.md` §7. Summary blocks:

### Cart — `/api/v1/orders/cart/`
**Use it when:** the cart screen and add-to-cart buttons.
**Methods:**
- `GET cart/` (the `{items, total}` object, live prices + `is_available`)
- `POST cart/items/` (variant + quantity 1–20; re-adding sets the quantity)
- `PATCH` + `DELETE cart/items/<id>/`
**Returns:** CartItem | the cart object
**Errors:**
- `ORDERS_CART_ITEM_UNAVAILABLE` (400)
- `ORDERS_CART_QUANTITY_INVALID` (400)

### Checkout — `POST /api/v1/orders/checkout/`
**Use it when:** the place-order button.
**Send (create/update):** `address` (own address id), `customer_note?`, `expected_total?` (price-drift guard)
**Returns:** OrderDetail (201)
**Notes:**
- one transaction: order number allocated (`MW-<year>-<seq>`), prices/address snapshotted, stock consumed per line (oversell aborts everything), cart cleared, `order_placed` activity logged
**Errors:**
- `ORDERS_CART_EMPTY` (400)
- `ORDERS_CHECKOUT_ADDRESS_INVALID` (400)
- `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (409, `details.sku`)
- `ORDERS_CHECKOUT_PRICE_CHANGED` (409, `details.current_total`)

### My orders — `/api/v1/orders/mine/`
**Use it when:** order history and the tracking screen.
**Methods:**
- `GET mine/` (paginated) and `GET mine/<id>/` (timeline, items, `amount_paid`)
- `POST mine/<id>/cancel/` (while pending/confirmed; restores stock)
- `POST mine/<id>/return/` (while delivered → `return_requested`)
**Returns:** OrderRow | OrderDetail
**Errors:**
- `ORDERS_ORDER_TRANSITION_INVALID` (400) — not in the whitelist from the current status
- `ORDERS_ORDER_TRANSITION_FORBIDDEN` (400) — the edge exists but is staff-only (e.g. cancelling once processing)

### Fulfilment — `/api/v1/orders/admin/…`
**Use it when:** the staff order queue and order workspace.
**Methods:**
- `GET admin/` (paginated; `?status=`, `?payment_status=`, `?q=` order number / customer)
- `POST admin/` (staff-placed phone/walk-in order: customer, items, inline shipping address)
- `GET admin/<id>/` and `PATCH admin/<id>/` (delivery fee while pending/confirmed; recomputes total)
- `POST admin/<id>/transition/` (`to_status` + note; whitelist-enforced; cancelled/returned restore stock)
- `POST admin/<id>/payments/` (amount ≠ 0, negative = refund; `payment_status` re-derives)
**Returns:** OrderAdminRow | OrderAdminDetail | PaymentRecord
**Notes:**
- every staff action writes the customer-visible timeline and a central audit event
**Errors:**
- `ORDERS_ORDER_FEE_LOCKED` (400)
- `ORDERS_PAYMENT_AMOUNT_INVALID` (400)
- `ORDERS_PLACE_ITEMS_INVALID` (400)
- transition codes as above

## 7. Flows
- **Cart → order:** add items → review cart (live prices) → checkout with address + `expected_total` → confirmation with order number; failure branches: out of stock (409 names the SKU), price drift (409 carries the current total for re-confirm), empty cart.
- **Fulfil:** queue tab `pending` → set delivery fee → confirm → processing → shipped → delivered; each step one transition call with an optional note.
- **Cancel/return:** customer cancels while pending/confirmed (stock restored) or requests a return once delivered; staff completes `returned` and records the refund fact (negative payment) → `payment_status: refunded`.
- **Track:** my orders → detail → the timeline is the status log verbatim, BS dates included.

## 8. Gaps
- No payment gateway, no invoice PDF, no per-item returns (whole order only), no auto-cancel of stale unpaid orders, no delivery-fee zones (staff-entered flat amount), no guest checkout.
- Order lists have no `?fiscal_year=` filter yet (§39.4) — planned alongside dashboards.
