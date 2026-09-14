# Iteration — 2026-08-18 20:03 · `fix_commerce_p0_defects_20260818_2003`

Defect-fix session (ROADMAP.md Track 0). Three P0 concurrency/correctness defects fixed across
three apps, each with a regression test verified to fail against the pre-fix code. No models, no
migrations, no new endpoints; one endpoint gained a throttle.

## Orders

## 1. Module
- **Name:** orders
- **Base path:** `/api/v1/orders/` — unchanged
- **Auth:** unchanged

## 2. Conventions
Unchanged, with one addition: `POST /api/v1/orders/checkout/` can now return `RATE_LIMIT_EXCEEDED`
(429) with `Retry-After`, which previously only the project-default throttles produced.

## 3. Models
No models created or modified.

## 4. Enums
No enums created or modified.

## 5. Dependency order
Unchanged.

## 6. Endpoints

### Checkout — `/api/v1/orders/checkout/`
**Use it when:** unchanged — the place-order action.
**Methods:**
- `POST /api/v1/orders/checkout/` (permission: `orders.order.checkout`, risk: high)
**Send (create/update):** unchanged — `address`, `customer_note?`, `expected_total?`
**Returns:** unchanged — 201 OrderDetail at `status: "pending"`
**Notes:**
- Rate limited at 20/minute per customer.
- A duplicate submission can no longer create a second order. The cart is locked for the duration
  of placement, so the second of two concurrent requests finds it emptied.
**Errors:**
- `ORDERS_CART_EMPTY` (400) — now also returned to the loser of a duplicate submission. Clients
  should re-fetch `/api/v1/orders/mine/` before reporting failure, because the order very likely
  succeeded on the other request.

## 7. Flows
No flow changes — no endpoint was added, changed in path/method, or retired, so the §36.1 ripple
check found nothing to update. The checkout step's failure branch in `concepts/orders_flows.md`
already lists `ORDERS_CART_EMPTY`.

## 8. Gaps
- No idempotency key on checkout. The lock makes a duplicate order impossible, but the client
  cannot distinguish "my retry lost the race" from "my cart really was empty" without re-fetching.
  An explicit key returning the original order is the better contract and is not built.

---

## Inventory

## 1. Module
- **Name:** inventory
- **Base path:** `/api/v1/inventory/` — unchanged
- **Auth:** unchanged

## 2. Conventions
Unchanged.

## 3. Models
No models created or modified.

## 4. Enums
No enums created or modified.

## 5. Dependency order
Unchanged.

## 6. Endpoints

### Public product listing — `/api/v1/inventory/public/products/`
**Use it when:** unchanged — category listing and search results.
**Methods:**
- `GET /api/v1/inventory/public/products/` (permission: `inventory.storefront.browse`, risk: low)
**Send (create/update):** none
**Returns:** unchanged — list of product cards
**Notes:**
- `price_min`, `price_max` and `in_stock` are now judged against a **single** variant. A product
  with a 50,000 and a 500,000 variant no longer matches a 100,000–200,000 range, and "in stock
  under 60,000" is no longer satisfied by pairing a cheap out-of-stock variant with an expensive
  in-stock one. The endpoint returns strictly fewer, correct results.
- Card `price` remains the **default** variant's price, so it may fall outside a filtered range on
  a multi-variant product. Filter and display answer different questions.
**Errors:** unchanged.

## 7. Flows
No flow changes.

## 8. Gaps
- Sorting by `price_asc`/`price_desc` orders by the cheapest active variant while the card shows
  the default variant's price, so a multi-variant list can look unsorted. Unchanged by this
  session; recorded in `ROADMAP.md` §3.13.

---

## Customers

## 1. Module
- **Name:** customers
- **Base path:** `/api/v1/customers/` — unchanged
- **Auth:** unchanged

## 2. Conventions
Unchanged.

## 3. Models
No models created or modified.

## 4. Enums
No enums created or modified.

## 5. Dependency order
Unchanged.

## 6. Endpoints
No endpoints added, changed or retired. `POST /api/v1/customers/login/` now enforces the lockout
threshold it already documented; no request or response shape changed.

## 7. Flows
No flow changes.

## 8. Gaps
- A benign residual race remains on the lockout: two threads crossing the threshold together can
  both write the same `lockout_until`. Idempotent, so left unserialized.
- `_client_meta` still reads `REMOTE_ADDR` directly instead of `core.network.client_ip`, so
  customer session IPs are wrong behind a proxy. Unchanged by this session; `ROADMAP.md` §3.10.

## Files changed

- `orders/services.py` — cart row lock in `checkout()`
- `orders/views.py`, `orders/constants.py`, `core/settings/base.py` — scoped `orders_checkout` throttle
- `inventory/selectors.py` — price/availability collapsed into a correlated `Exists()` subquery
- `customers/services.py` — lockout counter incremented database-side with `F()`
- `orders/tests/test_transaction_safety.py`, `customers/tests/test_transaction_safety.py` — new,
  PostgreSQL-only concurrency regressions
- `inventory/tests/test_public.py` — new `MultiVariantFilterTests`
- `orders/docs/DEBUG_HISTORY.md` (new entry), `inventory/docs/DEBUG_HISTORY.md` (new file),
  `customers/docs/DEBUG_HISTORY.md` (new file)
- `orders/docs/{API,INTEGRATION}.md`, `inventory/docs/{API,INTEGRATION}.md` — contract updates, version bumps
- `ROADMAP.md` — §3.1–§3.3 marked DONE; owner's gateway selection recorded
- `concepts/payments.txt` — gateway open question answered
