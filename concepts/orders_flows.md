# FLOWS — Orders

**Owner app:** `orders`
**Updated:** 2026-12-09
**Purpose:** The user-flow binding layer for the orders app — connects the product intent in
`concepts/orders.txt` to the callable endpoints in `backend/orders/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **A first for this project:** orders is the first app whose flows **write another app's ledger**.
> Placement consumes stock and cancellation/return restores it through the inventory app's services —
> every step marked `(cross-app: inventory)` below leaves real `StockMovement` rows in inventory's
> ledger, referenced by the order number. The frontend never calls an inventory endpoint for this;
> it happens server-side inside the orders calls — but inventory's admin stock screens will show the
> movements, and stock numbers on the storefront change as a consequence of these flows.

---

## Flow: Build a cart and place the order

- **Actor:** Customer
- **Goal:** Turn browsed products into a placed order with a confirmed address and a locked price, surviving stock races and price drift.
- **Entry point:** Store / Cart

**Steps:**

1. **Store / Cart** — add a variant from the storefront (or bump a stepper) →
   `POST /api/v1/orders/cart/items/` (`orders.cart_item.create`)
   - **Requires state:** signed-in customer; the variant is active on a product that is on the storefront — published, under an active brand, category and department **(cross-app: inventory** — variant ids come from the storefront product detail, or a card's `default_variant` for a one-tap add from a grid, the wishlist or recently viewed**)**.
   - **Side effects:** first add creates the cart; adding an already-carted variant sets its quantity, or adds to it with `mode: "increment"` (use that for a product page's "Add to cart"). Nothing is reserved. An add made while a checkout is running (another tab) waits for it and stays in the emptied cart.
   - *Failure — `ORDERS_CART_ITEM_UNAVAILABLE`:* disable the add control — the product left the storefront.
   - *Failure — `ORDERS_CART_QUANTITY_INVALID`:* clamp the stepper to 1–20.
2. **Store / Cart** — render lines with availability + price warnings and the totals preview →
   `GET /api/v1/orders/cart/` (`orders.cart.read`)
   - **Requires state:** signed-in customer.
   - **Side effects:** none. Prices are live — keep the returned `payable_total` for step 6's drift guard; flag `is_available: false` lines by their `unavailable_reason` (checkout will refuse them) and, for `insufficient_stock`, offer `available_quantity`; show `payable_total` as "you pay" (`orderable_total` less any coupon `discount`). With a code on the cart, `coupon` says whether it applies now; when `is_applicable` is false show `coupon.message` under the code field. Each line shows its `primary_image`. `unit_price` is the price charged now — a live campaign deal price when the line has a `deal` **(cross-app: promotions**, read through inventory**)**: show `regular_price` struck through beside it and the countdown to `deal.ends_at`.
3. **Store / Cart** — adjust or drop a line →
   `PATCH /api/v1/orders/cart/items/<id>/` (`orders.cart_item.update`) /
   `DELETE /api/v1/orders/cart/items/<id>/` (`orders.cart_item.delete`), or empty the cart →
   `DELETE /api/v1/orders/cart/items/` (`orders.cart.clear`)
   - **Requires state:** the line belongs to the caller (clear needs only the session).
   - **Side effects:** none beyond the line itself.
   - *Failure — `NOT_FOUND`:* the line vanished (removed in another tab, or just ordered by a checkout there) — refresh the cart.
4. **Store / Cart or Checkout** — type a coupon code, or take it off →
   `POST /api/v1/orders/cart/coupon/` (`orders.cart.apply_coupon`) with `{ code }` /
   `DELETE /api/v1/orders/cart/coupon/` (`orders.cart.remove_coupon`)
   - **Requires state:** a non-empty cart; the code is a published coupon that applies to this cart now **(cross-app: promotions** — staff create the codes there; the checks are its rules**)**.
   - **Side effects:** the code is stored on the cart (one per cart; a new one replaces it). Nothing is spent until step 6. The response is the Cart: re-render `discount` and `payable_total`. A coupon never takes money off a deal-priced line.
   - *Failure — `PROMOTIONS_COUPON_UNKNOWN` / `_NOT_STARTED` / `_EXPIRED` / `_EXHAUSTED` / `_ALREADY_USED` / `_NOTHING_ELIGIBLE` (400):* show `error.message` under the field; nothing was stored.
   - *Failure — `PROMOTIONS_COUPON_MIN_SPEND` (400):* show `error.message` ("Add Rs. 1500.00 more…"); `error.details.amount_needed` is the amount.
   - *Failure — `ORDERS_CART_EMPTY`:* the cart is empty — add something first.
5. **Store / Checkout** — address picker reads the customer's saved address book →
   `GET /api/v1/customers/me/addresses/` (`customers.address.list`) **(cross-app: customers** — the picker *is* the customers address book; orders snapshots the chosen address at placement and never references it again**)**
   - **Requires state:** signed-in customer; at least one saved address (route to the address form in Store / Account if empty).
   - **Side effects:** none.
6. **Store / Checkout** — place the order →
   `POST /api/v1/orders/checkout/` (`orders.order.checkout`) with `{ address, expected_total: <payable_total from the last cart read>, billing_address?, customer_note? }` — `expected_total` is required; offer "bill to a different address" from the same book
   - **Requires state:** the customer's email is verified **(cross-app: customers)**; non-empty cart, every line still orderable, the address belongs to the caller.
   - **Side effects:** one transaction — order number allocated, prices (deal price, regular price and campaign per line) + address snapshotted, **stock consumed line-by-line in inventory's ledger (reference = order number)** **(cross-app: inventory)**, opening timeline row written, an `order_placed` activity event appended to the customer's timeline **(cross-app: customers)**, an order confirmation emailed **(cross-app: notifications)**, and the ordered lines removed from the cart. With an applicable coupon the order keeps its `coupon_code` and `discount_amount`, one use is written to the coupon's ledger **(cross-app: promotions)**, and the code leaves the cart. Show the confirmation screen from the response (`order_number` is the headline).
   - *Failure — `ORDERS_PLACE_CUSTOMER_INACTIVE` (400):* the account was blocked or deleted while checkout ran; sign the shopper out and show the account-closed message.
   - *Failure — `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` (403):* show "confirm your email to place an order" with a resend button → `POST /api/v1/customers/me/verify-email/resend/` (`customers.customer.resend_verification`) **(cross-app: customers)**; keep the cart; retry after the link is opened.
   - *Failure — `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (409):* flag the `details.sku` line in the cart, let the shopper adjust, retry — nothing was placed.
   - *Failure — `ORDERS_CHECKOUT_PRICE_CHANGED` (409):* show the old vs new total (`details.current_total`), re-confirm, retry with the new `expected_total`. A deal ending (or starting), or the coupon ceasing to apply (expired, unpublished, its last use taken by someone else), between the cart read and the click lands here too — re-read the cart so each line and the coupon show their new state.
   - *Failure — `ORDERS_CART_EMPTY`:* placed in another tab — refresh to Store / My orders.
   - *Failure — `ORDERS_CHECKOUT_ADDRESS_INVALID`:* re-open the picker (the address was deleted meanwhile).
   - *Failure — `VALIDATION_ERROR` with `details.expected_total`:* the client sent no total — a client bug; send the cart's `payable_total`.

## Flow: Fulfil an order to delivery

- **Actor:** Staff
- **Goal:** Move a fresh order through confirm → processing → shipped → delivered, setting the delivery fee while it is still settable.
- **Entry point:** Admin / Order queue

**Steps:**

1. **Admin / Order queue** — work the status tabs (age, customer, total, payment badge; search by order number / customer) →
   `GET /api/v1/orders/admin/?status=pending` (`orders.order.list`)
   - **Requires state:** an administrator (`is_staff`) token.
   - **Side effects:** none.
     - Tabs map to the `Order.status` enum; `?payment_status=` drives the payment badge filter.
     - `?q=` searches order number, customer email and name.
     - `?date_from=`/`?date_to=`/`?fiscal_year=` bound the placement date.
     - `?product=`/`?variant=` narrow to orders containing that product or variant.
     - Rows carry `amount_paid`, `balance_due` and `delivered_at` for the money-owed board.
   - *Failure — `VALIDATION_ERROR`:* a bad tab or filter value — build tabs from the enum, not free text.
2. **Admin / Order detail** — open the order: items, snapshots, timeline, payments →
   `GET /api/v1/orders/admin/<id>/` (`orders.order.read`), or, from a link that carries the order number,
   `GET /api/v1/orders/admin/by-number/<order_number>/` (`orders.order.read_by_number`)
   - **Requires state:** an administrator token.
   - **Side effects:** none.
   - *Failure — `NOT_FOUND` (404):* no order with that id or number.
   - Optionally edit the internal note → `PATCH /api/v1/orders/admin/<id>/staff-note/` (`orders.order.set_staff_note`): an overwrite, at any status, audited **(cross-app: audit)**; never shown to the customer.
3. **Admin / Order detail** — set the delivery fee (confirm-time judgment; no zones in V1) →
   `PATCH /api/v1/orders/admin/<id>/` (`orders.order.set_fee`)
   - **Requires state:** the order is still `pending`/`confirmed` — render the field read-only afterwards.
   - **Side effects:** `grand_total` recomputed; `payment_status` re-derived; a customer-visible timeline row written; audit event **(cross-app: audit)**.
   - *Failure — `ORDERS_ORDER_FEE_LOCKED`:* processing already started — refresh the detail.
4. **Admin / Order detail** — one-click transitions with optional note: confirm → processing → shipped (courier note) → delivered →
   `POST /api/v1/orders/admin/<id>/transition/` (`orders.order.transition`), one call per step
   - **Requires state:** each edge allowed by the status machine from the current status — render only the buttons the machine offers.
   - **Side effects:** one timeline row + one audit event per step **(cross-app: audit)**; `delivered` stamps `delivered_at` (BS twin included for the customer). The customer is emailed on confirmed, shipped and delivered (not on processing), with the step's note **(cross-app: notifications)** — tell staff the note is customer-visible.
   - *Failure — `ORDERS_ORDER_TRANSITION_INVALID`:* a colleague moved it first — refresh the detail; never retry blind.

## Flow: Cancel an order

- **Actor:** Customer (while cancellable), Staff (afterwards)
- **Goal:** Undo an order before it ships, with the stock back on the shelf and the reason on the timeline.
- **Entry point:** Store / My orders + Order detail

**Steps:**

1. **Store / My orders + Order detail** — cancel button (rendered only while `pending`/`confirmed`) →
   `POST /api/v1/orders/mine/<id>/cancel/` (`orders.order.cancel`) with `{ reason? }`
   - **Requires state:** the order belongs to the caller and is `pending` or `confirmed`.
   - **Side effects:** status → `cancelled`; **stock restored line-by-line in inventory's ledger** **(cross-app: inventory)**; a coupon use given back (a reversal in the coupon's ledger, so the code can be used again) **(cross-app: promotions)**; `closed_at` stamped; `payment_status` re-derived; the reason lands in the customer-visible timeline.
   - *Failure — `ORDERS_ORDER_TRANSITION_FORBIDDEN`:* the order reached `processing` — show a support path; cancellation is now a staff decision.
   - *Failure — `ORDERS_ORDER_TRANSITION_INVALID`:* already shipped/delivered — hide the button, refresh.
2. **Admin / Order detail** — staff cancel (customer phoned in, or a `processing` order must be pulled) →
   `POST /api/v1/orders/admin/<id>/transition/` (`orders.order.transition`) with `{ to_status: "cancelled", note }`
   - **Requires state:** an administrator token; the order is `pending`, `confirmed`, or `processing`.
   - **Side effects:** as step 1, plus an audit event **(cross-app: audit)**.
3. **Admin / Order detail** — if money had been received, record the refund fact (see "Record payments") →
   `POST /api/v1/orders/admin/<id>/payments/` (`orders.payment_record.create`) with a negative `amount`, plus `reverses` (the payment being refunded) and a `note` → `payment_status: "refunded"`.
   - *Failure — `ORDERS_PAYMENT_REVERSAL_INVALID`:* the reversal exceeds what is left of that payment, changes method, or targets a refund. Adjust it and resubmit.

## Flow: Return a delivered order

- **Actor:** Customer (requests), Staff (completes)
- **Goal:** Whole-order return: request → goods back → stock restored → refund fact recorded.
- **Entry point:** Store / My orders + Order detail

**Steps:**

1. **Store / My orders + Order detail** — request-return action on a `delivered` order, shown only until `delivered_at` + 3 days →
   `POST /api/v1/orders/mine/<id>/return/` (`orders.order.request_return`) with `{ reason? }`
   - **Requires state:** the order belongs to the caller and is `delivered`.
   - **Side effects:** status → `return_requested`, timeline row written — nothing moves yet (no stock, no money).
   - *Failure — `ORDERS_ORDER_TRANSITION_INVALID`:* not delivered (or already in the return path) — refresh.
   - *Failure — `ORDERS_RETURN_WINDOW_CLOSED`:* more than 3 days since delivery — show the support path; staff can still record the request (`orders.order.transition`, `to_status: "return_requested"`).
2. **Admin / Order queue** — the `return_requested` tab surfaces it →
   `GET /api/v1/orders/admin/?status=return_requested` (`orders.order.list`)
3. **Admin / Order detail** — goods inspected, complete the return →
   `POST /api/v1/orders/admin/<id>/transition/` (`orders.order.transition`) with `{ to_status: "returned", note }`
   - **Requires state:** the order is `return_requested`.
   - **Side effects:** **stock restored in inventory's ledger** **(cross-app: inventory)**; `closed_at` stamped; `payment_status` re-derived; audit event **(cross-app: audit)**.
4. **Admin / Order detail** — record the refund fact →
   `POST /api/v1/orders/admin/<id>/payments/` (`orders.payment_record.create`) with `{ amount: -<net paid>, method }`
   - **Side effects:** net payments reach ≤ 0 on a returned order → `payment_status: "refunded"` — which the customer sees on their order detail.

## Flow: Record payments

- **Actor:** Staff
- **Goal:** Keep the order's payment state true as money arrives (or leaves) in the real world — advances, balances, COD, refunds.
- **Entry point:** Admin / Order detail

**Steps:**

1. **Admin / Order detail (payment records + add form)** — record a fact: amount, method, reference →
   `POST /api/v1/orders/admin/<id>/payments/` (`orders.payment_record.create`)
   - **Requires state:** an administrator token; any open order status (COD lands after delivery); a `cancelled` or `returned` order takes refunds only; an unlinked refund cannot exceed the net amount paid.
   - **Side effects:** `payment_status` re-derives from the net sum — partial payments accumulate (`unpaid` → `partial` → `paid`; the legacy Advance/Partial concept kept as derived math); audit event **(cross-app: audit)**; the customer is emailed a receipt, or a refund notice for a negative amount, showing the method and reference **(cross-app: notifications)**. Refresh the detail for the new status and `amount_paid`.
   - *Failure — `ORDERS_PAYMENT_AMOUNT_INVALID`:* zero amount (reject in the form before posting); a refund larger than `amount_paid`; or a positive amount on a cancelled/returned order (`details.amount`).
2. **Admin / Order detail** — a mistaken entry is corrected by a **compensating record**, never an edit. The form's "reverse this entry" posts the negative amount with the same `method`, `reverses: <that payment's id>` and a `note`. Several partial reversals are allowed, up to the original amount.
   - *Failure — `ORDERS_PAYMENT_REVERSAL_INVALID`:* over the remaining amount, a different method, or not a positive payment on this order.

## Flow: Track my order

- **Actor:** Customer
- **Goal:** See order history and follow one order's journey — timeline, items, totals, payment state — in both calendars.
- **Entry point:** Store / My orders + Order detail

**Steps:**

1. **Store / My orders + Order detail (list)** — order history with status chips →
   `GET /api/v1/orders/mine/` (`orders.order.list_own`), optionally `?date_from=`/`?date_to=` or `?fiscal_year=` for a date-range picker
   - **Requires state:** signed-in customer.
   - **Side effects:** none. Paginated, newest first; chips from `status` + `payment_status`; dates render Gregorian + BS (`placed_at_bs`). The customer also receives an email at each step; its "See your order" button opens `/account/orders/<id>` on the storefront, so that route must exist.
   - *Failure — `VALIDATION_ERROR`:* a bad date in the picker — inline.
2. **Store / My orders + Order detail (detail)** — open an order: timeline, items, totals, payments summary, cancel/return button while allowed →
   `GET /api/v1/orders/mine/<id>/` (`orders.order.read_own`)
   - **Requires state:** the order belongs to the caller.
   - **Side effects:** none. The timeline is the status log, status changes only (a delivery-fee change writes no row since 2026-12-09; read `delivery_fee` / `grand_total`); a staff row's `actor_label` is `"Store"`; payment state is `payment_status` + net `amount_paid` — individual records are staff-only.
   - *Failure — `NOT_FOUND`:* unknown or not the caller's order — back to the list.
3. **Store / My orders + Order detail (by number)** — the shopper arrives with an order number (an email, the confirmation page, a typed search) →
   `GET /api/v1/orders/mine/by-number/<order_number>/` (`orders.order.read_own_by_number`)
   - **Requires state:** signed-in customer; the order belongs to the caller.
   - **Side effects:** none. Same detail as step 2; the match ignores letter case; a malformed number is just `NOT_FOUND`.
   - *Failure — `NOT_FOUND`:* a mistyped number or someone else's order (indistinguishable) — offer the list.
   - *Failure — `AUTHENTICATION_REQUIRED`:* not signed in — sign in (customers login), then retry.
   - *Failure — `AUTHENTICATION_FAILED` (`details.reason: "token_not_valid"`):* refresh the access token (customers refresh) and retry once.

## Flow: Show the home bestseller strip

- **Actor:** Anonymous visitor (or a signed-in customer; the token is not needed)
- **Goal:** See what is selling now, and open or buy one of those products.
- **Entry point:** Store / Homepage — Bestsellers strip

**Steps:**

1. **Store / Homepage — Bestsellers strip** — load the strip →
   `GET /api/v1/orders/public/bestsellers/?limit=12` (`orders.bestseller.list`)
   - **Requires state:** none.
   - **Side effects:** none. Returns inventory ProductCards, best seller first, no figures; cached a minute. Render them with the listing's card component.
   - *Failure — empty `data`:* no sales in the last 30 days — hide the strip.
   - *Failure — `RATE_LIMIT_EXCEEDED`:* shares the storefront's 120/minute/IP budget — hide the strip, retry after `Retry-After`.
2. **Store / Product detail** — a card is tapped →
   `GET /api/v1/inventory/public/products/<slug>/` (`inventory.storefront.detail`) **(cross-app: inventory)**
   - **Requires state:** the product is still on the storefront.
   - **Side effects:** none here; see the inventory flow file.
3. **Store / Cart** — "Add to cart" on a card, signed in →
   `POST /api/v1/orders/cart/items/` (`orders.cart_item.create`) with the card's `default_variant`
   - **Requires state:** signed-in customer; continue with "Build a cart and place the order".

## Flow: Buy again

- **Actor:** Customer
- **Goal:** Put an earlier order's items back in the cart in one tap.
- **Entry point:** Store / My orders + Order detail

**Steps:**

1. **Store / My orders + Order detail (detail)** — tap "Buy again" →
   `POST /api/v1/orders/mine/<id>/reorder/` (`orders.order.reorder`)
   - **Requires state:** signed-in customer; the order belongs to the caller (any status).
   - **Side effects:** every line still on sale is added to the cart at today's price, its quantity on top of anything already carted (at most 20). Stock is not reserved.
   - *Failure — `NOT_FOUND`:* not the caller's order — back to the list.
2. **Store / Cart** — open the cart from the response's Cart; list `skipped` lines ("no longer available") →
   continue at step 2 of "Build a cart and place the order".

## Flow: Place an order for a customer

- **Actor:** Staff
- **Goal:** Capture a phone or walk-in sale as a real order under the customer's account, with a dictated address.
- **Entry point:** Admin / Order queue

**Steps:**

1. **Admin / Order queue (new order form)** — find the customer →
   `GET /api/v1/customers/admin/?q=<term>` (`customers.customer.list`) **(cross-app: customers)**
   - **Requires state:** an administrator token.
   - **Side effects:** none — pick the customer `id`.
   - A walk-in counter sale may skip this step: send no `customer` with `channel: "walk_in"`.
2. **Admin / Order queue (new order form)** — enter lines (variant + quantity), channel (`phone` / `walk_in`), and the dictated shipping address →
   `POST /api/v1/orders/admin/` (`orders.order.place`)
   - **Requires state:** the customer exists and is neither blocked nor deleted (optional only for `walk_in`) **(cross-app: customers)**; every variant active, on a product that is on the storefront, in stock **(cross-app: inventory)**. The line picker can use `GET /api/v1/inventory/variants/?q=` (`inventory.variant.list`) **(cross-app: inventory)**. The address is typed inline — the customer's saved book is *not* consulted.
   - **Side effects:** same placement core as checkout — stock consumed **(cross-app: inventory)**, `order_placed` activity on the customer's timeline **(cross-app: customers)**, skipped for a customerless walk-in — plus the staff placer recorded on the order and an audit event **(cross-app: audit)**. No cart, no price-drift guard. A variant in a live campaign is charged its deal price, as at checkout.
   - *Failure — `ORDERS_PLACE_CUSTOMER_INACTIVE`:* the account is blocked or deleted (`details.customer`) — sell as walk-in or ask the owner; nothing was placed.
   - *Failure — `ORDERS_PLACE_ITEMS_INVALID`:* a variant id was mistyped (`details.variant`) — fix the line.
   - *Failure — `VALIDATION_ERROR` with `details.customer`:* a phone order without a customer; pick one.
   - *Failure — `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` (409):* `details.sku` short — adjust with the customer on the phone; nothing was placed.
3. Continue in the "Fulfil an order to delivery" and "Record payments" flows (an advance often lands immediately at step 1 of the latter).

## Flow: Read the Today board

- **Actor:** Staff
- **Goal:** See how trading is going: today against yesterday, the last two weeks, what sells, and what is owed.
- **Entry point:** Admin / Today

**Steps:**

1. **Admin / Today (tiles)** — status counts, payment counts, money owed →
   `GET /api/v1/orders/admin/reports/summary/` (`orders.report.summary`)
   - **Requires state:** an administrator token.
   - **Side effects:** none.
2. **Admin / Today (trading chart and comparison)** →
   `GET /api/v1/orders/admin/reports/trading/?days=14` (`orders.report.trading`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Stock at risk (today live, yesterday from the daily snapshot) and product views (the anonymous daily counter) are read from the catalogue **(cross-app: inventory)**.
   - *Failure — `VALIDATION_ERROR`:* `days` outside 1–90.
3. **Admin / Today (top sellers)** →
   `GET /api/v1/orders/admin/reports/top-sellers/?days=14&limit=5` (`orders.report.top_sellers`); link each row to its product by `product`.
   - **Requires state:** an administrator token.
   - **Side effects:** none.
4. **Admin / Today (money owed list)** — drill into the owed orders →
   `GET /api/v1/orders/admin/?payment_status=unpaid` and `?payment_status=partial` (`orders.order.list`); each row carries `balance_due` and `delivered_at` for ageing.
   - **Requires state:** an administrator token.
   - **Side effects:** none.

## Flow: See catalogue and customer sales

- **Actor:** Staff
- **Goal:** Put sales next to catalogue rows and records: products, brands, one product's hero stats, and one customer's spend.
- **Entry point:** Admin / Catalogue, Admin / Customers

**Steps:**

1. **Admin / Catalogue → Products list** — after loading a page of products **(cross-app: inventory)**, fetch their sales in one call →
   `GET /api/v1/orders/admin/reports/products/?days=14&product=<id>,<id>,…` (`orders.report.product_sales`); join the rows by `product`.
   - **Requires state:** an administrator token; 1–100 ids.
   - **Side effects:** none.
   - *Failure — `VALIDATION_ERROR`:* no ids, a malformed id, or more than 100.
2. **Admin / Catalogue → Brands** →
   `GET /api/v1/orders/admin/reports/brands/?days=14` (`orders.report.brand_sales`); brands without sales are absent, so show them as zero.
   - **Requires state:** an administrator token.
   - **Side effects:** none.
3. **Admin / Product profile (hero stats and recent orders)** →
   `GET /api/v1/orders/admin/reports/products/<product_id>/` (`orders.report.product_stats`), then
   `GET /api/v1/orders/admin/?product=<product_id>` (`orders.order.list`) for the recent orders.
   - **Requires state:** an administrator token; the product exists **(cross-app: inventory)**.
   - **Side effects:** none.
   - *Failure — `NOT_FOUND` (404):* unknown product.
4. **Admin / Customers → record** →
   `GET /api/v1/orders/admin/reports/customers/<customer_id>/` (`orders.report.customer_stats`)
   - **Requires state:** an administrator token; the customer exists **(cross-app: customers)**.
   - **Side effects:** none.
   - *Failure — `NOT_FOUND` (404):* unknown customer.

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `orders.cart.read` | `GET /api/v1/orders/cart/` | Build a cart and place the order | Live prices and coupon; `payable_total` feeds the drift guard |
| `orders.cart.apply_coupon` | `POST /api/v1/orders/cart/coupon/` | Build a cart and place the order | One code per cart; refusals are `PROMOTIONS_COUPON_*` (400) |
| `orders.cart.remove_coupon` | `DELETE /api/v1/orders/cart/coupon/` | Build a cart and place the order | Returns the Cart |
| `orders.cart_item.create` | `POST /api/v1/orders/cart/items/` | Build a cart and place the order | Sets quantity on duplicates; `mode: increment` adds |
| `orders.cart.clear` | `DELETE /api/v1/orders/cart/items/` | Build a cart and place the order | Empties the cart; returns the empty cart |
| `orders.order.reorder` | `POST /api/v1/orders/mine/<id>/reorder/` | Buy again | Skipped lines listed |
| `orders.cart_item.update` | `PATCH /api/v1/orders/cart/items/<id>/` | Build a cart and place the order | Quantity 1–20 |
| `orders.cart_item.delete` | `DELETE /api/v1/orders/cart/items/<id>/` | Build a cart and place the order | |
| `orders.order.checkout` | `POST /api/v1/orders/checkout/` | Build a cart and place the order | Needs a verified email (403) and `expected_total` (= `payable_total`); consumes inventory stock; records a coupon use; removes the ordered lines |
| `orders.order.list_own` | `GET /api/v1/orders/mine/` | Track my order | Paginated; BS date twins; date and fiscal-year filters |
| `orders.order.read_own` | `GET /api/v1/orders/mine/<id>/` | Track my order | Timeline + net payments only |
| `orders.order.read_own_by_number` | `GET /api/v1/orders/mine/by-number/<order_number>/` | Track my order | Same detail by `MW-…` number; another customer's is 404 |
| `orders.bestseller.list` | `GET /api/v1/orders/public/bestsellers/` | Show the home bestseller strip | **Public**; inventory ProductCards by units sold; no figures; `days` 1–90, `limit` 1–24 |
| `orders.order.cancel` | `POST /api/v1/orders/mine/<id>/cancel/` | Cancel an order | `pending`/`confirmed` only; restores stock; gives a coupon use back |
| `orders.order.request_return` | `POST /api/v1/orders/mine/<id>/return/` | Return a delivered order | `delivered` only, within 3 days of delivery; moves nothing yet |
| `orders.order.list` | `GET /api/v1/orders/admin/` | Fulfil an order to delivery; Return a delivered order; Read the Today board; See catalogue and customer sales | Status tabs, payment badge, search; date/fiscal-year and product/variant filters; `amount_paid`/`balance_due` |
| `orders.order.place` | `POST /api/v1/orders/admin/` | Place an order for a customer | `phone`/`walk_in`; inline address; `customer` optional for `walk_in` |
| `orders.order.read` | `GET /api/v1/orders/admin/<id>/` | Fulfil an order to delivery | Full staff view incl. payments and `customer_phone` |
| `orders.order.read_by_number` | `GET /api/v1/orders/admin/by-number/<order_number>/` | Fulfil an order to delivery | Same detail, addressed by `MW-…` number |
| `orders.order.set_staff_note` | `PATCH /api/v1/orders/admin/<id>/staff-note/` | Fulfil an order to delivery | Internal note; any status; audited |
| `orders.order.set_fee` | `PATCH /api/v1/orders/admin/<id>/` | Fulfil an order to delivery | `pending`/`confirmed` only; recomputes total |
| `orders.order.transition` | `POST /api/v1/orders/admin/<id>/transition/` | Fulfil an order to delivery; Cancel an order; Return a delivered order | Whitelist-enforced; `cancelled`/`returned` restore stock |
| `orders.payment_record.create` | `POST /api/v1/orders/admin/<id>/payments/` | Record payments; Cancel an order; Return a delivered order | Append-only; negative = refund, at most the net paid unless linked by `reverses`; closed orders take refunds only |
| `orders.report.summary` | `GET /api/v1/orders/admin/reports/summary/` | Read the Today board | Status/payment counts, `owed_total` |
| `orders.report.trading` | `GET /api/v1/orders/admin/reports/trading/` | Read the Today board | Daily series, today vs yesterday (stock at risk from the daily snapshot; anonymous product views), by channel |
| `orders.report.top_sellers` | `GET /api/v1/orders/admin/reports/top-sellers/` | Read the Today board | By units, then revenue |
| `orders.report.product_sales` | `GET /api/v1/orders/admin/reports/products/` | See catalogue and customer sales | 1–100 product ids; zero-filled |
| `orders.report.product_stats` | `GET /api/v1/orders/admin/reports/products/<id>/` | See catalogue and customer sales | 14/30-day figures, last sold |
| `orders.report.brand_sales` | `GET /api/v1/orders/admin/reports/brands/` | See catalogue and customer sales | Brands with sales only |
| `orders.report.customer_stats` | `GET /api/v1/orders/admin/reports/customers/<id>/` | See catalogue and customer sales | Order count, spend, last order |

## Cross-app dependencies

- **This app references (outbound):**
  - **inventory** — the flows above are the first in the project to write another app's ledger:
    checkout, staff placement, cancellation, and return completion create inventory `StockMovement`
    rows server-side (consume at placement, restore on cancel/return, order number as reference).
    No inventory endpoint is called by the frontend for this; variant ids come from the inventory
    storefront (`inventory.storefront.detail`) **(cross-app: inventory)**. The bestseller strip's
    cards are inventory ProductCards rendered server-side (`published_product_cards`), and the strip
    links into the inventory product detail **(cross-app: inventory)**. Cart and order line prices
    take the live campaign deal through inventory's deal selectors (`live_deals`/`effective_price`).
  - **promotions** — no endpoint call. Deals: no import — the promotions module supplies live deals
    to inventory, and the cart, checkout and staff placement charge them. Coupons: a service call —
    the cart's code is checked by promotions' rules on every cart read, on apply and at checkout,
    checkout writes the use to its ledger, and a cancellation gives it back **(cross-app: promotions)**.
  - **customers** — Store / Checkout's address picker is the customers address book
    (`customers.address.list`); staff placement finds the buyer via `customers.customer.list`;
    every placement logs an `order_placed` activity event into the customer's behavioural timeline
    (service-level, no endpoint) **(cross-app: customers)**.
  - **audit** — every staff-side placement, transition, fee change, and payment fact emits a central
    audit event through the audit `record_event` service — visible in the audit app's log screen,
    not through an orders endpoint **(cross-app: audit)**.
- **Referenced by other apps (inbound):** `concepts/promotions_flows.md` — "Shop a deal" and
  "Use a coupon at checkout" call the cart, coupon and checkout endpoints (`orders.cart_item.create`,
  `orders.cart.read`, `orders.cart.apply_coupon`, `orders.order.checkout`), and "Watch a coupon's
  uses" links a redemption to the staff order detail (`orders.order.read`). (`concepts/customers_flows.md` anticipated this app's arrival in its inbound section:
  the `order_placed` activity events and the checkout address-book read described there are now live.)

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- Guest/anonymous checkout is drafted out of V1 (login required to cart); if it lands, the cart flow
  gains a guest identity and a merge-at-login step — owner to confirm.
- Delivery-fee rules: V1 is a staff-entered per-order amount at confirm (the concept's leaning);
  a configured flat fee or zone table would move fee-setting out of the fulfilment flow.
- Auto-cancel window for stale unpaid `pending` orders: none in V1 (staff-managed) — if introduced,
  the queue flow gains a system-actor cancellation branch.
- Admin overrides beyond the machine (the concept drafts Admin cancelling a *shipped* order as a
  return): the current whitelist has no such edge, and the interim `is_staff` gate cannot separate
  Staff from Admin anyway — resolves when views enforce permission keys.
- The concept's blocked-account failure branch on checkout is enforced upstream: a blocked customer
  cannot hold a valid session, so checkout never sees them.
