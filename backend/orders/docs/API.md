# API Documentation — Orders

**Owner app:** `orders`
**Version:** 2.1.0
**Status:** Active
**Created:** 2026-08-18
**Base prefix:** `/api/v1/orders/`
**Auth:** Two authenticated surfaces and one public endpoint. (0) **Public** (`/public/bestsellers/`, §6): no auth; `authentication_classes = []`, so a sent token is ignored. (1) **Customer cart/checkout/tracking** (`/cart/…`, `/checkout/`, `/mine/…`): Bearer customer access token via the customers app's `CustomerJWTAuthentication` — every query is ownership-scoped, so another customer's order or cart item is a 404, never a 403. (2) **Staff fulfilment** (`/admin/…`): Bearer staff access token AND `is_staff` — interim access pattern (`CLAUDE.md` §9). The two token kinds are disjoint: a staff token is rejected on the customer surface (wrong `token_kind`) and a customer token is rejected on the staff surface.
**Throttle:** Project defaults (`AnonRateThrottle` 100/hour, `UserRateThrottle` 1000/hour) everywhere except checkout, which carries a scoped `orders_checkout` throttle at **20/minute** (§2.1) — it is the one customer endpoint that consumes stock — and the public bestsellers (§6.1), which carry the storefront's `storefront_read` scope (**120/minute/IP**, shared with inventory's storefront reads).
**Access level:** Mixed — customer-owned shopping surface, staff-only fulfilment surface, and one public endpoint (§6.1).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial API docs for the orders rebuild — 15 endpoints: cart, checkout with stock/price guards, my-orders tracking with cancel/return, staff fulfilment queue with the status machine, delivery fee, staff placement, and payment facts |
| 1.1.0 | 2026-08-18 | AI (Claude Opus 5) | Checkout: the cart is now row-locked for the whole placement, so a duplicate submission returns `ORDERS_CART_EMPTY` instead of placing a second order; new scoped `orders_checkout` throttle (20/minute) makes 429 reachable on this endpoint |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | Trading report (`orders.report.trading` 1.1.0, ROADMAP.md §17 Phase 6): yesterday's `stock_at_risk` from inventory's daily snapshot; `product_views` from inventory's anonymous daily counter instead of customer activity |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | Order lifecycle email (`orders/mail.py`, ROADMAP.md §17 Phase 4) from §2.1, §3.3, §3.4, §4.2, §4.5, §4.6; §2.1 optional `billing_address`; §3.1 date filters |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | §2.1 checkout refuses an unverified email (`ORDERS_CHECKOUT_EMAIL_UNVERIFIED`, 403); `selectors.open_order_numbers_for_customer` backs the customers deletion guard (ROADMAP.md §17 Phase 3) |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | §5 Sales reports: seven staff read endpoints under `admin/reports/` (trading, top sellers, summary, product sales, product stats, brand sales, customer stats), with the owner's revenue rule |
| 1.3.1 | 2026-09-26 | AI (Claude Opus 5.5) | Order-number year is taken in Nepal time; the report and queue date windows are index-backed (`idx_order_created`) |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | Admin order console (admin-portal requests):
| 1.7.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1 (storefront 0.6, 5.8): an empty cart's `total` is `"0.00"`; the customer's order timeline shows `"Store"` as the `actor_label` of staff rows instead of the staff username (`CustomerStatusLogSerializer`); the staff detail is unchanged |
| 1.8.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 4: §1.1 cart lines gain `category_slug`, `primary_image`, `unavailable_reason`, `available_quantity` (only when short), and the cart gains `orderable_total`; §1.2 `mode: increment`; new §1.5 clear cart; §3.1 `?status=`; order items gain `product_slug` and `primary_image` (live); new §3.5 reorder; §4.4 and "Order email": a changed delivery fee emails the customer |
| 1.9.0 | 2026-09-27 | AI (Claude Opus 5.5) | Audit fixes and owner decisions (`DEBUG_HISTORY.md` 2026-09-27): §2.1 `expected_total` is **required** (missing → `VALIDATION_ERROR`); §3.4 a customer return only within 7 days of delivery (`ORDERS_RETURN_WINDOW_CLOSED`); §4.6 an unlinked refund cannot exceed the net paid and a cancelled/returned order takes no positive payment (`ORDERS_PAYMENT_AMOUNT_INVALID`); §4.2 a blocked or deleted customer cannot be ordered for (`ORDERS_PLACE_CUSTOMER_INACTIVE`); orderability follows the storefront rule (inactive brand/category/department → `unpublished` / `ORDERS_CART_ITEM_UNAVAILABLE`); checkout removes only the lines it ordered and cart writes wait for a running checkout (§1.2, §1.3 — a vanished line is `NOT_FOUND`, no longer a 500); query-string validation moved into serializers (the `VALIDATION_ERROR` message text changed, `details` unchanged); §4.1/§5.3 new indexes (migration `0004`) and a set-based owed total |
| 1.10.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §19 Phase 2 (storefront ORD-5, INV-7): §3.6 customer order detail by number; §6.1 public bestsellers (the app's first public endpoint, `storefront_read`, cached 60 s, cards only). Header auth, throttle and access level updated |
| 1.11.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 1 (deals, storefront PRO-1): § Money "Deal prices"; §1.1 a cart line's `unit_price` is the price charged (the live deal price while one applies) and gains `regular_price` and `deal`; §2.1 and §4.2 charge the live deal price and the drift guard covers a deal starting or ending; §3.2/§4.3 OrderItem gains `regular_unit_price`, `campaign_name`, `campaign_code` (migration `0005`). Registry revisions: cart.read 1.3.0, cart_item.create 1.3.0, cart_item.update 1.2.0, order.checkout 2.1.0, order.place 1.4.0 and the order reads |
| 1.12.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 2 (coupons, storefront PRO-2): new §1.6 apply/remove a coupon (`orders.cart.apply_coupon`, `orders.cart.remove_coupon`); §1.1 the cart gains `coupon`, `discount`, `payable_total`; §2.1 `expected_total` is the cart's `payable_total`, the coupon is charged and its use recorded under the coupon's row lock; § Money: `discount_amount`, VAT after the discount, `grand_total = subtotal − discount_amount + delivery_fee`; §3.3/§4.5 cancelling gives the use back; §4.4 fee formula; §5 revenue net of coupons and a `discount` figure (migration `0006`) |
| 1.8.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fix, no contract change: the `cancelled`/`returned` restock now visits lines in the same ascending variant-id order as placement, so a cancel and a concurrent checkout over the same variants no longer deadlock (a 500 on PostgreSQL) |
- §4.1 queue filters (`variant`, `product`, `date_from`/`date_to`, `fiscal_year`) and row money/delivery fields
- §4.2 walk-in placement without a customer (migration `0002`)
- §4.3 `customer_phone`, and `product` on items
- §4.6 linked reversals (`reverses`, `note`) with their rules
- new §4.7 lookup by order number and §4.8 staff note
- two error codes |
| 1.1.1 | 2026-09-26 | AI (Claude Opus 5.5) | Docs caught up with code (no behavior change): `closed_at`/`closed_at_bs` listed on OrderDetail and in the BS-twins note; the staff-only `return_requested → delivered` (return rejected) edge added to the status-machine table |
| 1.13.0 | 2026-12-08 | AI (Claude Opus 5.5) | Return window is 3 days, not 7 (owner decision 2026-12-08, ROADMAP.md §21): §2 machine table, §4.4 errors and business rules, the error-code table. No shape change |
| 1.13.1 | 2026-12-08 | AI (Claude Opus 5.5) | §2.1 placement locks the variants before allocating the order number (ROADMAP.md §3.5, `DEBUG_HISTORY.md` 2026-12-08). No contract change |
| 1.14.0 | 2026-12-09 | AI (Claude Opus 5.5) | §4.4 a delivery-fee change writes no timeline row; its audit event carries the old and new fee and the note; the fee email is keyed on the order's `updated_at` (owner decision, ROADMAP.md §3.13 item 3). No shape change |
| 2.0.0 | 2026-12-09 | AI (Claude Opus 5.5) | **Breaking** (§29, a changed error code): §4.5 `to_status` is a choice list; an unknown value answers `VALIDATION_ERROR` (`details.to_status`), not `ORDERS_ORDER_TRANSITION_INVALID` (ROADMAP.md §3.13 item 4). Registry: `orders.order.transition` 2.0.0, `orders.order.set_fee` 1.4.0 (records the 1.14.0 timeline change) |
| 2.0.1 | 2026-12-11 | AI (Claude Opus 5.5) | No HTTP contract change. Query access patterns: list rows count their lines with a subquery (§3.1, §4.1); write endpoints check the order with an id-only lookup; §3.5 reorder is set-based; §5.1 today/yesterday reuse the series rows inside the window |
| 2.1.0 | 2026-12-12 | AI (Claude Opus 5.5) | §4.5 withdraws the unreleased 2.0.0 change (owner decision, ROADMAP.md §3.13 item 4): an unknown `to_status` answers `ORDERS_ORDER_TRANSITION_INVALID` again, as in v0.4.0, so no released contract changes. Registry: `orders.order.transition` 2.1.0 |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "...", "data": { ... }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "ERROR_CODE", "message": "...", "details": {} }, "meta": {} }
```

**Paginated success** (`data` is a bare array; only §3.1 "My orders" and §4.1 the admin queue paginate — every other endpoint returns a single object):
```json
{ "success": true, "message": "", "data": [ ... ], "meta": { "count": 100, "page": 1, "page_size": 20, "next": "…", "previous": null } }
```

**AI debugging notes (app-wide):**
- All business logic lives in `services.py`; views only translate. Domain errors (`OrdersError` subclasses — `CartError`, `CheckoutError`, `TransitionError` in `orders/exceptions.py`) map onto the envelope in `views._domain_error`: `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` and `ORDERS_CHECKOUT_PRICE_CHANGED` → HTTP **409**, `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` → **403**, every other `ORDERS_*` code → **400**.
- **Account deletion guard.** `apps.OrdersConfig.ready` registers `selectors.open_order_numbers_for_customer` with `customers.services.register_deletion_guard`. It lists the customer's orders that block deletion: any non-terminal status; `delivered` with a non-zero `balance_due`; `cancelled`/`returned` still holding a non-zero net `amount_paid` (a refund due). One query (the `_with_amount_paid` annotation). Serializer failures surface as the generic `VALIDATION_ERROR` (400) with per-field messages in `error.details`.
- Missing records surface as the core generic `NOT_FOUND` (404). On the customer surface this includes records that exist but belong to a **different** customer — `selectors.get_own_order` and `selectors.get_cart_item` filter on the authenticated customer first, so "not mine" and "does not exist" are deliberately indistinguishable.
- Placement (checkout §2.1 and staff placement §4.2) runs as **one transaction**: order-number allocation, snapshots, stock consumption, order + items + opening log row, activity event. Any failure — including a single out-of-stock line — rolls back the whole placement; no partial orders exist.
- Stock never moves through this app's own code: placement calls `inventory.services.consume_stock_for_sale` per line and the `cancelled`/`returned` transitions call `restore_stock` — one inventory `StockMovement` ledger row per line, with the **order number** as `order_reference`. To trace an order in the stock ledger, search inventory movements by the order number.
- Customer self-service placements log an `order_placed` activity event through `customers.services.log_activity` (staff placements do too — the event belongs to the customer). Staff actions (place, transition, fee, payment) additionally emit one central audit event via the audit app's `record_event`.
- Customer-surface auth failures behave exactly as documented in `customers/docs/API.md`: `AUTHENTICATION_REQUIRED` (401 — no token), `AUTHENTICATION_FAILED` (401 — bad/expired token, revoked session, wrong token kind, blocked account), and staff-surface failures add `PERMISSION_DENIED` (403 — authenticated but not `is_staff`).
- **Orderability** is one rule, `services.unorderable_reason`, used by cart add (§1.2), the cart line's `unavailable_reason` (§1.1), reorder (§3.5), checkout (§2.1) and staff placement (§4.2): the variant is active **and** its product is on the storefront by inventory's own rule (`inventory.selectors.publicly_visible_q` — published, under an active brand, category and department). Cart and order-line selectors annotate `product_on_sale` with that rule, so it costs no query per line; add and staff placement ask `inventory.selectors.is_product_publicly_visible`.
- **Write endpoints** (§3.3 cancel, §3.4 return, §3.5 reorder, §4.4 delivery fee, §4.5 transition, §4.6 payment, §4.8 staff note) find the order with an id-only lookup (`selectors.get_own_order_ref`, ownership-scoped, or `selectors.get_order_ref_admin`) for the 404. The service re-reads the row under its own lock; only the response reads the detail graph.
- **Query strings** are validated by serializers (`MyOrdersQuerySerializer`, `AdminOrderQuerySerializer`, `ReportDaysQuerySerializer`, `TopSellersQuerySerializer`, `ProductSalesQuerySerializer`), which report every bad parameter at once under its own key in `details`, date-window keys included (`core.querying.parse_date_window`).
- User-entered text (`customer_note`, transition/fee `note`, payment `reference`, staff-entered address fields) is Unicode-normalized on write (§39.2) in the serializers' `validate_<field>()` hooks. The `reason` body field on §3.3/§3.4 goes through `ReasonSerializer` on the same terms.

---

## The order model (applies to §2–§4)

### Status machine

`Order.status` moves only along the whitelist in `constants.STATUS_MACHINE` — any other edge is rejected with `ORDERS_ORDER_TRANSITION_INVALID`. Each edge names who may drive it: a **customer** edge may be driven by the owning customer *or* staff; a **staff** edge is staff-only (a customer attempting it gets `ORDERS_ORDER_TRANSITION_FORBIDDEN`). Placement itself creates the order at `pending` (the opening timeline row has an empty `from_status`).

| From | To | Who may drive it | Side effects on entry |
|------|----|------------------|-----------------------|
| `pending` | `confirmed` | staff only | — |
| `pending` | `cancelled` | customer or staff | stock restored; `closed_at` set; `payment_status` re-derived |
| `confirmed` | `processing` | staff only | — |
| `confirmed` | `cancelled` | customer or staff | stock restored; `closed_at` set; `payment_status` re-derived |
| `processing` | `shipped` | staff only | — |
| `processing` | `cancelled` | staff only | stock restored; `closed_at` set; `payment_status` re-derived |
| `shipped` | `delivered` | staff only | `delivered_at` set |
| `delivered` | `return_requested` | customer (within 3 days of `delivered_at`) or staff (any time) | — |
| `return_requested` | `returned` | staff only | stock restored; `closed_at` set; `payment_status` re-derived |
| `return_requested` | `delivered` | staff only | — (the return request is rejected; the order stands and `delivered_at` is unchanged) |

Every transition writes one append-only `OrderStatusLog` row (`DATA_CONTRACT.md §5`) — the customer's tracking timeline. The transition runs under `select_for_update` on the order row, so concurrent transitions serialize. Stock restoration on `cancelled`/`returned` emits one `restore_stock` ledger row per order line, referenced by the order number. Lines are restocked in ascending variant-id order (`services.variant_lock_key`) — the same order placement consumes them in — because each inventory call takes that variant's row lock; any two paths that locked the same variants in different orders would deadlock.

### Money

- Displayed prices are **VAT-inclusive** (Nepali retail convention). `subtotal` is the sum of snapshot line totals; `vat_amount` is the extracted **13/113 share** of `subtotal` (`VAT_RATE` 0.13, `ROUND_HALF_UP` to 2 places) — an informational invoice line, **not** tax accounting (`DATA_CONTRACT.md` Deliberate Deviations).
- **Deal prices** (ROADMAP.md §20, `concepts/promotions.txt` pricing rule 1): a variant's price at a moment is its deal price when it belongs to a live campaign (published, `starts_at ≤ now < ends_at`) and the deal price is below its regular price; otherwise its regular price. Cart lines, checkout, staff placement and reorder (through the cart) all charge that price. It is read through inventory's `selectors.live_deals` / `effective_price` — the promotions app feeds them through a registered provider, and this app never imports promotions. An order line snapshots both the price charged (`unit_price`) and the regular price (`regular_unit_price`), plus the campaign's name and code; a later campaign or price edit never changes a placed order.
- **Coupons** (ROADMAP.md §20 Phase 2, `concepts/promotions.txt` rules 3–8): the cart may carry one coupon code (§1.6). It discounts only the orderable lines **not** on a deal; the promotions app evaluates it (`promotions.services.evaluate_coupon`) on every cart read and, with the coupon row locked, at checkout. The order records `coupon_code` and `discount_amount`, and each line its share (`OrderItem.discount_amount`, in proportion to the eligible line totals, exact to the paisa). Staff placements take no coupon.
- `vat_amount` is the 13/113 share of `subtotal − discount_amount` — prices include VAT, so VAT follows the amount charged.
- `grand_total = subtotal − discount_amount + delivery_fee`. The fee starts at 0 and is staff-settable only while `pending`/`confirmed` (§4.4); everything else is frozen at placement.
- `payment_status` is **derived, never client-set**, recomputed after every payment record, fee change, and stock-restoring transition (`services._derive_payment_status`): net payment sum ≤ 0 with at least one prior positive payment on a `cancelled`/`returned` order → `refunded`; net ≤ 0 otherwise → `unpaid`; net < `grand_total` → `partial`; else `paid`.

### Order number

`MW-<year>-<6-digit sequence>` (e.g. `MW-2026-000042`), where `year` is the Gregorian year in Nepal time. It is allocated at placement from the per-year `OrderCounter` under a `select_for_update` row lock, so concurrent placements never collide (`DATA_CONTRACT.md §7`). It is the human-readable handle and the `order_reference` on every inventory stock-ledger row this order causes.

### BS date twins (§39.4)

Placement and delivery times are user-facing, so they carry Bikram Sambat twins: `placed_at`/`placed_at_bs` (placement = `created_at`), `delivered_at`/`delivered_at_bs`, `closed_at`/`closed_at_bs` (set on `cancelled`/`returned`), and each timeline row's `created_at`/`created_at_bs`. The BS object is `{ "year": 2083, "month": 5, "day": 2, "month_name": "Bhadra", "display": "2083 Bhadra 2" }`; the `_bs` twin is `null` when the Gregorian value is null.

---

## Order email

`orders/mail.py` queues one transactional email per customer-facing event through `notifications.services.queue_email`, **inside the transaction that caused it** (the outbox pattern: no email for a change that rolls back), rendered from the `order_update` template (store name, order number, placement date in Nepal time with its BS date, lines, totals, the timeline note, a payment block for receipts, and a link to `STOREFRONT_BASE_URL/account/orders/<id>`). The notifications worker sends it.

| Trigger | Event | Idempotency key |
|---|---|---|
| `_build_order` with a customer (checkout, staff placement) | `placed` | `order:<id>:placed` |
| → `confirmed` | `confirmed` | `order:<id>:confirmed:<status-log id>` |
| → `shipped` | `shipped` | `order:<id>:shipped:<log id>` |
| `shipped` → `delivered` | `delivered` | `order:<id>:delivered:<log id>` |
| → `cancelled` | `cancelled` | `order:<id>:cancelled:<log id>` |
| → `return_requested` | `return_requested` | `order:<id>:return_requested:<log id>` |
| → `returned` | `return_approved` | `order:<id>:return_approved:<log id>` |
| `return_requested` → `delivered` | `return_rejected` | `order:<id>:return_rejected:<log id>` |
| `set_delivery_fee` that changes the amount | `delivery_fee_set` | `order:<id>:delivery_fee_set:<order updated_at>` |
| `record_payment`, amount > 0 / < 0 | `payment_received` / `refund_issued` | `order:<id>:<event>:<payment id>` |

`→ processing` sends nothing. Mail goes only to a customer with `email_verified_at` set and `deleted_at` null; walk-in sales without a customer send nothing. The customer's name (cut to 40 characters, autoescaped) and the timeline note (cut to 300) are the only user-entered text; subjects are fixed per event. `order_mail.suppressed()` turns queueing off inside a block — used only by the development demo seed.

## 1. Cart (customer)

### 1.1 View cart — `GET /api/v1/orders/cart/`

**Policy key(s):** `orders.cart.read` (risk: low)
**Response:** `data` = `{ "items": [ …CartItem… ], "total": "250000.00", "orderable_total": "250000.00", "coupon": null, "discount": "0.00", "payable_total": "250000.00" }`. Each CartItem: `id`, `variant`, `product_name`, `product_slug`, `category_slug`, `primary_image` (`{ url, alt_text }` or null — inventory's `selectors.primary_image_ref`), `sku`, `variant_suffix`, `unit_price`, `regular_price`, `deal`, `quantity`, `line_total`, `is_available`, `unavailable_reason`, `available_quantity` — prices are **live** (nothing is locked in a cart; they lock at placement, `DATA_CONTRACT.md §2`). `is_available` is true only when the variant is active, its product is on the storefront (published, under an active brand, category and department — § orderability above), and cached stock covers the quantity; otherwise `unavailable_reason` says which, checked in that order: `inactive` (the variant was withdrawn), `unpublished` (the product left the storefront: unpublished, or its brand, category or department was deactivated), `insufficient_stock`. `available_quantity` is the stock on hand **only** when the reason is `insufficient_stock` (so the shopper can reduce the line), else null — stock counts stay hidden otherwise (owner decision 2026-09-27). `unit_price` is the price the line would be charged now (§ Money "Deal prices"): the live deal price while one applies, otherwise the regular price; `regular_price` is the variant's regular price (equal to `unit_price` without a deal, so the client can show the saving); `deal` is inventory's Deal object (`{ campaign, code, price, ends_at, ends_at_bs }`, built by `inventory.services.public_deal`) or null. `line_total = unit_price × quantity`.
**Error codes:** none beyond the global auth failures. A customer who has never carted (or has an empty cart) gets `{ "items": [], "total": "0.00" }` — two places like every money field (it was `"0"` before 2026-09-26) — the cart row itself is created lazily on first add.
**Business rules:** `total` is the live sum of `unit_price × quantity` (deal prices included) over **all** lines, including ones currently flagged `is_available: false` — the client should surface unavailable lines before checkout, which will refuse them. `orderable_total` is the same sum over the available lines only: what checkout would charge once the others are fixed or removed (before any delivery fee). Both are computed by `serializers.cart_payload`, which reads the live deals for the cart's variants once and shares them with every line (one deal query per cart read). With a code on the cart, `coupon` is `{ code, is_applicable, reason, message, amount_needed }` — the promotions app's evaluation of the code against the **orderable** lines now (`reason` is a `PROMOTIONS_COUPON_*` code when it does not apply; the code stays on the cart) — and `discount` is what it takes off (`"0.00"` when it does not apply or there is no code). `payable_total = orderable_total − discount`: what checkout charges before any delivery fee, and the value to send as `expected_total`. A coupon read adds the coupon lookup and up to two ledger counts.
**Query access pattern:** `selectors.get_cart_with_items` — `prefetch_related` through variant → product → brand, category and images so the whole cart serializes without N+1; the lines are prefetched with the `product_on_sale` annotation (a join to brand, category and department inside the one lines query).

### 1.2 Add item — `POST /api/v1/orders/cart/items/`

**Policy key(s):** `orders.cart_item.create` (risk: low)
**Request:** `{ "variant": "<variant uuid>", "quantity": 2, "mode": "set" }` — `mode` optional: `set` (default) or `increment`.
**Response:** 201, the CartItem row (§1.1 shape).
**Validation rules:** quantity 1–20 (`CART_ITEM_MAX_QUANTITY`); the variant must be orderable (active, its product on the storefront — § orderability above).
**Error codes:** `ORDERS_CART_ITEM_UNAVAILABLE` (400 — variant inactive or product off the storefront; `details.sku`); `ORDERS_CART_QUANTITY_INVALID` (400 — outside 1–20); `VALIDATION_ERROR` (400); `NOT_FOUND` (404 — no such variant); global auth failures.
**Business rules:** unique `(cart, variant)` — POSTing a variant already in the cart **sets** its quantity to the sent value with `mode: "set"` (idempotent, the default), or **adds** the sent quantity with `mode: "increment"`. The customer's cart row is locked (`SELECT … FOR UPDATE`, `services._lock_cart`) before the line is read, so two tabs incrementing at once both count, and an add made while a checkout runs waits for it and then lands in the emptied cart instead of being deleted unordered (PostgreSQL race tests `tests/test_transaction_safety.py`). The resulting quantity must stay within 1–20; an increment past 20 is refused with `ORDERS_CART_QUANTITY_INVALID` and changes nothing. Creates the customer's cart row if this is their first add. Returns 201 in every case.

### 1.3 Update quantity — `PATCH /api/v1/orders/cart/items/<pk>/`

**Policy key(s):** `orders.cart_item.update` (risk: low)
**Request:** `{ "quantity": 3 }`
**Response:** the updated CartItem row.
**Error codes:** `ORDERS_CART_QUANTITY_INVALID` (400); `VALIDATION_ERROR` (400); `NOT_FOUND` (404 — unknown id **or another customer's cart line**, or a line a checkout in another tab has just ordered and removed); global auth failures.
**Business rules:** quantity only — the variant of a line never changes (remove and re-add). Availability is *not* re-checked here; a line that went unorderable simply renders `is_available: false` and blocks at checkout. The update takes the cart row lock and re-reads the line under it (`services.update_cart_item`): a line removed meanwhile raises `CartItemGoneError`, answered as `NOT_FOUND` (it used to fail the save with a 500).

### 1.4 Remove item — `DELETE /api/v1/orders/cart/items/<pk>/`

**Policy key(s):** `orders.cart_item.delete` (risk: low)
**Response:** `{ "success": true, "message": "Removed." }`
**Error codes:** `NOT_FOUND` (404); global auth failures.
**Business rules:** hard delete — cart lines are disposable staging rows (`DATA_CONTRACT.md §2`).

### 1.5 Clear cart — `DELETE /api/v1/orders/cart/items/`

**Policy key(s):** `orders.cart.clear` (risk: low; requires `orders.cart.read`)
**Response:** 200, message `"Cart cleared."`, `data` = the now-empty cart (§1.1 shape: `{ "items": [], "total": "0.00", "orderable_total": "0.00", "coupon": null, "discount": "0.00", "payable_total": "0.00" }` — a code on the cart stays, shown as `PROMOTIONS_COUPON_NOTHING_ELIGIBLE`).
**Error codes:** global auth failures only. An empty or never-created cart clears successfully.
**Business rules:** hard-deletes every line of the caller's cart (`services.clear_cart`); the cart row itself stays. Nothing is audited: cart lines are staging rows.

### 1.6 Apply or remove a coupon — `POST` / `DELETE /api/v1/orders/cart/coupon/`

**Policy key(s):** `orders.cart.apply_coupon` (risk: medium; requires `orders.cart.read`), `orders.cart.remove_coupon` (risk: low; requires `orders.cart.read`)
**Request (POST):** `{ "code": "dashain10" }` — required, at most 40 characters, matched case-insensitively (upper-cased).
**Response:** 200, `data` = the cart (§1.1 shape) with the coupon applied, message `"Code applied."`; DELETE answers the cart without it, message `"Code removed."`.
**Error codes:** `PROMOTIONS_COUPON_UNKNOWN`, `PROMOTIONS_COUPON_NOT_STARTED`, `PROMOTIONS_COUPON_EXPIRED`, `PROMOTIONS_COUPON_EXHAUSTED`, `PROMOTIONS_COUPON_ALREADY_USED`, `PROMOTIONS_COUPON_NOTHING_ELIGIBLE`, `PROMOTIONS_COUPON_MIN_SPEND` (all 400; `details.code` carries the shopper sentence, and `details.amount_needed` the shortfall for the minimum spend — the promotions app owns these codes, promotions `API.md` §5); `ORDERS_CART_EMPTY` (400 — no lines at all); `VALIDATION_ERROR` (400 — `code` missing, blank or too long); global auth failures (DELETE has no others).
**Business rules:** `services.apply_coupon` locks the cart row (like every cart write), evaluates the code against the orderable lines (`orderable_lines`) at their live prices, and stores it only if it applies now; a refused code leaves the cart unchanged. One code per cart: applying another replaces it. `services.remove_coupon` clears it. Nothing is reserved: the coupon is re-evaluated on every read and at checkout.
**Query access pattern:** the cart lock, `selectors.get_cart_lines_for_checkout` (one query), one deal read, the coupon lookup and up to two ledger counts; the response is the §1.1 read.

---

## 2. Checkout (customer)

### 2.1 Checkout — `POST /api/v1/orders/checkout/`

**Policy key(s):** `orders.order.checkout` (risk: high)
**Throttle:** `orders_checkout` — 20/minute, scoped per authenticated customer. Exceeding it returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
**Request:** `{ "address": "<address uuid>", "billing_address": "<address uuid>", "customer_note": "Ring the bell", "expected_total": "250000.00" }` — `address` (an id from the customer's own address book, `customers.address.list`) and `expected_total` (the cart `payable_total` the shopper was shown — equal to `total` when every line is orderable and there is no coupon) required; `billing_address` (another id from the same book) and `customer_note` (≤ 500, normalized) optional.
**Response:** 201, `data` = the full customer OrderDetail (§3.2 shape) at `status: "pending"`, message `"Order MW-2026-000042 placed."`.
**Validation rules:** `expected_total` present and a decimal (owner decision 2026-09-27; missing or null → `VALIDATION_ERROR` with `details.expected_total`); the cart must be non-empty; the address must belong to the caller; every line must still be orderable (§ orderability above).
**Error codes:** `ORDERS_PLACE_CUSTOMER_INACTIVE` (400 — the account was blocked or deleted after the request authenticated; read from the customer row locked first, the lock account deletion takes); `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` (**403** — `customer.email_verified_at` is null; checked before the cart is locked); `ORDERS_CART_EMPTY` (400); `ORDERS_CHECKOUT_ADDRESS_INVALID` (400 — address not in the caller's book, or not a valid choice); `ORDERS_CART_ITEM_UNAVAILABLE` (400 — a line's variant was withdrawn or its product left the storefront; `details.sku` names it); `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (**409** — oversell; `details.sku` names the losing line); `ORDERS_CHECKOUT_PRICE_CHANGED` (**409** — see below; `details.current_total` carries the live total); `VALIDATION_ERROR` (400); global auth failures.
**Business rules:**
- **The `expected_total` price-drift guard:** the client sends the cart total it last showed the shopper. If any live price drifted — a regular price edit, a deal starting or ending, or the cart's coupon ceasing to apply (or its discount changing) — so the totals no longer match (compared at 2 decimal places), placement is refused with 409 `ORDERS_CHECKOUT_PRICE_CHANGED` and the current total in `details.current_total` — the client re-renders the cart and the shopper re-confirms. The guard always runs: `expected_total` is required (before 2026-09-27 omitting it skipped the guard).
- One transaction: lock every ordered variant row (ascending variant-id order, through `inventory.services.lock_variant_for_sale`), then allocate the order number (row-locked counter, held to commit; taken last so a checkout waiting for a busy stock row never holds it) → snapshot prices (each line at its live deal price when one applies, with the regular price and the campaign name and code beside it — the deals are read once and serve both the drift guard and the snapshot) and the chosen address into the order (`shipping_address` JSON; `billing_address` is a snapshot of the billing address when one different from the shipping address was sent, else null = same as shipping) → apply the cart's coupon, evaluated with the coupon row locked before the drift guard (the order records `coupon_code` and `discount_amount`, each line its share; VAT follows the discounted amount) → consume stock per line via `inventory.services.consume_stock_for_sale` with the order number as ledger reference (lines processed in ascending variant-id order — `services.variant_lock_key`, shared with the cancel/return restock — to prevent deadlock between concurrent placements and restocks; **any** insufficient line aborts everything, 409) → create order items + the opening timeline row (`"" → pending`, actor customer) → log the `order_placed` activity event → queue the `placed` email (§ "Order email") → record the coupon's redemption in the promotions ledger and clear the code from the cart (only when a discount was charged) → **remove the ordered lines from the cart** (by id: nothing else in the cart is touched). Lock order: customer → cart → coupon → variants → order counter; the cancel path takes no coupon lock, so the two cannot deadlock.
- **Duplicate submissions are refused, not duplicated.** The cart row is held under `SELECT … FOR UPDATE` for the whole placement, so two concurrent checkouts of the same cart serialize: the first places the order, the second wakes to an emptied cart and gets 400 `ORDERS_CART_EMPTY`. A client that double-submits therefore sees one `201` and one `400`, never two orders. Clients should still disable the button on submit — the guarantee here is correctness, not a substitute for UI state.
- Channel is `online`; `placed_by` stays null. VAT, totals, and the order number behave per "The order model" above.
**Query access pattern:** the customer row is locked first (`customers.selectors.lock_customer_for_update`, the lock account deletion takes), then the cart; the lines are read under the cart lock by `selectors.get_cart_lines_for_checkout` (one query, `product_on_sale` annotated); the response re-reads through `selectors.get_own_order` (order + items + timeline + payments prefetched, `amount_paid` annotated).
**AI debugging notes:** address resolution happens in the view via `customers.selectors.get_address` (ownership-scoped) *and* is re-checked in the service — a `ORDERS_CHECKOUT_ADDRESS_INVALID` from the service means a caller bypassed the view path.

---

## 3. My Orders (customer)

### 3.1 List — `GET /api/v1/orders/mine/`

**Policy key(s):** `orders.order.list_own` (risk: low)
**Access:** customer. **Paginated.**
**Response:** paginated `data` = OrderRow rows, newest first: `id`, `order_number`, `status`, `payment_status`, `grand_total`, `item_count`, `placed_at`, `placed_at_bs`.
**Request:** optional `?date_from=`, `?date_to=` (`YYYY-MM-DD`, Nepal-time days of placement, `date_to` inclusive) and `?fiscal_year=` (`2082/83`), parsed by `core.querying.parse_date_window`, and `?status=` (one order status, e.g. `delivered`).
**Error codes:** `VALIDATION_ERROR` (400 — a malformed date or fiscal year, `date_to` before `date_from`, or an unknown `status`); global auth failures.
**Query access pattern:** `selectors.get_own_orders` — the caller's rows off `idx_order_customer_time`, narrowed on `created_at` by `core.querying.narrow_to_window` and on `status`; `item_count` is a correlated `COUNT` subquery over `OrderItem`, so no lines are loaded.

### 3.2 Detail — `GET /api/v1/orders/mine/<pk>/`

**Policy key(s):** `orders.order.read_own` (risk: low)
**Response:** `data` = OrderDetail: every §3.1 field plus `channel`, `shipping_address` (the placement snapshot), `billing_address` (null = same as shipping), `subtotal`, `coupon_code` (`""` without a coupon), `discount_amount` (`"0.00"` without one), `vat_amount`, `delivery_fee`, `customer_note`, `delivered_at`, `delivered_at_bs`, `closed_at`, `closed_at_bs`, `items` (frozen OrderItem snapshots — `DATA_CONTRACT.md §4` — each also carrying `product` (id), `product_slug` and `primary_image` (`{ url, alt_text }` or null), read **live** through the line's variant so a line can link to its product page; name, price and quantity stay the snapshot; plus the deal snapshot `regular_unit_price` (the regular price at placement — equal to `unit_price` when no deal applied), `campaign_name` and `campaign_code` (`""` when no deal applied); and `discount_amount`, the line's share of the coupon discount), `timeline` (the status log, oldest first: `from_status`, `to_status`, `actor_type`, `actor_label`, `note`, `created_at`, `created_at_bs`; on this customer shape a `staff` row's `actor_label` is always `"Store"` (`STAFF_ACTOR_PUBLIC_LABEL`) — the stored username appears only on the staff detail §4.2), and `amount_paid` (the net sum of payment facts, as a decimal string). **Never** `staff_note`, individual payment records, or `placed_by` — those are staff-only internals.
**Error codes:** `NOT_FOUND` (404 — unknown id or another customer's order); global auth failures.
**Query access pattern:** `selectors.get_own_order` — `_order_base`: customer `select_related`; items with their variant, product and images, status logs, and payments prefetched (no query per line).

### 3.6 Detail by number — `GET /api/v1/orders/mine/by-number/<order_number>/`

**Policy key(s):** `orders.order.read_own_by_number` (risk: low; requires `orders.order.list_own`)
**Access:** customer.
**Response:** `data` = OrderDetail, identical to §3.2.
**Request:** the order number in the path (`MW-2026-000042`); matched exactly after trimming and uppercasing.
**Error codes:** `NOT_FOUND` (404 — no order with that number, or another customer's — indistinguishable by design); global auth failures (a staff token is refused like on every customer route).
**Business rules:** storefront request ORD-5 (ROADMAP.md §19): the number is what the customer has in the email and on the confirmation page. Ownership-scoped exactly like §3.2.
**Query access pattern:** `selectors.get_own_order_by_number` — `_order_base` filtered on `customer` and `order_number` (unique index), same prefetches as §3.2.

### 3.5 Reorder — `POST /api/v1/orders/mine/<pk>/reorder/`

**Policy key(s):** `orders.order.reorder` (risk: low; requires `orders.order.read_own`)
**Request:** no body.
**Response:** 200, message `"Added to your cart."`, `data` = the cart (§1.1 shape) plus `"skipped": [ { "variant", "product_name", "reason" } ]` — the order's lines that were not added.
**Error codes:** `NOT_FOUND` (404 — unknown id or another customer's order); global auth failures.
**Business rules:** any of the caller's orders, whatever its status. Each line that is still orderable (§ orderability above) is added to the cart with the ordered quantity **on top of** any quantity already carted, capped at 20 (`CART_ITEM_MAX_QUANTITY`); lines are locked like §1.2's increment. A withdrawn line, or one whose product left the storefront, is reported in `skipped` with `reason` `inactive` / `unpublished`. The cart row is locked first, like §1.2. Stock is not checked or reserved: an out-of-stock line is carted and shows `insufficient_stock`, exactly as checkout would judge it. Prices are the live ones, not the old order's. One transaction (`services.reorder`).

**Query access pattern:** the cart lock, the order's lines (one query, in variant order), the already-carted lines for those variants (one locking read), then one insert and one update — a fixed number of queries whatever the number of lines.

### 3.3 Cancel — `POST /api/v1/orders/mine/<pk>/cancel/`

**Policy key(s):** `orders.order.cancel` (risk: medium)
**Request:** `{ "reason": "Ordered by mistake" }` — optional, max 255 (over-length is rejected with `VALIDATION_ERROR`, not truncated). The reason lands in the timeline row's customer-visible `note`.
**Response:** the updated OrderDetail (§3.2) with `status: "cancelled"`.
**Error codes:** `ORDERS_ORDER_TRANSITION_INVALID` (400 — the order is not in a state with a `cancelled` edge, e.g. already `shipped`); `ORDERS_ORDER_TRANSITION_FORBIDDEN` (400 — the order is `processing`, where cancellation is staff-only); `NOT_FOUND` (404); global auth failures.
**Business rules:** drives the same status machine as §4.5 with `actor_type: "customer"` — so it succeeds only while `pending`/`confirmed`. Entry into `cancelled` restores every line's stock (ledger reference = order number), gives a coupon use back (one reversing redemption in the promotions ledger, `promotions.services.reverse_redemption`), sets `closed_at`, and re-derives `payment_status` (→ `refunded` once a refund fact brings the net to ≤ 0, § "Money"). After `processing` starts, cancellation is a staff conversation.
**AI debugging notes:** `reason` is deserialized by `ReasonSerializer` — omitted means empty string, over-length returns `VALIDATION_ERROR` (400) with `reason` in `error.details`, and the value is Unicode-normalized (§39.2) before it reaches the timeline.

### 3.4 Request return — `POST /api/v1/orders/mine/<pk>/return/`

**Policy key(s):** `orders.order.request_return` (risk: medium)
**Request:** `{ "reason": "Dead pixels" }` — optional, max 255 (over-length is rejected, not truncated).
**Response:** the updated OrderDetail (§3.2) with `status: "return_requested"`.
**Error codes:** `ORDERS_ORDER_TRANSITION_INVALID` (400 — the order is not `delivered`); `ORDERS_RETURN_WINDOW_CLOSED` (400 — more than 3 days have passed since `delivered_at`); `NOT_FOUND` (404); global auth failures.
**Business rules:** only a `delivered` order can enter `return_requested`, and a customer may ask only within `RETURN_WINDOW_DAYS` (3) days of `delivered_at` (owner decision 2026-09-27; 3 days since 2026-12-08, was 7). `delivered_at` is stamped by the first `delivered` transition and kept when a rejected return re-enters `delivered`, so the window never restarts. Staff may still record a later request (§4.5); nothing moves yet — stock restores and `payment_status` flips to `refunded` only when staff complete the return (§4.5, `returned` + a negative payment fact §4.6). The whole order returns; per-item returns do not exist.

---

## 4. Fulfilment (staff)

All §4 endpoints require a **staff** Bearer token (`is_staff` — interim §9 gate). Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401), `PERMISSION_DENIED` (403).

### 4.1 Order queue — `GET /api/v1/orders/admin/`

**Policy key(s):** `orders.order.list` (risk: medium)
**Access:** staff. **Paginated.**
**Request:** all optional, AND-combined:
- `?status=<OrderStatus>` (the queue's tabs) and `?payment_status=<PaymentStatus>` (the payment badge filter), validated against their enums.
- `?q=<term>`: a case-insensitive substring over order number, customer email or customer name.
- `?variant=<uuid>` / `?product=<uuid>`: orders containing a line of that variant, or of any variant of that product.
- `?date_from=`/`?date_to=` (`YYYY-MM-DD`, inclusive NPT days on `created_at`, the placement time) and `?fiscal_year=` (`YYYY/YY`), parsed by `core.querying.parse_date_window`.
- The standard `?page=`/`?page_size=`.
**Response:** paginated `data` = OrderAdminRow rows, newest first: every §3.1 field plus:
- `customer` (UUID), `customer_email`, `customer_name`: all null on a customerless walk-in sale;
- `channel`;
- `amount_paid` (net of refunds);
- `balance_due` (`grand_total − amount_paid`; negative when overpaid; not zeroed on cancelled or returned orders);
- `delivered_at`, `delivered_at_bs`.
**Error codes:** `VALIDATION_ERROR` (400 — any bad filter value, per field, all reported together — `AdminOrderQuerySerializer`); auth codes.
**Query access pattern:** `selectors.list_orders_admin`:
- The status filter rides `idx_order_status_time`; the payment filter rides `idx_order_payment_time` (`payment_status, created_at`, migration `0004`).
- Search is an `icontains` OR across `order_number`, `customer__email` and `customer__name`; the order-number leg rides `idx_order_number_trgm` (GIN trigram, migration `0004`) and the name leg the customers app's trigram index (§39.6).
- The line filters are `Exists` subqueries over `OrderItem`, so an order is never duplicated.
- The window uses `narrow_to_window` on `created_at`, served by `idx_order_created`.
- `amount_paid` is a correlated `SUM` subquery over `PaymentRecord` (served by `idx_payment_order_time`).
- `item_count` is a correlated `COUNT` subquery over `OrderItem`; no lines are loaded.
- The query count is constant in the number of rows (asserted in `tests/test_admin_console.py`).

### 4.2 Place order for customer — `POST /api/v1/orders/admin/`

**Policy key(s):** `orders.order.place` (risk: high)
**Request:**
```json
{
  "customer": "<customer uuid, or null for a walk-in sale>",
  "channel": "phone",
  "items": [ { "variant": "<uuid>", "quantity": 1 } ],
  "shipping_address": { "label": "", "recipient_name": "Sita Sharma", "phone": "98XXXXXXXX", "street": "Baluwatar-4", "city": "Kathmandu", "district": "Kathmandu", "landmark": "" },
  "customer_note": "Called at 14:00"
}
```
`channel` must be `phone` or `walk_in` (`online` is reserved for checkout). `customer` is required unless `channel` is `walk_in`; a counter sale may omit it or send null. `items` non-empty; `shipping_address` is an **inline** snapshot-shaped address (staff type what the caller dictates — the customer's saved book is not consulted); `label`/`landmark`/`customer_note` optional; all text normalized.
**Response:** 201, `data` = the full OrderAdminDetail (§4.3) at `status: "pending"`, message `"Order MW-2026-000043 placed."`.
**Validation rules:** the customer, when given, is not blocked (`is_active`) or deleted (`deleted_at`); per line: quantity 1–20, variant orderable (§ orderability above).
**Error codes:** `ORDERS_PLACE_CUSTOMER_INACTIVE` (400 — the customer account is blocked or deleted; `details.customer`); `ORDERS_PLACE_ITEMS_INVALID` (400 — empty items list, or a variant id that does not exist; `details.variant` names it); `ORDERS_CART_QUANTITY_INVALID` (400); `ORDERS_CART_ITEM_UNAVAILABLE` (400 — `details.sku`); `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (**409** — `details.sku`); `VALIDATION_ERROR` (400 — including `details.customer` when a non-walk-in order has no customer); `NOT_FOUND` (404 — unknown customer); auth codes.
**Business rules:** the same one-transaction placement core as checkout (§2.1) — order number, snapshots, per-line stock consumption, opening timeline row (actor staff), and the customer's `order_placed` activity event (skipped for a customerless walk-in sale) — plus: `placed_by` records the staff actor, the opening log's `actor_type` is `staff`, no cart is involved, no `expected_total` guard exists (staff quote live prices — including a live deal price, which placement charges and snapshots like checkout, § Money "Deal prices"), and one central audit event (`order_placed_by_staff`) is emitted.

### 4.3 Order detail — `GET /api/v1/orders/admin/<pk>/`

**Policy key(s):** `orders.order.read` (risk: medium)
**Response:** `data` = OrderAdminDetail: every customer OrderDetail field (§3.2, including `amount_paid`) plus `customer` (UUID), `customer_email`, `customer_name`, `customer_phone` (the account's phone; all four null on a customerless walk-in sale), `staff_note`, `placed_by_username` (null for online orders), and `payments`: the full append-only PaymentRecord list with `id`, `amount`, `method`, `reference`, `reverses`, `note`, `recorded_by_username`, `created_at`. Each item carries `product` (the variant's product UUID) on both this view and the customer's.
**Error codes:** `NOT_FOUND` (404); auth codes.
**Query access pattern:** `selectors.get_order_admin` — `_order_base` (items with their variants prefetched, for `product`) plus `placed_by` `select_related`.

### 4.4 Set delivery fee — `PATCH /api/v1/orders/admin/<pk>/`

**Policy key(s):** `orders.order.set_fee` (risk: medium)
**Request:** `{ "delivery_fee": "300.00", "note": "Outside ring road" }` — fee ≥ 0 required; `note` (≤ 255, normalized) optional.
**Response:** the updated OrderAdminDetail (§4.3) with the recomputed `grand_total`.
**Error codes:** `ORDERS_ORDER_FEE_LOCKED` (400 — the order has left `pending`/`confirmed`); `VALIDATION_ERROR` (400 — negative or malformed fee); `NOT_FOUND` (404); auth codes.
**Business rules:** settable (and re-settable) only while `pending`/`confirmed` — the fee locks once processing starts. Recomputes `grand_total = subtotal − discount_amount + delivery_fee` and **re-derives `payment_status`** (a fee change can flip `paid` ↔ `partial`). Writes **no** timeline row: a fee change is not a status transition (owner decision 2026-12-09, ROADMAP.md §3.13 item 3; until then it wrote a row with the same from/to status). It emits an `order_fee_set` audit event whose `changes` carry `delivery_fee {from, to}` and the `note` (default `"Delivery fee set to <amount>."`); the note also goes into the email. When the amount actually changes it also queues the `delivery_fee_set` email with the new totals (§ "Order email"); re-saving the same amount sends nothing. There is no delivery-fee zone table — the amount is staff judgment (V1, `concepts/orders.txt`).

### 4.5 Transition — `POST /api/v1/orders/admin/<pk>/transition/`

**Policy key(s):** `orders.order.transition` (risk: high)
**Request:** `{ "to_status": "confirmed", "note": "" }` — `to_status` required (a string, validated against the machine, not the serializer: the machine's whitelist holds only real statuses); `note` (≤ 255, normalized) optional, lands in the customer-visible timeline.
**Response:** the updated OrderAdminDetail (§4.3).
**Error codes:** `ORDERS_ORDER_TRANSITION_INVALID` (400 — the edge is not in the whitelist from the order's current status, including unknown `to_status` values); `VALIDATION_ERROR` (400 — `to_status` missing, blank or over 20 characters, under `details.to_status`); `NOT_FOUND` (404); auth codes.
**Business rules:** drives every staff edge of the status machine (§ "Status machine") — confirm, process, ship, deliver, cancel, and completing a return (`return_requested → returned`). Staff may also drive the customer edges (cancel while cancellable, `delivered → return_requested` on a phone request). Side effects per the machine table: `delivered` stamps `delivered_at`; `cancelled`/`returned` restore stock line-by-line (ledger reference = order number), stamp `closed_at`, and re-derive `payment_status`. Every transition writes one timeline row and one `order_transitioned` audit event (the note as reason), and queues the customer email for that edge, if any (§ "Order email"). `ORDERS_ORDER_TRANSITION_FORBIDDEN` cannot occur on this endpoint (the actor is always staff); it belongs to §3.3/§3.4.
**Coupons:** moving to `cancelled` writes the reversing redemption (the coupon use is given back); `returned` keeps the redemption — the coupon was used.
**AI debugging notes:** the order row is `select_for_update`-locked and its status re-read inside the transaction — a stale queue screen posting an already-applied transition gets `ORDERS_ORDER_TRANSITION_INVALID`, not a double apply.

### 4.6 Record payment — `POST /api/v1/orders/admin/<pk>/payments/`

**Policy key(s):** `orders.payment_record.create` (risk: high)
**Request:** `{ "amount": "100000.00", "method": "bank_transfer", "reference": "NIC-dep-7781" }`. Required: `amount` (≠ 0; **negative records a refund**) and `method` (`cash` | `bank_transfer` | `cod` | `other`). Optional:
- `reference` (≤ 100, normalized);
- `reverses` (the UUID of a payment on this order that the refund undoes);
- `note` (≤ 500, normalized).
**Response:** 201, `data` = the created PaymentRecord (§4.3 `payments` shape).
**Error codes:** `ORDERS_PAYMENT_AMOUNT_INVALID` (400 — zero amount; an unlinked refund larger than the net paid so far; or a positive amount on a `cancelled`/`returned` order — the last two carry `details.amount`); `ORDERS_PAYMENT_REVERSAL_INVALID` (400 — `reverses` is not a payment on this order (`details.reverses`), or a reversal rule is broken); `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Reversal rules** (`services._check_reversal`, run with the order row locked, so concurrent reversals of one payment serialize):
- the amount is negative;
- the reversed record is positive and on this order;
- the method matches;
- all reversals linked to one payment together are at most its amount.

An unlinked negative amount remains a valid general refund or correction, **up to the net amount paid so far** (owner decision 2026-09-27): the net can never be driven below zero by unlinked refunds.
**Closed orders** (`cancelled`, `returned`) take refunds only: a positive amount is refused (owner decision 2026-09-27).
**Business rules:** append-only facts — there is no update or delete; a mistake is corrected by a compensating record (`DATA_CONTRACT.md §6`). Partial payments accumulate: `payment_status` re-derives from the net sum after every record (§ "Money"), so two half payments read `partial` then `paid`, and a full negative refund on a cancelled/returned order reads `refunded`. No gateway, no webhooks, no idempotency key — a human types what happened. Emits a `payment_recorded` audit event (the reference in metadata) and queues a `payment_received` (positive) or `refund_issued` (negative) email. Every open status accepts payment facts (COD is recorded after delivery); closed orders accept refunds only (above).

### 4.7 Order by number — `GET /api/v1/orders/admin/by-number/<order_number>/`

**Policy key(s):** `orders.order.read_by_number` (risk: medium)
**Access:** staff.
**Response:** `data` = OrderAdminDetail (§4.3).
**Error codes:** `NOT_FOUND` (404 — no such number); auth codes.
**Query access pattern:** `selectors.get_order_admin_by_number` — an exact match on the unique `order_number` index after `strip().upper()`.

### 4.8 Set staff note — `PATCH /api/v1/orders/admin/<pk>/staff-note/`

**Policy key(s):** `orders.order.set_staff_note` (risk: low)
**Access:** staff.
**Request:** `{ "staff_note": "Customer collects at the counter" }` — required; ≤ 500; normalized; an empty string clears it.
**Response:** the updated OrderAdminDetail (§4.3).
**Error codes:** `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** overwrites the note at any status, closed orders included. It is kept separate from §4.4, so the fee's `set_fee` key does not also grant note edits. `services.set_staff_note` locks the order row and emits `order_staff_note_set` with `changes = { staff_note: { from, to } }`; an unchanged note writes nothing. It writes no timeline row, because the note is never customer-visible. The demo seed stores a `demo-seed:<key>` marker in this note for idempotency, so overwriting it on a seeded order makes the seed re-create that order.

---

## 5. Sales reports (staff)

All seven are staff-only (`IsStaff`), read-only, unpaginated, and use the project default throttles. The figures follow one rule (owner decision, `ROADMAP.md` §16.1):
- **A sale** is an `OrderItem` whose order's status is not in `STOCK_RESTORING_STATUSES` (`cancelled`, `returned`).
- **Revenue** = `Σ (line_total − discount_amount)`: net of coupons (owner decision 2026-12-08), VAT-inclusive, delivery fee excluded. A deal needs no adjustment — its line total is already the deal price. **Units** = `Σ quantity`.
- **Discount** (trading report only) = `Σ discount_amount`: what coupons took off.
- Figures are bucketed by the **NPT day of `Order.created_at`** (`TruncDate(..., tzinfo=Asia/Kathmandu)`).
- A window is `report_window(days)`: the last `days` NPT days ending today (`nepal_today()`), both ends inclusive.

**Common params:** `days` 1–90 (default 14); `limit` 1–50 (default 10, top sellers only); `product` 1–100 UUIDs (product sales only; repeated or comma-separated). An out-of-range, non-numeric or malformed value is a `VALIDATION_ERROR` (400) with per-field `details`.
**Common error codes:** `VALIDATION_ERROR` (400); `NOT_FOUND` (404, the two `<id>` reports); auth codes.
**Query access pattern:** every report is a **fixed** number of aggregate queries (`values().annotate()` / `aggregate()` over `OrderItem` joined to `Order`); nothing runs per row. The window filter on `order__created_at` is served by `idx_order_created` (migration `0003`).

### 5.1 Trading — `GET /api/v1/orders/admin/reports/trading/`

**Policy key(s):** `orders.report.trading` (risk: low)
**Response:** `{ date_from, date_to, date_from_bs, date_to_bs, days, series, today, yesterday, by_channel }`:
- `series`: `days` zero-filled points `{ date, date_bs, revenue, discount, orders, units }`, oldest first. `orders` counts distinct orders.
- `today`/`yesterday`: `{ revenue, discount, orders, units, average_order, stock_at_risk, product_views }`.
  - `average_order` = revenue/orders, 2 places, null when there are no orders.
  - `stock_at_risk`: today = `inventory.selectors.count_stock_at_risk()` (live); yesterday = `inventory.selectors.get_stock_risk_snapshot(day)`, the closing count `snapshot_stock_at_risk` stored for that day, or null when none was taken.
  - `product_views` = `inventory.selectors.count_product_views(day, day)`, the anonymous per-day counter fed by the storefront view beacon (signed in or not). Customer `product_viewed` activity events are no longer read here.
- `by_channel`: all three channels with `orders` and `revenue`.

### 5.2 Top sellers — `GET /api/v1/orders/admin/reports/top-sellers/`

**Policy key(s):** `orders.report.top_sellers` (risk: low)
**Response:** window fields plus `rows[]` of `{ variant, sku, product, product_name, units, revenue }`, grouped by variant, ordered `-units, -revenue, sku`, at most `limit` rows. `sku`/`product_name` are the live catalogue values, read through the variant FK, not the line snapshots, so a renamed SKU groups as one.

### 5.3 Summary — `GET /api/v1/orders/admin/reports/summary/`

**Policy key(s):** `orders.report.summary` (risk: low)
**Response:** `{ orders_by_status, orders_by_payment_status, owed_total, owed_orders }`.
- The two maps are zero-filled over every enum value and count **all** orders, whatever their age.
- `owed_total` = Σ (`grand_total − net payments`) over orders with `payment_status ∈ {unpaid, partial}` and not `cancelled`/`returned` (owner definition).
**Business rules:** replaces the admin board's twelve `page_size=1` count calls with one read.
**Query access pattern:** four aggregate queries, none per row: the two count maps, then Σ `grand_total` over the owing set and Σ `amount` over those orders' payments (`order IN (…)`), subtracted — equal term by term to summing each order's balance. The owing set rides `idx_order_payment_time`.

### 5.4 Product sales — `GET /api/v1/orders/admin/reports/products/`

**Policy key(s):** `orders.report.product_sales` (risk: low)
**Request:** `?product=<uuid>` (required, 1–100, repeated or comma-separated) and `?days=`.
**Response:** window fields plus `rows[]` of `{ product, units, revenue }`: one per requested id, in request order, zero-filled. An id that is not a product simply reads zero.

### 5.5 Product stats — `GET /api/v1/orders/admin/reports/products/<pk>/`

**Policy key(s):** `orders.report.product_stats` (risk: low)
**Response:** `{ product, windows: [{ days: 14, units, revenue }, { days: 30, … }], last_sold_at, last_sold_at_bs }`. `last_sold_at` is the newest `created_at` among the product's kept orders, or null.
**Error codes:** `NOT_FOUND` (404 — no such product, via `inventory.selectors.get_product_by_id`).

### 5.6 Brand sales — `GET /api/v1/orders/admin/reports/brands/`

**Policy key(s):** `orders.report.brand_sales` (risk: low)
**Response:** window fields plus `rows[]` of `{ brand, brand_name, units, revenue }`: brands with sales in the window only, ordered `-revenue, brand_name`.

### 5.7 Customer stats — `GET /api/v1/orders/admin/reports/customers/<pk>/`

**Policy key(s):** `orders.report.customer_stats` (risk: medium — a customer's spend)
**Response:** `{ customer, order_count, total_spent, last_order_at, last_order_at_bs }`. `order_count` and `total_spent` follow the revenue rule, so cancelled and returned orders are excluded. `last_order_at` is the newest order of **any** status.
**Error codes:** `NOT_FOUND` (404 — no such customer, via `customers.selectors.get_customer_by_id`).

---

## 6. Storefront (public)

### 6.1 Bestsellers — `GET /api/v1/orders/public/bestsellers/`

**Policy key(s):** `orders.bestseller.list` (risk: low; dependency root)
**Access:** **public** — `AllowAny`, `authentication_classes = []` (a token is ignored, never refused).
**Throttle:** `ScopedRateThrottle`, scope `storefront_read` (120/minute/IP; it replaces the anonymous default). `PublicCacheMixin`: `Cache-Control: public, max-age=60` on a 200.
**Request:** `?days=` 1–90 (default 30, `BESTSELLERS_DAYS_*`), `?limit=` 1–24 (default 12, `BESTSELLERS_LIMIT_*`), validated by `BestsellersQuerySerializer` (`_bounded_int`).
**Response:** `data` = a bare array of inventory ProductCards (`inventory/docs/API.md` §12.3), best first; `[]` with no sales. Unpaginated. **No** units, revenue or order counts.
**Error codes:** `VALIDATION_ERROR` (400 — `days`/`limit` out of range or not a whole number, per-field `details`); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** storefront request INV-7 (ROADMAP.md §19). A sale is the §5 rule (`_sales_lines`: lines of orders not cancelled or returned, by NPT placement day in `report_window(days)`), grouped by **product**, ordered `-units, -revenue, product id`, restricted to `inventory.selectors.publicly_visible_q("variant__product__")`. `ordering=popular` on the inventory listing (page views, owner decision §18.1) is unchanged; this is a separate, units-based strip. Figures never leave the selector (§16.1: sales data is staff-only).
**Query access pattern:** `selectors.public_bestseller_product_ids` — one grouped aggregate over `OrderItem` joined to `Order` (window on `idx_order_created`) and the product's brand/category/department for visibility; then `services.public_bestseller_cards` → `inventory.services.published_product_cards`, one prefetched card read (`_public_product_base`). Constant query count whatever `limit` is (tested).

---

## Error code reference

All `ORDERS_*` codes are defined in `orders/constants.py` (`ErrorCode`). Domain errors map to HTTP status in `views._domain_error`: `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` and `ORDERS_CHECKOUT_PRICE_CHANGED` → **409 Conflict** (the request was well-formed; the world changed underneath it), `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` → **403**, everything else → 400. Generic codes come from `core/constants.py` via serializer validation and the global exception handler.

| Code | HTTP | Notes |
|---|---|---|
| `ORDERS_CART_ITEM_UNAVAILABLE` | 400 | Variant inactive or product off the storefront (unpublished, or brand/category/department inactive) — on cart add, at checkout, or on staff placement; `details.sku` names the variant |
| `ORDERS_CART_QUANTITY_INVALID` | 400 | Quantity outside 1–20 (cart add/update, staff placement lines) |
| `ORDERS_CART_EMPTY` | 400 | Checkout with an empty cart, or a coupon applied to one |
| `PROMOTIONS_COUPON_*` | 400 | Owned by the promotions app (promotions `API.md` §5); returned by §1.6 when a code does not apply now — `UNKNOWN`, `NOT_STARTED`, `EXPIRED`, `EXHAUSTED`, `ALREADY_USED`, `NOTHING_ELIGIBLE`, `MIN_SPEND` (`details.amount_needed`) |
| `ORDERS_CHECKOUT_ADDRESS_INVALID` | 400 | Address id not in the caller's own address book |
| `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` | 409 | A line needs more than is in stock — refused before the drift guard when the cached stock is already short (the cart's `insufficient_stock`, which `payable_total` leaves out), or by the locked consume when it lost the race; nothing placed; `details.sku` names the line |
| `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` | 403 | The customer's email is not verified; checked before the cart |
| `ORDERS_CHECKOUT_PRICE_CHANGED` | 409 | Live total ≠ `expected_total` — `details.current_total` carries the live total for re-confirmation |
| `ORDERS_ORDER_TRANSITION_INVALID` | 400 | The requested edge is not in the status-machine whitelist from the current status |
| `ORDERS_ORDER_TRANSITION_FORBIDDEN` | 400 | A customer attempted a staff-only edge (e.g. cancelling a `processing` order) |
| `ORDERS_ORDER_FEE_LOCKED` | 400 | Delivery fee change after the order left `pending`/`confirmed` |
| `ORDERS_PAYMENT_AMOUNT_INVALID` | 400 | Payment fact with amount 0; an unlinked refund larger than the net paid; a positive amount on a `cancelled`/`returned` order (`details.amount` on the last two) |
| `ORDERS_PLACE_CUSTOMER_INACTIVE` | 400 | Staff placement for a blocked or deleted customer (`details.customer`) |
| `ORDERS_RETURN_WINDOW_CLOSED` | 400 | A customer return request more than 3 days after `delivered_at` |
| `ORDERS_PLACE_ITEMS_INVALID` | 400 | Staff placement with no items, or a nonexistent variant id (`details.variant`) |
| `ORDERS_PLACE_CUSTOMER_REQUIRED` | 400 | Service-level guard: a non-walk-in placement without a customer. Over HTTP the serializer answers first with `VALIDATION_ERROR` (`details.customer`), so a client normally never sees this code |
| `ORDERS_PAYMENT_REVERSAL_INVALID` | 400 | A linked reversal that is not negative, targets a refund or another order's payment, changes method, or exceeds what is left of the original |
| `VALIDATION_ERROR` | 400 | Serializer/param validation failure; per-field messages in `error.details` |
| `AUTHENTICATION_REQUIRED` | 401 | No token on an authenticated endpoint |
| `AUTHENTICATION_FAILED` | 401 | Bad/expired token, revoked session, wrong token kind, blocked account |
| `PERMISSION_DENIED` | 403 | Authenticated but not `is_staff` on a fulfilment endpoint |
| `NOT_FOUND` | 404 | Unknown record — including another customer's order or cart line |
| `RATE_LIMIT_EXCEEDED` | 429 | Project default throttle tripped; carries `Retry-After` |
