# Integration — Orders

**Owner app:** `orders`
**Version:** 2.1.0
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial integration contract — 15 endpoints: customer cart/checkout/tracking with cancel and return, staff fulfilment queue, status-machine transitions, delivery fee, staff placement, payment facts |
| 1.0.1 | 2026-08-18 | AI (Claude Fable 5) | §19.5 review fixes: `closed_at`/`closed_at_bs` added to the detail shapes (was written but unreadable); the return-rejection edge `return_requested → delivered` (staff) added to the machine; `amount_paid` example corrected to two places; `details` payloads declared field→list-of-strings throughout; staff `actor_label` = username; `payments` oldest-first; `actor_type: system` reserved (no producer yet) |
| 1.1.0 | 2026-08-18 | AI (Claude Opus 5) | Checkout §7: duplicate submissions can no longer create two orders (cart row lock) — the loser returns `ORDERS_CART_EMPTY`, which clients must treat as "probably succeeded"; checkout rate limited at 20/minute |
| 1.1.1 | 2026-09-26 | AI (Claude Opus 5.5) | `closed_at`/`closed_at_bs` actually listed in the §4 OrderDetail shape, §3 Times and the worked example — 1.0.1 recorded the change but the field list never received it (served since 1.0.0) |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | Admin order console (admin-portal requests 2.7, 4.1–4.3, 4.6, 4.8, 4.10–4.12), all additive: `GET admin/by-number/<order_number>/`; `PATCH admin/<id>/staff-note/`; queue filters `?variant=`/`?product=`/`?date_from=`/`?date_to=`/`?fiscal_year=`; `amount_paid`/`balance_due`/`delivered_at(_bs)` on OrderAdminRow; `customer_phone` on OrderAdminDetail; `product` on OrderItem; walk-in placement without a customer (the `customer*` fields become nullable); linked payment reversals (`reverses`, `note`). §2 records the inventory selector `get_variant_by_id` coupling |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | Seven staff sales reports under `admin/reports/` (admin-portal requests 2.1–2.6 and 4.5): trading, top sellers, summary, product sales, product stats, brand sales, customer stats. Revenue is the owner's rule: line totals of orders not cancelled or returned, by NPT placement day. §2 records the new selector reads from inventory and customers |
| 1.3.1 | 2026-09-26 | AI (Claude Opus 5.5) | Order numbers take their year in Nepal time; the §9 gap describing the UTC behavior is retired |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | Checkout refuses a customer whose email is not verified: `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` (403). The module now also tells the customers module which of a customer's orders keep them from deleting their account (ROADMAP.md §17 Phase 3) |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 4, all additive: the customer is emailed at each customer-facing step and for each payment or refund; checkout accepts an optional `billing_address`; "my orders" accepts `?date_from=`, `?date_to=`, `?fiscal_year=`. Two §9 gaps retired |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | Trading report history (ROADMAP.md §17 Phase 6): DayFigures `stock_at_risk` on `yesterday` is the day's closing snapshot (null only when none was taken); `product_views` counts every product-page open, signed in or not. §2: the trading-report reads move from customers to inventory. §9 report-history gap narrowed to revenue |
| 1.7.0 | 2026-09-26 | AI (Claude Opus 5.5) | §9 gaps state why each stays open (ROADMAP.md §17 Phase 7); the stale Staff-vs-Admin wording replaced. No endpoint change |
| 1.8.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1: an empty cart's `total` is `"0.00"` (was `"0"`); on the customer's order detail a staff timeline row's `actor_label` is `"Store"`, never the staff username (the 1.0.1 note that staff `actor_label` = username now holds on the staff detail only) |
| 1.9.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 4 (storefront 4.3–4.7, 5.3–5.5, 5.7): CartItem gains `category_slug`, `primary_image`, `unavailable_reason`, `available_quantity`; Cart gains `orderable_total`; add takes `mode`; new clear-cart and reorder endpoints; `?status=` on my orders; OrderItem gains `product_slug` and `primary_image`; a changed delivery fee emails the customer. Enums `CartItem.unavailable_reason` and add `mode`. §2 inventory gains a selector call (line images) |
| 1.9.1 | 2026-09-27 | AI (Claude Opus 5.5) | §2 customers row: orders also registers the verified-buyer purchase checker (ROADMAP.md §18 Phase 5). No endpoint change |
| 1.10.0 | 2026-09-27 | AI (Claude Opus 5.5) | Owner decisions and audit fixes: checkout's `expected_total` is **required**; a shopper may request a return only within 7 days of delivery (`ORDERS_RETURN_WINDOW_CLOSED`); an unlinked refund cannot exceed the net paid and a cancelled/returned order takes refunds only (`ORDERS_PAYMENT_AMOUNT_INVALID`); staff cannot place an order for a blocked or deleted customer (`ORDERS_PLACE_CUSTOMER_INACTIVE`); a product whose brand, category or department is inactive is no longer orderable (`unpublished`); checkout removes only the lines it ordered, and a quantity change to a line checkout just ordered is `NOT_FOUND`. §2 inventory row names the visibility selectors |
| 1.10.1 | 2026-12-08 | AI (Claude Opus 5.5) | §3: the My-orders parameter line still read "`?page=`/`?page_size=` only"; it now lists `status`, `date_from`, `date_to` and `fiscal_year`, which §7 and the API have accepted since 1.5.0 and 1.9.0. Docs only: no behaviour change |
| 1.11.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §19 Phase 2 (storefront ORD-5, INV-7). **Added:** `GET mine/by-number/<order_number>/` (the caller's own order by its number; another customer's is `NOT_FOUND`) and `GET public/bestsellers/` — the module's first **public** endpoint: storefront products ranked by units sold, as inventory ProductCards with no figures. §1 auth, §2 core and inventory rows, §3 auth-failure reasons, throttling, pagination and ids, §6, §7, §8 and §9 updated after a §19.5 consumer review (which also found this table broken by a multi-line 1.2.0 row — joined and sorted) |
| 1.12.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 1 (deals, storefront PRO-1). **Changed:** a CartItem's `unit_price` is now the price the line is charged — the live deal price while the variant is in a live campaign, otherwise the regular price (before, always the regular price) — and `line_total`, `total`, `orderable_total` and the checkout drift guard follow it; checkout and staff placement charge it. **Added:** CartItem `regular_price` and `deal` (inventory's Deal or null); OrderItem `regular_unit_price`, `campaign_name`, `campaign_code`. §2 inventory row names the deal selectors |
| 1.13.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 2 (coupons, storefront PRO-2). **Added:** `POST` / `DELETE cart/coupon/` (apply or remove a coupon code); Cart `coupon`, `discount`, `payable_total`; OrderDetail `coupon_code`, `discount_amount`; OrderItem `discount_amount`; TradingReport series and DayFigures `discount`. **Changed:** checkout's `expected_total` is the cart's `payable_total` (equal to `total` when no coupon applies); `grand_total = subtotal − discount_amount + delivery_fee` and `vat_amount` is taken from `subtotal − discount_amount`; every report's revenue is net of coupon discounts. Cancelling an order gives its coupon use back. §2 gains the `promotions` service call. A §19.5 consumer review then fixed: worked examples now match the promotions `DASHAIN10` (cap Rs. 5000); `subtotal`, `item_count`, the share and VAT rounding, the cart coupon on an empty or unavailable cart, and the `details` list shape are stated; §3 names the 403 exception and shows a coupon refusal envelope; checkout separates an ignored code from a 409; two gaps added |
| 1.14.0 | 2026-12-08 | AI (Claude Opus 5.5) | A shopper's return request is accepted within 3 days of `delivered_at`, not 7 (owner decision, ROADMAP.md §21). No shape change |
| 1.14.1 | 2026-12-08 | AI (Claude Opus 5.5) | §2: placement also calls inventory's `lock_variant_for_sale` (locks before the order number, ROADMAP.md §3.5). No contract change |
| 1.15.0 | 2026-12-09 | AI (Claude Opus 5.5) | §4 timeline: a delivery-fee change no longer appears as a same-status row; every timeline row is a status change (owner decision, ROADMAP.md §3.13 item 3). No shape change |
| 2.0.0 | 2026-12-09 | AI (Claude Opus 5.5) | **Breaking:** §7 Transition — an unknown `to_status` answers `VALIDATION_ERROR` with `details.to_status` instead of `ORDERS_ORDER_TRANSITION_INVALID` (ROADMAP.md §3.13 item 4). A real status on a disallowed edge is unchanged |
| 2.1.0 | 2026-12-12 | AI (Claude Opus 5.5) | §7 Transition: the 2.0.0 change is withdrawn before any release (owner decision, ROADMAP.md §3.13 item 4). An unknown `to_status` answers `ORDERS_ORDER_TRANSITION_INVALID`, exactly as in v0.4.0; no released contract changes |

---

## 1. Module

- **Name:** Orders — the order lifecycle: a shopper's cart, checkout that freezes prices and address into an order of record, an enforced status machine from `pending` to `delivered` (or cancellation/return) with a customer-visible tracking timeline, staff-entered payment facts with a derived payment status, and staff placement of phone/walk-in orders. It is a system of record, **not** a payment system — no gateway, no online capture; money is tracked as facts a human types in.
- **Base path:** `/api/v1/orders/`
- **Auth:** Two authenticated surfaces and one **public** endpoint. `public/bestsellers/` takes no auth: it is anonymous and throttled per IP, and a token sent to it is ignored, never refused. The **customer** surface (`cart/…`, `checkout/`, `mine/…`) needs a Bearer **customer** access token (from the customers module's login/refresh) — every record is ownership-scoped to the caller. The **staff** surface (`admin/…`) needs a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module. The token kinds are disjoint: each surface rejects the other's tokens.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, pagination (the two paginated lists), global exception handler, project default throttles and the storefront's `storefront_read` scope (public bestsellers), the public cache header, Unicode normalization of user-entered text, BS calendar rendering for the `_bs` date twins | Responses lose the `{ success, message, data, meta }` shape; pagination meta and the 401/403/404/429 codes disappear; BS date twins cannot be derived |
| `customers` | framework + service call + FK + selector reuse | `CustomerJWTAuthentication` authenticates the whole customer surface and supplies the customer identity; `Order.customer` (PROTECT; null only for a walk-in sale with no customer record) and `Cart.customer` (OneToOne, CASCADE) anchor every cart and order to a customer; checkout resolves the shipping address through the customers module's ownership-scoped address selector (the address book is the checkout picker); every placement logs an `order_placed` activity event into the customer's timeline through the customers activity service; the customer stats report and staff placement resolve their customer through `get_customer_by_id`, staff placement refuses a customer whose account is blocked (`is_active` false) or deleted (`deleted_at` set), checkout locks the customer row first through `lock_customer_for_update` (the lock account deletion takes, so a deletion either sees the new order as an open obligation or is seen by checkout) and reads the customer's email verification, and at start-up this module registers a deletion guard with the customers service `register_deletion_guard` naming a customer's open orders, and a purchase checker with `register_purchase_checker` telling the public review list which reviewers hold a delivered order for the product | No customer can authenticate, so the cart/checkout/tracking surface is unreachable; orders have no owner; checkout has no address source; placements vanish from the customer's behavioural timeline |
| `inventory` | service call + FK + selector reuse | Stock moves **only** through the inventory module's `consume_stock_for_sale` / `restore_stock` services (placement first takes each variant's row lock through `lock_variant_for_sale`). The orders module never writes stock itself: one inventory ledger row per order line, referenced by the order number. Inventory selectors are read too: `publicly_visible_q` and `is_product_publicly_visible` (whether a product is on the storefront — published under an active brand, category and department — the orderability rule for cart, reorder, checkout and staff placement), `get_variant_by_id` (staff placement), `get_product_by_id` (product stats report), and for the trading report `count_stock_at_risk` (today's stock at risk), `get_stock_risk_snapshot` (yesterday's, from the daily snapshot) and `count_product_views` (the anonymous per-day view counter). `OrderItem.variant` (PROTECT — order history outlives the catalogue) and `CartItem.variant` (CASCADE — cart rows are disposable) reference inventory variants; cart rows serialize live inventory price/availability, and cart and order lines take their picture from inventory's `selectors.primary_image_ref`. Line prices come from inventory's `selectors.live_deals` / `effective_price` (the live campaign deal price when below the regular price — the promotions module supplies the deals to inventory; for deals this module never calls promotions) and the cart line's `deal` object from `services.public_deal`. The public bestsellers render through inventory's `services.published_product_cards` (the cards of the ranked product ids, in rank order, storefront-visible ones only) | Placement cannot reserve stock and cancellations/returns cannot restore it (placement fails outright — the calls are synchronous inside the transaction); carts and order lines have nothing to reference; nothing can be judged orderable; the bestseller strip has no cards to show |
| `promotions` | service call | Coupons: the cart's code is evaluated by the promotions services `evaluate_coupon` (validity, per-customer and total use limits, minimum spend, the discount and its split over lines) on every cart read, on apply, and at checkout (with the coupon row locked, so the last use cannot be spent twice); checkout writes the use with `record_redemption`, and cancelling an order gives it back with `reverse_redemption`. The ledger stores this module's order id and number as plain values, not a foreign key | No coupon can be applied or charged: the cart, checkout and cancel paths fail (the imports are direct). Deals are unaffected — they reach this module through inventory |
| `authenticate` | framework + FK | Supplies the staff request user for the fulfilment gate (`is_authenticated` + `is_staff`); FK targets `Order.placed_by` and `PaymentRecord.recorded_by` (SET_NULL) attribute staff placements and payment facts | Every `admin/…` endpoint returns 401/403 for everyone; staff placements and payment facts lose their author attribution |
| `notifications` | service call | Order and payment emails to the customer are queued in the notifications outbox inside the same transaction as the change, and sent by its worker | No order email is ever sent; ordering itself is unaffected |
| `audit` | service call | Staff-side mutations — placement for a customer, every transition, fee changes, payment facts — emit one central audit event through the audit module's `record_event` service | Those staff mutations fail (the emit is synchronous inside the write path); fulfilment actions lose their accountability trail |

**Consumed by (inbound):** none yet — no other module calls into the orders module. The customers module's `order_placed` activity enum value, reserved there since that app shipped, is now actually emitted by this module.

## 3. Conventions

- **Customer email:** the customer is emailed when an order is placed (checkout or a staff placement), confirmed, shipped, delivered, cancelled, when a return is requested, approved (`returned`) or declined (`return_requested` → `delivered`), and for each payment or refund recorded. Moving to `processing` sends nothing. Mail goes only to a customer whose email is verified and who has not deleted the account; a walk-in sale with no customer sends nothing. Staff receive no email from this module. Emails are sent by a separate worker shortly after the change, never inside the request, and a change that fails sends nothing.

- **Response:** project envelope — `{ success: true, message, data, meta }`. `message` is often an empty string; the cart-item delete returns a message with empty `data`; message strings are human-facing and **not contractual** (match on `error.code`, never on text).
- **Error:** `{ success: false, error: { code, message, details }, meta }` — `details` maps a name to a **list of strings**: per-field messages on validation failures, and named payloads on domain errors (`sku`, `current_total`, `billing_address`, `customer`, …; each endpoint's Errors say which). A cart-coupon refusal carries `details.code` (the request field `code`: the refusal sentence) and, on `PROMOTIONS_COUPON_MIN_SPEND`, `details.amount_needed`:

```json
{ "success": true, "message": "Order MW-2026-000042 placed.", "data": { "…OrderDetail…": "" }, "meta": {} }
```

```json
{ "success": false, "error": { "code": "ORDERS_CHECKOUT_PRICE_CHANGED", "message": "Prices changed since the cart was shown.", "details": { "current_total": ["252000.00"] } }, "meta": {} }
```

```json
{ "success": false, "error": { "code": "PROMOTIONS_COUPON_MIN_SPEND", "message": "Add Rs. 1500.00 more of items not on a deal to use this code.", "details": { "code": ["Add Rs. 1500.00 more of items not on a deal to use this code."], "amount_needed": ["1500.00"] } }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) — no token; `AUTHENTICATION_FAILED` (401) — any token presented and rejected, including a garbage one, with `error.details.reason` (on the customer surface: `token_not_valid` — expired or unreadable, the only one a refresh fixes; `bad_header`, `wrong_token_kind` — e.g. a staff token, `session_revoked`, `session_expired`, `session_mismatch`, `account_blocked`, `session_stale`; the customers module's contract §3 is authoritative); `PERMISSION_DENIED` (403) — authenticated but not an administrator, on `admin/…` only.
- **Domain error statuses:** `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` and `ORDERS_CHECKOUT_PRICE_CHANGED` return **409 Conflict** (the request was fine; the world changed — re-render and retry deliberately); `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` returns **403**; every other `ORDERS_*` code returns **400**, and so do the `PROMOTIONS_COUPON_*` refusal codes the cart coupon endpoint returns (defined by the promotions module, its contract §7). Missing records return the generic `NOT_FOUND` (404).
- **Ownership scoping:** on the customer surface every id-addressed record (cart line, order) is looked up **within the calling customer's records only** — another customer's record returns `NOT_FOUND` (404), never 403. Do not treat a 404 as proof of non-existence.
- **Write statuses:** creates (cart add, checkout, staff placement, payment fact) return **201**; updates/actions (quantity, cancel, return, fee, transition) return **200**; the delete returns **200** with a confirmation `message` (never 204). Cancel, return, fee, and transition responses carry the **full refreshed order detail** — re-render from the response, no follow-up GET needed.
- **Pagination:** exactly two endpoints paginate — "my orders" and the staff queue: `?page=` / `?page_size=` (default 20, max 100); paginated `data` is a **bare array** with `meta` carrying `count`, `page`, `page_size`, `next`, `previous`. Every other response is a single object (the cart is one object wrapping its items), except `public/bestsellers/`, whose `data` is a bare, unpaginated array.
- **Throttling:** project defaults (1000/hour authenticated) on the customer and staff surfaces; checkout adds `orders_checkout` (20/minute). `public/bestsellers/` uses the storefront's `storefront_read` scope (120/minute/IP — the same bucket as the inventory storefront's reads, so the two share one budget per IP), which replaces the 100/hour anonymous default; a successful response carries `Cache-Control: public, max-age=60`. A trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
- **IDs:** UUID strings. The `order_number` (`MW-<year>-<six digits>`, e.g. `MW-2026-000042`) is the human-facing handle. Its year is the Gregorian year in Nepal time. Endpoints are addressed by UUID, except the two number lookups — staff `admin/by-number/<order_number>/` and the customer's own `mine/by-number/<order_number>/` — which resolve a number to the same detail as the UUID route.
- **Times:** ISO 8601 UTC. User-facing dates additionally carry a Bikram Sambat twin object `{ year, month, day, month_name, display }` (English month names): `placed_at_bs`, `delivered_at_bs`, `closed_at_bs`, and `created_at_bs` on each timeline entry. A `_bs` twin is `null` whenever its Gregorian source is null.
- **Amounts:** decimal strings with 2 places (`"250000.00"`), NPR throughout (no currency field). Displayed prices are **VAT-inclusive**; `vat_amount` is the extracted 13/113 share of `subtotal − discount_amount` (what the goods were actually sold for) — an informational invoice line, not tax accounting. `grand_total = subtotal − discount_amount + delivery_fee`; `discount_amount` is `"0.00"` on an order without a coupon.
- **List/search/filter/order params:**
  - My orders (newest first, fixed; all filters combine): `?status=` (one `Order.status` value), `?date_from=` / `?date_to=` (`YYYY-MM-DD`, Nepal-time days of placement, `date_to` inclusive), `?fiscal_year=` (`YYYY/YY`, e.g. `2082/83`), `?page=`/`?page_size=`.
  - Staff queue (newest first, fixed; all filters combine):
    - `?status=`: any `Order.status` value (the queue tabs).
    - `?payment_status=`: any `Order.payment_status` value.
    - `?q=`: case-insensitive substring over order number, customer email or customer name.
    - `?variant=<uuid>`: orders with a line of that variant.
    - `?product=<uuid>`: orders with a line of any variant of that product. An order appears once however many lines match.
    - `?date_from=`/`?date_to=`: `YYYY-MM-DD`, inclusive, Nepal-time days on the placement time.
    - `?fiscal_year=`: `YYYY/YY`, e.g. `2082/83`, the whole Nepali fiscal year.
    - `?page=`/`?page_size=`.
    - Any invalid value is a `VALIDATION_ERROR` with per-field `details`.

## 4. Models

**CartItem** — `{ id, variant, product_name, product_slug, category_slug, primary_image?:json, sku, variant_suffix, unit_price, regular_price, deal?:json, quantity, line_total, is_available, unavailable_reason?:[enum], available_quantity? }`
- Prices and availability are **live** (nothing is locked in a cart — they lock at placement). `variant` is the inventory variant UUID; `primary_image` is `{ url, alt_text }` (a relative inventory media path) or null.
- `is_available` is false exactly when `unavailable_reason` is set: `inactive` (the variant was withdrawn — remove the line), `unpublished` (the product left the storefront: unpublished, or its brand, category or department was deactivated — remove the line), `insufficient_stock` (lower the quantity), checked in that order.
- `unit_price` is what the line would be charged now: the **deal price** while the variant is in a live campaign (and the deal is below the regular price), otherwise the regular price. `regular_price` is the variant's regular price — equal to `unit_price` when there is no deal; show it struck through when they differ. `deal` is the inventory module's **Deal** `{ campaign, code, price, ends_at, ends_at_bs }` (`code` is the offer code, `ends_at` drives the countdown) or null. `line_total = unit_price × quantity`. A deal can start or end while the cart sits — that is why checkout requires `expected_total`.
- `available_quantity` is a number only with `insufficient_stock`: how many can be ordered now ("only 3 left"). It is null otherwise — stock counts are not shown for lines that fit.

**Cart** — `{ items:[CartItem], total, orderable_total, coupon?:json, discount, payable_total }`
- `total` is the live sum over **all** lines, including currently unavailable ones. `orderable_total` sums only the available lines. An empty cart's totals are `"0.00"`.
- `coupon` is null when no code is on the cart, else the promotions module's **Coupon on a cart** `{ code, is_applicable, reason?, message?, amount_needed? }` (its contract §4), evaluated live against the orderable lines (lines with `is_available: false` do not count, toward the minimum spend or anything else). A line is "on a deal" exactly when its `deal` is not null. With no orderable line that is not on a deal — including an empty cart, which keeps its code — it shows `is_applicable: false` with `PROMOTIONS_COUPON_NOTHING_ELIGIBLE` (or an earlier refusal such as `PROMOTIONS_COUPON_EXPIRED`, checked first). A code stays on the cart when it stops applying (it expired, the cart fell below the minimum spend): `is_applicable` is then false, `reason` is the `PROMOTIONS_COUPON_*` code and `message` the sentence to show.
- `discount` is what the coupon takes off now (`"0.00"` when there is none or it does not apply). It comes only off lines **not on a deal**. `payable_total = orderable_total − discount` — what checkout charges before any delivery fee, and the value to send as checkout's `expected_total`.

**OrderItem** — `{ id, variant, product, product_slug, primary_image?:json, product_name, variant_suffix, sku, unit_price, regular_unit_price, campaign_name, campaign_code, quantity, line_total, discount_amount }`
- A frozen snapshot at placement — catalogue edits never touch the name, price or quantity. `variant` still links to the live inventory variant; `product`, `product_slug` and `primary_image` are read live through it, so a line can link to its product page and show a picture. They appear on both the customer and staff views.
- `unit_price` is the price charged (the deal price when a campaign deal applied at placement); `regular_unit_price` is the regular price at placement (equal to `unit_price` without a deal); `campaign_name` and `campaign_code` name the campaign whose deal priced the line, `""` when none. All frozen.
- `discount_amount` is this line's share of the order's coupon discount, `"0.00"` when none (always on a deal line). `line_total` stays before the discount; the shares add up exactly to the order's `discount_amount`. Each eligible line gets the discount × its `line_total` ÷ the eligible lines' total, rounded **down** to the paisa; the paisa left over go one each to the lines with the largest rounding remainders (ties: the earlier line). `vat_amount` is rounded half up to the paisa.

**TimelineEntry** — `{ from_status, to_status, actor_type:[enum], actor_label, note, created_at, created_at_bs?:json }`
- The customer-visible tracking timeline, oldest first. The opening (placement) row has an empty `from_status`. `actor_label` is the customer's email on a `customer` row; on a `staff` row the customer sees `"Store"`, and only the staff order detail carries the staff username. `note` carries transition reasons (customer-visible). Every row is a status change: a delivery-fee change writes no row (since 2026-12-09); the new figures are on the order itself (`delivery_fee`, `grand_total`) and the shopper is emailed.

**OrderRow** — `{ id, order_number, status:[enum], payment_status:[enum], grand_total, item_count, placed_at, placed_at_bs:json }`

**OrderDetail** — OrderRow plus `{ channel:[enum], shipping_address:json, billing_address?:json, subtotal, coupon_code, discount_amount, vat_amount, delivery_fee, customer_note, delivered_at?, delivered_at_bs?:json, closed_at?, closed_at_bs?:json, items:[OrderItem], timeline:[TimelineEntry], amount_paid }`
- The customer's view. `shipping_address` is the placement-time snapshot `{ label, recipient_name, phone, street, city, district, landmark }`; `billing_address` null means "same as shipping". `amount_paid` is the net sum of payment facts (a decimal string) — individual payment records, `staff_note`, and the placing staff member are **never** exposed to customers.
- `subtotal` = Σ `line_total` over the order's lines (each at the price charged, deal price included), before the coupon. `item_count` (on OrderRow) is the number of lines, not units.
- `coupon_code` is the coupon the order was placed with (`""` when none) and `discount_amount` what it took off; both are frozen at placement. Show the discount as its own line between subtotal and delivery.

**OrderAdminRow** — OrderRow plus `{ customer?, customer_email?, customer_name?, channel:[enum], amount_paid, balance_due, delivered_at?, delivered_at_bs?:json }`
- `customer`, `customer_email` and `customer_name` are null only on a walk-in sale placed without a customer.
- `amount_paid` is the net of all payment facts, with refunds subtracted. `balance_due` = `grand_total − amount_paid`. It is negative when overpaid, and it stays as computed on cancelled or returned orders: read `status` before treating it as money owed.
- `delivered_at` is set when the order was delivered, so ageing can count from delivery.

**OrderAdminDetail** — OrderDetail plus `{ customer?, customer_email?, customer_name?, customer_phone?, staff_note, placed_by_username?, payments:[PaymentRecord] }`
- `placed_by_username` is null for online (customer-placed) orders.
- `customer_phone` is the customer account's phone, which may be empty. It can differ from `shipping_address.phone`, the recipient's. All `customer*` fields are null on a walk-in sale without a customer.

**PaymentRecord** — `{ id, amount, method:[enum], reference, reverses?, note, recorded_by_username?, created_at }`
- Append-only facts; a **negative** `amount` is a refund. Corrections are compensating records, never edits.
- `reverses` is the id of the positive payment this negative record undoes, or null for an unlinked refund or correction. `note` is free text (≤ 500).

**CheckoutRequest (input only)** — send `{ address, expected_total, billing_address?, customer_note? }`
- `address` is an id from the caller's own address book (customers module). `expected_total` is **required**: the cart `payable_total` the client last displayed — if live prices or the coupon's discount drifted, checkout refuses with the current total so the shopper re-confirms.

**PlaceRequest (input only, staff)** — send `{ customer?, channel, items:[{ variant, quantity }], shipping_address:AddressPayload, customer_note? }`
- `channel` must be `phone` or `walk_in`. `customer` may be omitted or null **only** when `channel` is `walk_in` (a counter sale with no customer record). `AddressPayload` is the inline snapshot shape `{ recipient_name, phone, street, city, district, label?, landmark? }` — staff type what the caller dictates; the customer's saved address book is not consulted.

**TransitionRequest (input only, staff)** — send `{ to_status, note? }`

**FeeRequest (input only, staff)** — send `{ delivery_fee, note? }`

**PaymentRequest (input only, staff)** — send `{ amount, method, reference?, reverses?, note? }`
- `reverses` links a refund to the payment it undoes. See Payment facts in §7 for the rules.

**StaffNoteRequest (input only, staff)** — send `{ staff_note }` (≤ 500; empty string clears it)

**Report conventions (every `admin/reports/…` shape):**
- **Revenue** is the sum of order-line totals **less each line's coupon share** (`line_total − discount_amount`: VAT-inclusive, net of coupons, **excluding delivery fees**) over orders that are **not** `cancelled` or `returned`. **Discount** (trading report) is the coupon discounts under the same rule. It does not match the promotions ledger's `discount_given`, which keeps a returned order's discount and counts only cancellations as given back. **Units** are the sum of line quantities under the same rule.
- Both are bucketed by the **Nepal-time day the order was placed**. A later cancellation removes an order's figures from every day it counted in.
- A window is the last `days` Nepal-time days, today included. Money is a decimal string. BS twins follow the §3 shape.

**ReportWindow** — `{ date_from, date_to, date_from_bs:json, date_to_bs:json, days }`
- `date_from`/`date_to` are `YYYY-MM-DD` Nepal-time days, both inclusive.

**TradingReport** — ReportWindow plus `{ series:[{ date, date_bs:json, revenue, discount, orders, units }], today:DayFigures, yesterday:DayFigures, by_channel:[{ channel:[enum], orders, revenue }] }`
- `series` has exactly `days` entries, oldest first, with zeros on days without sales.
- `by_channel` always lists all three channels.
- **DayFigures** — `{ revenue, discount, orders, units, average_order?, stock_at_risk?, product_views }`
  - `average_order` = revenue ÷ orders, null when there were no orders.
  - `stock_at_risk` on `today` is the **current** count of active variants of published products at or below their low-stock threshold. On `yesterday` it is that day's closing count, taken by a daily snapshot late in the evening (Nepal time). It is `null` on `yesterday` only when no snapshot was taken that day.
  - `product_views` counts product-page opens on that Nepal-time day, **signed in or not** (the storefront's view beacon, `inventory.storefront.record_view`). No visitor identity is kept, so it is a count of opens, not of people.

**TopSellersReport** — ReportWindow plus `{ rows:[{ variant, sku, product, product_name, units, revenue }] }`
- Ordered by units, then revenue. `sku`/`product_name` are the **current** catalogue values.

**OrdersSummary** — `{ orders_by_status:json, orders_by_payment_status:json, owed_total, owed_orders }`
- Both maps carry every enum value, with zero when there are no orders.
- `owed_total` = Σ(`grand_total` − net payments) over orders that are `unpaid` or `partial` and not `cancelled`/`returned`. `owed_orders` counts them.

**ProductSalesReport** — ReportWindow plus `{ rows:[{ product, units, revenue }] }`
- One row per requested product, in request order, with zeros when it did not sell.

**ProductStats** — `{ product, windows:[{ days, units, revenue }], last_sold_at?, last_sold_at_bs?:json }`
- `windows` holds the 14- and 30-day figures. `last_sold_at` is the placement time of its newest kept (not cancelled or returned) order, or null.

**BrandSalesReport** — ReportWindow plus `{ rows:[{ brand, brand_name, units, revenue }] }`
- Only brands with sales in the window, highest revenue first.

**CustomerStats** — `{ customer, order_count, total_spent, last_order_at?, last_order_at_bs?:json }`
- `order_count`/`total_spent` follow the revenue rule, so cancelled and returned orders are excluded. `last_order_at` is the customer's newest order of **any** status. Walk-in sales without a customer belong to no one.

### Worked examples

`POST /api/v1/orders/checkout/` → 201, **OrderDetail** (as `data`) — placed from the cart below with the promotions module's `DASHAIN10` (10%, capped at Rs. 5000):

```json
{
  "id": "b4a1c2d3-e5f6-4a70-8b1c-2d3e4f5a6b7c",
  "order_number": "MW-2026-000042",
  "status": "pending",
  "payment_status": "unpaid",
  "grand_total": "245000.00",
  "item_count": 1,
  "placed_at": "2026-12-09T08:30:00Z",
  "placed_at_bs": { "year": 2083, "month": 8, "day": 23, "month_name": "Mangsir", "display": "2083 Mangsir 23" },
  "channel": "online",
  "shipping_address": { "label": "Home", "recipient_name": "Sita Sharma", "phone": "98XXXXXXXX", "street": "Baluwatar-4", "city": "Kathmandu", "district": "Kathmandu", "landmark": "" },
  "billing_address": null,
  "subtotal": "250000.00",
  "coupon_code": "DASHAIN10",
  "discount_amount": "5000.00",
  "vat_amount": "28185.84",
  "delivery_fee": "0.00",
  "customer_note": "Ring the bell",
  "delivered_at": null,
  "delivered_at_bs": null,
  "closed_at": null,
  "closed_at_bs": null,
  "items": [
    { "id": "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b", "variant": "3f8e2a10-6c1d-4b7a-9e52-8d4f0a1b2c3d", "product": "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a", "product_slug": "zephyrus-g14", "primary_image": { "url": "/api/v1/inventory/images/a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c/file/", "alt_text": "Zephyrus G14 front" }, "product_name": "Zephyrus G14", "variant_suffix": "16GB / 1TB", "sku": "ZEP-G14-16", "unit_price": "250000.00", "regular_unit_price": "250000.00", "campaign_name": "", "campaign_code": "", "quantity": 1, "line_total": "250000.00", "discount_amount": "5000.00" }
  ],
  "timeline": [
    { "from_status": "", "to_status": "pending", "actor_type": "customer", "actor_label": "sita@example.com", "note": "", "created_at": "2026-12-09T08:30:00Z", "created_at_bs": { "year": 2083, "month": 8, "day": 23, "month_name": "Mangsir", "display": "2083 Mangsir 23" } }
  ],
  "amount_paid": "0.00"
}
```

`GET /api/v1/orders/cart/` → 200, **Cart** (as `data`):

```json
{
  "items": [
    { "id": "7c1d2e3f-4a5b-4c6d-8e9f-0a1b2c3d4e5f", "variant": "3f8e2a10-6c1d-4b7a-9e52-8d4f0a1b2c3d", "product_name": "Zephyrus G14", "product_slug": "zephyrus-g14", "sku": "ZEP-G14-16", "category_slug": "laptops", "primary_image": { "url": "/api/v1/inventory/images/a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c/file/", "alt_text": "Zephyrus G14 front" }, "variant_suffix": "16GB / 1TB", "unit_price": "250000.00", "regular_price": "250000.00", "deal": null, "quantity": 1, "line_total": "250000.00", "is_available": true, "unavailable_reason": null, "available_quantity": null }
  ],
  "total": "250000.00",
  "orderable_total": "250000.00",
  "coupon": { "code": "DASHAIN10", "is_applicable": true, "reason": null, "message": null, "amount_needed": null },
  "discount": "5000.00",
  "payable_total": "245000.00"
}
```

## 5. Enums

- `Order.status`: `pending` | `confirmed` | `processing` | `shipped` | `delivered` | `cancelled` | `return_requested` | `returned`
- `Order.payment_status`: `unpaid` | `partial` | `paid` | `refunded` — derived server-side from payment facts vs `grand_total`, never sent by a client
- `Order.channel`: `online` | `phone` | `walk_in` — `online` only via checkout; `phone`/`walk_in` only via staff placement
- `PaymentRecord.method`: `cash` | `bank_transfer` | `cod` | `other`
- `TimelineEntry.actor_type`: `customer` | `staff` | `system`
- `CartItem.unavailable_reason`: `inactive` | `unpublished` | `insufficient_stock` (null when the line can be ordered)
- Add-to-cart `mode`: `set` (default) | `increment`
- Reorder `skipped[].reason`: `inactive` | `unpublished`

**The status machine** (the transition endpoint accepts only these edges; "customer" edges may also be driven by staff, "staff" edges are staff-only):
- `pending` → `confirmed` (staff) | `cancelled` (customer)
- `confirmed` → `processing` (staff) | `cancelled` (customer)
- `processing` → `shipped` (staff) | `cancelled` (staff)
- `shipped` → `delivered` (staff — stamps `delivered_at`)
- `delivered` → `return_requested` (customer — only within 3 days of `delivered_at`; staff at any time)
- `return_requested` → `returned` (staff) | `delivered` (staff — the return request is rejected; the order stands, `delivered_at` unchanged)

Entering `cancelled` or `returned` restores every line's stock (inventory module) and re-derives `payment_status`. `payment_status` derivation: net payments ≤ 0 with prior payments on a cancelled/returned order → `refunded`; net ≤ 0 otherwise → `unpaid`; net < `grand_total` → `partial`; else `paid`.

## 6. Dependency order

- A cart needs a signed-in customer `(customers module)` — the cart itself is created lazily on the first add
- A cart line needs an active variant on a product that is **on the storefront** — published, under an active brand, category and department `(inventory module)` — variant UUIDs come from the inventory storefront's product detail
- A cart coupon needs a non-empty cart and a published coupon code `(promotions module)` — staff create coupons there
- Checkout needs a non-empty cart **and** an address in the caller's address book `(customers module)`
- A staff-placed order needs an existing, not blocked, not deleted customer id `(customers module)` and variant ids `(inventory module)` — no cart involved
- Transitions, the delivery fee, and payment facts need an existing order at the right status (see the machine in §5)
- A `refunded` payment status needs both a cancelled/returned order **and** a negative payment fact bringing the net to ≤ 0
- The by-number detail (`mine/by-number/<order_number>/`) needs an order of the caller's — placed at checkout or by staff for them — and its number
- The public bestsellers need nothing; they fill as orders are placed for storefront products

**Start here:** anonymous, `GET /api/v1/orders/public/bestsellers/`; as a shopper, `POST /api/v1/orders/cart/items/` then `POST /api/v1/orders/checkout/`. As staff, `GET /api/v1/orders/admin/?status=pending`.

## 7. Endpoints

### Cart — `/api/v1/orders/cart/`, `…/cart/items/`

**Use it when:** the cart screen — line items with quantity steppers, availability and price warnings, totals preview.
**Methods:**
- `GET /api/v1/orders/cart/` — the caller's cart with live prices and availability (permission: `orders.cart.read`, risk: low)
- `POST /api/v1/orders/cart/items/` — add a variant, or set / raise its quantity if already carted (permission: `orders.cart_item.create`, risk: low)
- `DELETE /api/v1/orders/cart/items/` — empty the whole cart (permission: `orders.cart.clear`, risk: low)
- `PATCH /api/v1/orders/cart/items/<id>/` — set a line's quantity (permission: `orders.cart_item.update`, risk: low)
- `DELETE /api/v1/orders/cart/items/<id>/` — remove a line (permission: `orders.cart_item.delete`, risk: low)
**Send (create/update):**
- add: `variant` (UUID — from the product page, or a ProductCard's `default_variant` in the inventory module), `quantity` (1–20), `mode` (optional: `set`, the default, or `increment`)
- update: `quantity` (1–20)
**Returns:** Cart (GET, and clear — the now-empty cart, which keeps any coupon code) | CartItem (add 201, update 200); line delete returns a message-only envelope.
**Requires state:** a valid customer access token. Add: the variant exists, is active, and its product is on the storefront — `published`, under an active brand, category and department `(inventory module)`. Update/delete: the line belongs to the caller (else 404). Clear: none beyond the token (an empty cart clears fine).
**Side effects:** the first add creates the caller's cart row. Adding an already-carted variant **sets** its quantity to the sent value with `mode: set`, or **adds** to it with `mode: increment` — two tabs incrementing at once both count — and still returns 201. An add or quantity change made while a checkout of the same cart is running waits for it: an added line then stays in the emptied cart; a quantity change to a line that checkout ordered gets `NOT_FOUND`. Clear deletes every line of the caller's cart. Nothing is reserved — cart lines never hold stock or lock prices.
**Notes:**
- Re-fetch the cart before checkout: `is_available` and `unit_price` are live and may have changed since lines were added — including a deal starting or ending.
- When `deal` is set, show `unit_price` as the price, `regular_price` struck through, and a countdown to `deal.ends_at`.
- Show each unavailable line's `unavailable_reason` (and `available_quantity` when stock is short); show `payable_total` as what the shopper will pay once those are fixed (`orderable_total` less the coupon `discount`).
- When `coupon.is_applicable` is false, show `coupon.message` under the code field and leave the code in place — it applies again by itself once its condition holds (e.g. the cart reaches the minimum spend).
- Use `mode: increment` for a product page's "Add to cart" button — no need to read the cart first.
**Errors:**
- `ORDERS_CART_ITEM_UNAVAILABLE` (400) — the variant is inactive or its product is off the storefront (`details.sku`); drop or flag the line.
- `ORDERS_CART_QUANTITY_INVALID` (400) — quantity outside 1–20, including an increment that would pass 20 (nothing changes); clamp the stepper.
- `VALIDATION_ERROR` (400) — an unknown `mode`.
- `NOT_FOUND` (404) — no such variant (add) / not the caller's line (update, delete) / a line a checkout in another tab has just ordered (update) — re-fetch the cart.

### Cart coupon — `/api/v1/orders/cart/coupon/`

**Use it when:** the coupon-code field on the cart or checkout screen — apply a code the shopper typed, or take it off.
**Methods:**
- `POST /api/v1/orders/cart/coupon/` — put a code on the cart (permission: `orders.cart.apply_coupon`, risk: medium)
- `DELETE /api/v1/orders/cart/coupon/` — take the code off (permission: `orders.cart.remove_coupon`, risk: low)
**Send (create/update):**
- apply: `code` (≤ 40; matched ignoring letter case and surrounding spaces)
**Returns:** Cart (200, both) — re-render the totals from it.
**Requires state:** a valid customer access token. Apply: the cart has at least one line, and the code passes every promotions check against the cart's orderable lines now `(promotions module)`. Remove: none beyond the token (removing when there is no code is fine).
**Side effects:** apply stores the code on the caller's cart, replacing any code already there — one code per cart. Nothing is reserved: a use is spent only when checkout places the order. Remove clears the code.
**Notes:**
- A coupon never takes money off a line on a deal: the discount is computed on, and split over, the orderable lines not on a deal.
- The code stays on the cart while the shopper keeps shopping; each cart read re-evaluates it (Cart `coupon`). It is cleared when an order is placed with it.
**Errors:**
- `ORDERS_CART_EMPTY` (400) — apply on an empty cart.
- `PROMOTIONS_COUPON_UNKNOWN`, `PROMOTIONS_COUPON_NOT_STARTED`, `PROMOTIONS_COUPON_EXPIRED`, `PROMOTIONS_COUPON_EXHAUSTED`, `PROMOTIONS_COUPON_ALREADY_USED`, `PROMOTIONS_COUPON_NOTHING_ELIGIBLE`, `PROMOTIONS_COUPON_MIN_SPEND` (400) — the code does not apply; show `error.message` under the field. `error.details.code` repeats the sentence as a one-item list; `PROMOTIONS_COUPON_MIN_SPEND` adds `error.details.amount_needed` (one-item list: how much more, in rupees, of items not on a deal) — §3 shows the envelope. Note that the Cart's `coupon.amount_needed` is a plain string. The meanings are in the promotions module's contract §7. Nothing is stored on a refusal.
- `VALIDATION_ERROR` (400) — `code` missing, blank or longer than 40.

### Checkout — `/api/v1/orders/checkout/`

**Use it when:** the checkout screen's place-order action, after the shopper picked an address from their book.
**Methods:**
- `POST /api/v1/orders/checkout/` — turn the cart into an order (permission: `orders.order.checkout`, risk: high)
**Send (create/update):**
- `address` (UUID from the caller's address book); `expected_total` (**required** — the cart `payable_total` the client last displayed); `billing_address` (optional UUID from the same book — omitted, `null`, or the same id as `address` means "same as shipping"); `customer_note` (optional, ≤ 500)
**Returns:** 201 OrderDetail at `status: "pending"` — the confirmation screen renders straight from it (`order_number` is the headline).
**Requires state:** a valid customer access token; the customer's **email is verified** `(customers module)`; a non-empty cart whose every line is still orderable (variant active, product on the storefront `(inventory module)`); the address belongs to the caller `(customers module)`; every line's live stock covers its quantity `(inventory module)`.
**Side effects:** one transaction — an order number is allocated (`MW-<year>-<seq>`), prices (each line at its live deal price when one applies, with the regular price and campaign beside it) and the chosen address are snapshotted into the order, **stock is consumed line-by-line in the inventory ledger** (reference = the order number) `(inventory module)`, the opening timeline row is written, an `order_placed` activity event lands in the customer's timeline `(customers module)`, an order confirmation email is queued `(notifications module)`, and **the ordered lines are removed from the cart**. With an applicable coupon on the cart, the order records its `coupon_code` and `discount_amount` and each line's share, one use is written to the coupon's ledger `(promotions module)`, and the code is cleared from the cart; a code the cart already showed as `is_applicable: false` is ignored — the order is placed without it at that `payable_total` — and stays on the cart. A code that applied when the cart was read but no longer does changes the total, so checkout refuses with `ORDERS_CHECKOUT_PRICE_CHANGED`; its `details.current_total` does not say whether a price or the coupon moved — re-read the cart (a line added from another tab while checkout ran is not ordered and stays). A different billing address is snapshotted into `billing_address`. On any failure nothing at all happens — no partial orders, no partial stock.
**Notes:**
- Always send `expected_total` (the cart's displayed `payable_total`): a change between render and click — a regular price edit, a deal starting or ending, or the coupon ceasing to apply (expired, unpublished, or its last use taken by another order) — surfaces as a 409 with `details.current_total` instead of a silently different bill. Omitting it is a `VALIDATION_ERROR`.
- **A double submission cannot create two orders.** The cart is locked for the duration of placement, so the second of two concurrent requests finds the cart already emptied and returns `ORDERS_CART_EMPTY` (400). Treat that code as "the order probably went through" — re-fetch `/api/v1/orders/mine/` before telling the shopper anything failed. Disabling the button on submit is still the right client behaviour.
- Rate limited at **20/minute** per customer; exceeding it returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
- `channel` is always `online` here. `billing_address` is null unless a different address from the book was sent.
**Errors:**
- `ORDERS_PLACE_CUSTOMER_INACTIVE` (400) — the account was blocked or deleted while this request was in flight; nothing was placed.
- `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` (403) — checked before the cart; send the shopper to verify their email (a verification link, a login code or a password reset verifies it — customers module), then retry.
- `ORDERS_CART_EMPTY` (400) — nothing to place; return to the cart. Also returned to the loser of a duplicate submission — see Notes.
- `ORDERS_CHECKOUT_ADDRESS_INVALID` (400) — the address (or `billing_address`, then `details.billing_address` is set) is not in the caller's book; re-open the picker.
- `ORDERS_CART_ITEM_UNAVAILABLE` (400) — a line's variant was withdrawn or its product left the storefront (`details.sku`); flag it in the cart.
- `VALIDATION_ERROR` (400) — `expected_total` or `address` missing or malformed (`details` names the field).
- `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (409) — a line needs more than is in stock (`details.sku`): either the cart already showed it as `insufficient_stock` (checked before the total, so this comes first) or it lost a stock race during placement. Nothing was placed — lower the quantity or remove the line.
- `ORDERS_CHECKOUT_PRICE_CHANGED` (409) — live total ≠ `expected_total`; show the diff from `details.current_total` and let the shopper re-confirm.

### My orders — `/api/v1/orders/mine/`

**Use it when:** the "my orders" list with status chips, and the order-detail screen with the tracking timeline, items, totals, and payment state.
**Methods:**
- `GET /api/v1/orders/mine/` — the caller's orders, newest first, paginated; `?date_from=`, `?date_to=` (`YYYY-MM-DD`, Nepal-time days of placement, `date_to` inclusive) and `?fiscal_year=` (`2082/83`), and `?status=` (one order status), combinable (permission: `orders.order.list_own`, risk: low)
- `GET /api/v1/orders/mine/<id>/` — one own order in full (permission: `orders.order.read_own`, risk: low)
- `GET /api/v1/orders/mine/by-number/<order_number>/` — the same OrderDetail, addressed by the number on the confirmation page and in order emails (`MW-2026-000042`); the whole path segment must equal the number, ignoring letter case (permission: `orders.order.read_own_by_number`, risk: low)
**Send (create/update):** none.
**Returns:** paginated list[OrderRow] | OrderDetail.
**Requires state:** a valid customer access token; detail (by id or number) requires the order to belong to the caller (else 404).
**Side effects:** none.
**Notes:**
- Render the timeline from `timeline` (oldest first); `placed_at_bs`/`delivered_at_bs`/`created_at_bs` carry the BS calendar rendering for a Nepali audience.
- Payment state on this surface is `payment_status` plus the net `amount_paid` — individual payment records are staff-only.
- Order lines link to the product page by `product_slug` and show `primary_image`.
**Errors:**
- `VALIDATION_ERROR` (400) — a malformed date or fiscal year, `date_to` before `date_from`, or an unknown `status`; one key per bad parameter in `details`.
- `NOT_FOUND` (404) — unknown id or number (anything not shaped like `MW-2026-000042` is simply not found — never a 400), or another customer's order.

### Bestsellers — `/api/v1/orders/public/bestsellers/` — **PUBLIC**

**Use it when:** the storefront home page's "Bestsellers" strip.
**Methods:**
- `GET /api/v1/orders/public/bestsellers/?days=&limit=` (permission: `orders.bestseller.list`, risk: low)
**Send (create/update):** none. Query params:
- `days`: 1–90, default 30 — the last N Nepal-time days, today included. Absent or empty (`?days=`) means the default.
- `limit`: 1–24, default 12. Absent or empty means the default.
- Other query parameters are ignored.
**Returns:** list[ProductCard] — the inventory module's public ProductCard (its integration contract §4; `availability` and other enums in its §5), best seller first. Not paginated. Every card is a storefront product, which always has an active variant, so `default_variant` is set.
**Requires state:** none — anonymous. At least one sale in the window, or the list is empty.
**Side effects:** none.
**Notes:**
- Ranked by units sold (most first), then revenue (highest first), then product id (ascending — arbitrary but stable). Units of every variant of a product add up. Revenue is the VAT-inclusive line total less its coupon share, delivery fee excluded.
- A sale is a line of any order in the window, whatever its channel (online, phone, walk-in) and status — `pending` and `return_requested` included — except `cancelled` and `returned` orders. It counts from the moment the order is placed. This is the staff sales reports' rule (§4).
- Products the storefront does not show right now (unpublished, or under an inactive brand, category or department) are skipped **before** the `limit` is applied, so the next seller takes their place. The list is shorter than `limit` only when fewer products sold in the window.
- No unit, revenue or order figure is returned — only the rank order. Hide the strip when `data` is `[]`.
- Cached for 60 seconds (§3).
**Errors:**
- `VALIDATION_ERROR` (400) — `days` or `limit` outside its range or not a whole number (key `days` / `limit`).

### Reorder — `/api/v1/orders/mine/<id>/reorder/`

**Use it when:** the "Buy again" button on an order-detail screen.
**Methods:**
- `POST /api/v1/orders/mine/<id>/reorder/` — put the order's lines back in the cart (permission: `orders.order.reorder`, risk: low)
**Send (create/update):** no body.
**Returns:** Cart plus `skipped: [ { variant, product_name, reason:[enum] } ]` — the lines not added; message `"Added to your cart."`.
**Requires state:** a valid customer access token; the order belongs to the caller (any status).
**Side effects:** each line whose variant is still active on a product that is on the storefront `(inventory module)` is added to the cart, its ordered quantity **on top of** anything already carted, capped at 20. Withdrawn lines (`inactive`) and lines whose product left the storefront (`unpublished`) are skipped and listed. Stock is not reserved; an out-of-stock line is carted and shows `insufficient_stock`. Prices are today's, not the old order's.
**Notes:**
- Open the cart screen from the returned Cart; tell the shopper about any `skipped` lines.
**Errors:**
- `NOT_FOUND` (404) — unknown id or another customer's order.

### Cancel & request return — `/api/v1/orders/mine/<id>/cancel/`, `…/return/`

**Use it when:** the cancel button on the order detail (visible while `pending`/`confirmed`) and the request-return action on a delivered order.
**Methods:**
- `POST /api/v1/orders/mine/<id>/cancel/` — cancel while still cancellable (permission: `orders.order.cancel`, risk: medium)
- `POST /api/v1/orders/mine/<id>/return/` — ask for a return of a delivered order (permission: `orders.order.request_return`, risk: medium)
**Send (create/update):**
- either: `reason` (optional, ≤ 255 — appears in the customer-visible timeline)
**Returns:** OrderDetail with the new status (`cancelled` / `return_requested`).
**Requires state:** the order belongs to the caller. Cancel: status is `pending` or `confirmed` (a `processing` order can only be cancelled by staff; later states not at all). Return: status is `delivered` **and** at most 3 days have passed since `delivered_at` (owner decision 2026-09-27; 3 days since 2026-12-08; the window never restarts, even after a rejected return).
**Side effects:** cancel restores every line's stock in the inventory ledger (reference = the order number) `(inventory module)`, gives the coupon use back when the order had one (a reversal in the coupon's ledger, so the shopper can use the code again) `(promotions module)`, stamps `closed_at`, re-derives `payment_status`, and writes a timeline row. Request-return only moves the status and writes the timeline row — stock and refund happen when staff complete the return. Both email the customer a confirmation (with the reason) `(notifications module)`.
**Notes:**
- Show the cancel button only while `pending`/`confirmed`; afterwards route the shopper to support (staff can still cancel through fulfilment).
- A refund is not automatic: `payment_status` becomes `refunded` only after staff record the negative payment fact.
**Errors:**
- `ORDERS_ORDER_TRANSITION_INVALID` (400) — the order moved on (e.g. shipped before the cancel landed); refresh the detail.
- `ORDERS_ORDER_TRANSITION_FORBIDDEN` (400) — the order is `processing`, where cancellation is staff-only; show the support path.
- `ORDERS_RETURN_WINDOW_CLOSED` (400) — return only: more than 3 days since `delivered_at`; hide the return action past `delivered_at` + 3 days and show the support path.
- `NOT_FOUND` (404) — unknown id or another customer's order.

### Fulfilment queue & staff placement — `/api/v1/orders/admin/`

**Use it when:** the staff order-queue board (status tabs, payment badges, search) and the "new phone/walk-in order" form.
**Methods:**
- `GET /api/v1/orders/admin/` — the queue: `?status=`, `?payment_status=`, `?q=`, `?variant=`, `?product=`, `?date_from=`, `?date_to=`, `?fiscal_year=` (§3), paginated, newest first (permission: `orders.order.list`, risk: medium)
- `POST /api/v1/orders/admin/` — place an order on a customer's behalf (permission: `orders.order.place`, risk: high)
**Send (create/update):**
- place: `customer` (UUID; optional only for `walk_in`), `channel` (`phone` | `walk_in`), `items` (non-empty list of `{ variant, quantity }`), `shipping_address` (inline AddressPayload), `customer_note` (optional)
**Returns:** paginated list[OrderAdminRow] | 201 OrderAdminDetail at `status: "pending"`.
**Requires state:** an administrator (`is_staff`) token. Place: the customer exists when given and is neither blocked nor deleted `(customers module)`, and is given unless `channel` is `walk_in`; every variant exists, is active, on a product that is on the storefront, with sufficient stock `(inventory module)`.
**Side effects:** placement runs the same one-transaction core as checkout — order number, snapshots, per-line stock consumption `(inventory module)`, opening timeline row (actor staff), and the customer's `order_placed` activity event `(customers module)`. A walk-in sale without a customer writes no activity event. Every placement also records the staff actor as the placer and emits one central audit event `(audit module)`, and emails the customer an order confirmation if their email is verified `(notifications module)`. No cart is involved and no price-drift guard applies. Lines are charged the live deal price when one applies, exactly as at checkout.
**Notes:**
- The queue's `?status=`/`?payment_status=` values are validated — build the tabs from the §5 enums, not free text.
- The inline `shipping_address` is snapshotted as-is; it does not touch the customer's saved address book.
**Errors:**
- `ORDERS_PLACE_CUSTOMER_INACTIVE` (400) — the customer account is blocked or deleted (`details.customer`); nothing was placed.
- `ORDERS_PLACE_ITEMS_INVALID` (400) — empty items, or a variant id that does not exist (`details.variant`).
- `ORDERS_CART_QUANTITY_INVALID` (400) — a line's quantity outside 1–20.
- `ORDERS_CART_ITEM_UNAVAILABLE` (400) — a variant is not orderable (`details.sku`).
- `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (409) — a line exceeds stock (`details.sku`); nothing was placed.
- `VALIDATION_ERROR` (400) — a bad queue filter (`status`, `payment_status`, `variant`, `product`, a date, `fiscal_year`), a malformed placement body, or a missing `customer` on a non-walk-in placement (`details.customer`).
- `NOT_FOUND` (404) — unknown customer id.

### Order detail & delivery fee — `/api/v1/orders/admin/<id>/`

**Use it when:** the staff order-detail screen — items, snapshots, timeline, payments — and its delivery-fee field (editable while the order is still `pending`/`confirmed`).
**Methods:**
- `GET /api/v1/orders/admin/<id>/` — one order in full, staff view (permission: `orders.order.read`, risk: medium)
- `PATCH /api/v1/orders/admin/<id>/` — set the delivery fee (permission: `orders.order.set_fee`, risk: medium)
**Send (create/update):**
- fee: `delivery_fee` (≥ 0), `note` (optional, ≤ 255 — customer-visible in the timeline)
**Returns:** OrderAdminDetail (both; the PATCH response carries the recomputed `grand_total`).
**Requires state:** an administrator token; the fee requires status `pending` or `confirmed` — it locks once processing starts.
**Side effects:** the fee recomputes `grand_total = subtotal − discount_amount + delivery_fee` and **re-derives `payment_status`** (a fee added after full payment flips `paid` back to `partial`); a timeline row is written (the customer sees the fee note) and an audit event is emitted `(audit module)`. When the amount changes, the customer is emailed the new totals `(notifications module)`; re-saving the same amount sends nothing.
**Notes:**
- There are no delivery zones or fee tables — the amount is staff-entered judgment per order (V1).
- The fee can be re-set any number of times while unlocked; each set logs its own timeline row.
**Errors:**
- `ORDERS_ORDER_FEE_LOCKED` (400) — the order left `pending`/`confirmed`; the field should be read-only by then.
- `VALIDATION_ERROR` (400) — negative or malformed fee.
- `NOT_FOUND` (404) — unknown order id.

### Order by number — `/api/v1/orders/admin/by-number/<order_number>/`

**Use it when:** opening an order from any link or search box that carries the human order number (`MW-2026-000042`).
**Methods:**
- `GET /api/v1/orders/admin/by-number/<order_number>/` (permission: `orders.order.read_by_number`, risk: medium)
**Send (create/update):** none.
**Returns:** OrderAdminDetail (identical to `admin/<id>/`).
**Requires state:** an administrator token.
**Side effects:** none.
**Notes:**
- The match is exact and case-insensitive (`mw-2026-000042` works). Surrounding spaces are ignored.
**Errors:**
- `NOT_FOUND` (404) — no order has that number.

### Staff note — `/api/v1/orders/admin/<id>/staff-note/`

**Use it when:** editing the internal note on the staff order detail.
**Methods:**
- `PATCH /api/v1/orders/admin/<id>/staff-note/` (permission: `orders.order.set_staff_note`, risk: low)
**Send (create/update):**
- `staff_note` (required; ≤ 500; an empty string clears it)
**Returns:** OrderAdminDetail.
**Requires state:** an administrator token; the order exists. Any status: the note stays editable after the order is closed.
**Side effects:** overwrites the note. One audit event records the previous and new text `(audit module)`; an unchanged note writes nothing. No timeline row, because the customer never sees the note.
**Notes:**
- There is one note per order, not a thread. Its history is in the audit log.
- Demo-seed orders keep a `demo-seed:<key>` marker in this note. Overwriting it makes the demo seed treat that order as missing and seed it again.
**Errors:**
- `VALIDATION_ERROR` (400) — missing or over-long `staff_note`.
- `NOT_FOUND` (404) — unknown order id.

### Transition — `/api/v1/orders/admin/<id>/transition/`

**Use it when:** the transition buttons on the staff order detail — confirm, start processing, ship, deliver, cancel, complete a return — each one click with an optional note.
**Methods:**
- `POST /api/v1/orders/admin/<id>/transition/` — drive one edge of the status machine (permission: `orders.order.transition`, risk: high)
**Send (create/update):**
- `to_status` (a §5 status value reachable from the current one), `note` (optional, ≤ 255 — customer-visible in the timeline)
**Returns:** OrderAdminDetail with the new status.
**Requires state:** an administrator token; the edge `current status → to_status` must be in the §5 whitelist. Completing a return requires the order to already be `return_requested`.
**Side effects:** one timeline row and one audit event `(audit module)` per transition, and an email to the customer for the customer-facing steps listed in §3, carrying the `note` `(notifications module)`. `delivered` stamps `delivered_at`. `cancelled` and `returned` **restore every line's stock** in the inventory ledger (reference = the order number) `(inventory module)`, stamp `closed_at`, and re-derive `payment_status`. `cancelled` also gives back the order's coupon use (a reversal in the coupon's ledger) `(promotions module)`; a `returned` order keeps it.
**Notes:**
- Render only the buttons the machine allows from the current status; a stale screen posting an outdated transition gets a 400, never a double apply (the order row is locked server-side).
- Staff may also drive the customer edges (cancel a pending/confirmed order, mark a phoned-in return request on a delivered order).
**Errors:**
- `ORDERS_ORDER_TRANSITION_INVALID` (400) — the edge is not allowed from the current status, `to_status` is not a §5 value, or the status moved underneath the screen; refresh the detail.
- `VALIDATION_ERROR` (400) — `to_status` missing, blank or over 20 characters; the field error is under `error.details.to_status`.
- `NOT_FOUND` (404) — unknown order id.

### Payment facts — `/api/v1/orders/admin/<id>/payments/`

**Use it when:** the add-payment form on the staff order detail — recording cash received, a bank deposit, COD settlement, or a refund paid out.
**Methods:**
- `POST /api/v1/orders/admin/<id>/payments/` — append one payment fact (permission: `orders.payment_record.create`, risk: high)
**Send (create/update):**
- `amount` (≠ 0; **negative = refund**), `method` (§5 enum), `reference` (optional, ≤ 100 — deposit slip number and the like)
- `reverses` (optional): the id of a payment on this order that this refund undoes
- `note` (optional, ≤ 500): why, e.g. "customer charged twice"
**Returns:** 201 PaymentRecord. Re-fetch the order (or read its refreshed detail) for the re-derived `payment_status` and `amount_paid`.
**Requires state:** an administrator token; the order exists. Every open status accepts payment facts (COD is recorded after delivery). A `cancelled` or `returned` order accepts **refunds only**. An unlinked refund needs at least its amount already paid (net).
**Side effects:** `payment_status` re-derives from the net sum (partial payments accumulate: `unpaid` → `partial` → `paid`; a full refund on a cancelled/returned order → `refunded`); one audit event is emitted `(audit module)`; the customer is emailed a receipt (a refund notice for a negative amount) with the amount, method and reference `(notifications module)`. Records are permanent — there is no edit or delete; corrections are compensating records.
**Notes:**
- This is bookkeeping of facts, not payment processing — nothing moves money.
- A linked reversal must:
  - be a negative amount;
  - reference a **positive** payment on **this** order;
  - use that payment's `method`;
  - keep the total of all reversals linked to that payment at or below its amount. Several partial reversals are fine.
- A negative amount without `reverses` is still accepted, as a general refund or correction, but never more than the net amount paid so far.
- A `cancelled` or `returned` order takes no positive amount.
**Errors:**
- `ORDERS_PAYMENT_AMOUNT_INVALID` (400) — amount is zero; or an unlinked refund exceeds the net paid; or a positive amount on a `cancelled`/`returned` order (`details.amount` on the last two).
- `ORDERS_PAYMENT_REVERSAL_INVALID` (400) — `reverses` is not a payment on this order, or a reversal rule above is broken. The message names which; for a foreign or unknown id, `details.reverses` is set.
- `VALIDATION_ERROR` (400) — bad method or malformed amount.
- `NOT_FOUND` (404) — unknown order id.

### Sales reports — `/api/v1/orders/admin/reports/`

**Use it when:** the admin Today board (trading chart, tiles, top sellers), the product and brand lists' sales columns, a product's hero stats, and a customer record's order count and spend.
**Methods:**
- `GET /api/v1/orders/admin/reports/trading/?days=` → TradingReport (permission: `orders.report.trading`, risk: low)
- `GET /api/v1/orders/admin/reports/top-sellers/?days=&limit=` → TopSellersReport (permission: `orders.report.top_sellers`, risk: low)
- `GET /api/v1/orders/admin/reports/summary/` → OrdersSummary (permission: `orders.report.summary`, risk: low)
- `GET /api/v1/orders/admin/reports/products/?days=&product=<id>[,<id>…]` → ProductSalesReport (permission: `orders.report.product_sales`, risk: low)
- `GET /api/v1/orders/admin/reports/products/<product_id>/` → ProductStats (permission: `orders.report.product_stats`, risk: low)
- `GET /api/v1/orders/admin/reports/brands/?days=` → BrandSalesReport (permission: `orders.report.brand_sales`, risk: low)
- `GET /api/v1/orders/admin/reports/customers/<customer_id>/` → CustomerStats (permission: `orders.report.customer_stats`, risk: medium)
**Send (create/update):** none. Query params:
- `days`: 1–90, default 14.
- `limit`: 1–50, default 10.
- `product`: 1–100 product ids, repeated or comma-separated; duplicates are ignored. It is **required** on the product sales report.
**Returns:** the model named on each method line. None are paginated.
**Requires state:** an administrator (`is_staff`) token. Product stats need an existing product `(inventory module)`, and customer stats an existing customer `(customers module)`.
**Side effects:** none.
**Notes:**
- The report conventions in §4 apply to every figure: revenue, units, days, and what is excluded.
- For a product list page, send the page's product ids to the product sales report and join the result to the rows client-side by `product`.
**Errors:**
- `VALIDATION_ERROR` (400) — `days`/`limit` outside their range or not a number, or `product` missing, malformed or more than 100 ids (per-field `details`).
- `NOT_FOUND` (404) — unknown product (product stats) or customer (customer stats).

## 8. Flows

**Cart to confirmation (shopper)**
1. From the storefront product detail `(inventory module)`: `POST /api/v1/orders/cart/items/` `{ variant, quantity }` → 201.
2. Cart screen: `GET /api/v1/orders/cart/` → live lines + `payable_total`; fix any `is_available: false` line (remove or reduce).
   - Optional code: `POST /api/v1/orders/cart/coupon/` `{ code }` → 200 Cart with `discount` and the new `payable_total`.
   - Failure `PROMOTIONS_COUPON_*` (400) → show `error.message` under the field (`PROMOTIONS_COUPON_MIN_SPEND`: also `error.details.amount_needed`).
3. Address picker: `GET /api/v1/customers/me/addresses/` `(customers module)` → pick an `id`.
4. `POST /api/v1/orders/checkout/` `{ address, expected_total: <the payable_total from step 2> }` → 201 OrderDetail; show `order_number`.
   - Failure `ORDERS_CHECKOUT_PRICE_CHANGED` (409) → re-render the cart with `details.current_total`, re-confirm, retry with the new total.
   - Failure `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (409) → flag the `details.sku` line, adjust, retry.
   - Failure `ORDERS_CART_EMPTY` → the cart was placed in another tab; refresh.

**Fulfil to delivered (staff)**
1. `GET /api/v1/orders/admin/?status=pending` → the intake tab → open an order id.
2. `GET /api/v1/orders/admin/<id>/` → verify items and address; `PATCH /api/v1/orders/admin/<id>/` `{ delivery_fee }` while still unlocked.
3. `POST /api/v1/orders/admin/<id>/transition/` `{ to_status: "confirmed" }` → then `"processing"` → then `"shipped"` (courier note in `note`) → then `"delivered"` (stamps `delivered_at`).
   - Failure `ORDERS_ORDER_TRANSITION_INVALID` → a colleague already moved it; refresh.
4. The shopper's `GET /api/v1/orders/mine/<id>/` timeline shows every step as it lands.

**Cancel and refund (shopper, then staff)**
1. Shopper on the order detail (`pending`/`confirmed`): `POST /api/v1/orders/mine/<id>/cancel/` `{ reason }` → `cancelled`; stock restored and any coupon use given back.
   - Failure `ORDERS_ORDER_TRANSITION_FORBIDDEN` → it reached `processing`; show the support path (staff cancel via the transition endpoint).
2. If money had been received: staff `POST /api/v1/orders/admin/<id>/payments/` `{ amount: "-100000.00", method: "bank_transfer" }` → `payment_status: "refunded"`.

**Return (shopper, then staff)**
1. Shopper on a `delivered` order, within 3 days of `delivered_at`: `POST /api/v1/orders/mine/<id>/return/` `{ reason }` → `return_requested`.
   - Failure `ORDERS_RETURN_WINDOW_CLOSED` → the window has passed; show the support path (staff can still record the request).
2. Staff inspect the goods: `POST /api/v1/orders/admin/<id>/transition/` `{ to_status: "returned" }` → stock restored, `closed_at` stamped.
3. Staff record the refund fact: `POST /api/v1/orders/admin/<id>/payments/` `{ amount: "-250000.00", method: "cash" }` → `payment_status: "refunded"`.

**Phone order with partial payments (staff)**
1. Find the customer id `(customers module admin list)` → `POST /api/v1/orders/admin/` `{ customer, channel: "phone", items, shipping_address }` → 201, order at `pending`.
2. `PATCH /api/v1/orders/admin/<id>/` `{ delivery_fee: "300.00" }` → `grand_total` updated.
3. An advance arrives: `POST /api/v1/orders/admin/<id>/payments/` `{ amount: "100000.00", method: "bank_transfer", reference }` → `payment_status: "partial"`.
4. Fulfil per the flow above; on COD settlement record the balance → `payment_status: "paid"`.

**Open an order from its number (shopper)**
1. From an order email or the confirmation page: `GET /api/v1/orders/mine/by-number/MW-2026-000042/` with the customer token → OrderDetail.
   - Failure `NOT_FOUND` (404) → not this customer's order (or a mistyped number); offer the "my orders" list.
   - Failure `AUTHENTICATION_REQUIRED` (401) → sign in `(customers module)`, then retry.
   - Failure `AUTHENTICATION_FAILED` (401) with `details.reason: "token_not_valid"` → refresh the access token `(customers module)` and retry once; any other reason → sign in again.

**Home bestseller strip (anonymous)**
1. `GET /api/v1/orders/public/bestsellers/?limit=12` → list[ProductCard]; render with the same card component as the listing `(inventory module)`.
   - Empty `data` → hide the strip.
2. A card's `default_variant` goes straight to `POST /api/v1/orders/cart/items/` once the shopper is signed in.

**Today board (staff)**
1. `GET /api/v1/orders/admin/reports/summary/` → the tiles: counts per status and payment status, and `owed_total`.
2. `GET /api/v1/orders/admin/reports/trading/?days=14` → the chart (`series`), today against yesterday, and orders by channel.
3. `GET /api/v1/orders/admin/reports/top-sellers/?days=14&limit=5` → the top-sellers list; link rows by `product`.
   - Failure `VALIDATION_ERROR` → a `days`/`limit` value out of range; fix it from `details`.

## 9. Gaps

- **Bestsellers count pending orders.** A sale counts from placement, so an order cancelled later leaves the strip only then; the strip can be at most a minute stale (§3).
- **Bestsellers disclose order, not amounts — mostly.** The rank order of the store's sales is public by design. The list length is a coarse signal too: with a short window (`days=1`) and a `limit` above the result, the row count is the number of distinct storefront products sold that day. No unit, revenue or order count is returned.
- **Revenue history is not snapshotted.** Revenue is recomputed on every read: cancelling an old order changes the historic days it counted in. (Stock at risk and product views now have daily history.)
- **No payment gateway.** Nothing here moves money — payment facts are staff-entered records after the fact. There is no online-payment step in checkout, no card/wallet integration, no webhook surface, and the shopper cannot pay (or see individual payment records) through the API — only `payment_status` and the net `amount_paid`. A gateway is its own track: it needs a provider decision and an external integration approval (`CLAUDE.md` §28 item 10).
- **No guest checkout.** The cart and checkout require a signed-in customer; there is no anonymous cart to merge at login (deferred per the concept). It is its own track: it changes checkout, the verified-email gate and the order's owner model.
- **No delivery-fee zones or fee table.** The fee is a flat staff-entered amount per order while `pending`/`confirmed`; online shoppers see `delivery_fee: "0.00"` at placement and the total can rise afterwards — the client should message that delivery is confirmed by staff. The shopper is emailed when the fee changes. The owner kept the fee staff-set on 2026-09-26 (ROADMAP.md §18.1).
- **No auto-cancel of stale unpaid orders.** A `pending` unpaid order stays pending until a human acts. The owner declined auto-cancel on 2026-09-26 (ROADMAP.md §17.1): payment is settled out-of-band, so an unpaid order is not necessarily abandoned.
- **No invoice PDF** — `vat_amount` is an informational line in the JSON; nothing renders a printable invoice. The owner declined an invoice on 2026-09-26 (ROADMAP.md §17.1).
- **No per-item returns or partial cancellation** — cancel and return apply to the whole order only; there are no split shipments and no backorders (an out-of-stock line blocks the whole placement). Per-item returns are their own track: they need line-level status, stock and refund rules.
- **Staff placement takes no billing address** — only checkout captures one; staff placements store null ("same as shipping").
- **Staff placement takes no coupon** — a coupon is applied only through the shopper's cart; a phone or walk-in order is placed at full price (deal prices still apply). One coupon per cart; codes do not stack.
- **An order names its coupon by code only** — `coupon_code`, no coupon id; staff find the coupon with the promotions list's `?q=`.
- **The coupon apply endpoint has no throttle of its own** — the project default (1000/hour per customer) applies, so codes could be guessed at that rate; a short, guessable code is the operator's risk. A dedicated limit would be a small follow-up.
- **A coupon is not shown per line to the shopper before placement** — the Cart carries only the total `discount`; each line's share appears on the order (`OrderItem.discount_amount`) after checkout.
- **Order emails are not configurable per customer** — every verified customer receives the lifecycle emails; there is no opt-out short of deleting the account (they are transactional, not marketing). Staff receive no order alerts.
- **Permission keys are descriptive, not enforced per-key** — the staff surface is gated by the single `is_staff` flag (interim pattern), which both tiers (superadmin and admin) carry, so a finer rule such as who may cancel a shipped order cannot be expressed yet; every administrator can drive every edge the machine allows. Per-key enforcement is an authorization change (`CLAUDE.md` §28 item 5) that needs its own approved session.
