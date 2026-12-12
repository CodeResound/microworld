# Data Contract — Orders

**Owner app:** `orders`
**Version:** 1.9.0
**Status:** Active
**Created:** 2026-08-18
**Purpose:** Owns the order lifecycle: the pre-order cart (`Cart`, `CartItem`), the order of record (`Order`, `OrderItem` — snapshots of price and address at placement), the enforced status machine with its append-only customer-visible log (`OrderStatusLog`), staff-entered payment facts (`PaymentRecord` — **no gateway, no accounting**), and the per-year order-number counter (`OrderCounter`, internal). It does NOT own products or stock (`inventory` — stock moves only through inventory's `consume_stock_for_sale`/`restore_stock` services), customer identity or addresses (`customers` — orders snapshot addresses, never reference them), or payment processing (out of scope by design; project overview Non-goals).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial contract for the orders rebuild (concepts/orders.txt) |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | Migration `0002_walk_in_and_payment_reversal`: `Order.customer` nullable only for `walk_in` (`chk_order_customer_or_walk_in`); `PaymentRecord.reverses` + `note`; `staff_note` gains an API write path. Rollback notes added |
| 1.7.0 | 2026-12-08 | AI (Claude Opus 5.5) | Migration `0006_coupon_discount` (ROADMAP.md §20 Phase 2, coupons): `Cart.coupon_code`; `Order.coupon_code`, `Order.discount_amount`; `OrderItem.discount_amount`. `grand_total = subtotal − discount_amount + delivery_fee`; `vat_amount` is taken after the discount; sales revenue is `line_total − discount_amount` (owner decision 2026-12-08: net of coupons) |
| 1.6.0 | 2026-12-08 | AI (Claude Opus 5.5) | Migration `0005_order_item_deal_snapshot` (ROADMAP.md §20 Phase 1, deals): `OrderItem.regular_unit_price` (backfilled from `unit_price`), `campaign_name`, `campaign_code`. `unit_price` is now the price charged — the live deal price when the variant was in a live campaign at placement (read through inventory's `live_deals`/`effective_price`), otherwise the regular price |
| 1.5.0 | 2026-09-27 | AI (Claude Opus 5.5) | Migration `0004`: `idx_order_payment_time` (`payment_status, created_at`) and `idx_order_number_trgm` (GIN trigram on `order_number`). Rules: a customer return request only within 7 days of `delivered_at`; an unlinked refund ≤ the net paid; a cancelled/returned order takes refunds only; staff placement refuses a blocked or deleted customer; orderability is inventory's storefront rule (`publicly_visible_q`) |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | No schema change: `billing_address` is now written by checkout when a different address-book entry is chosen; order and payment events queue customer email through notifications (ROADMAP.md §17 Phase 4) |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | No schema change: checkout reads `customers.Customer.email_verified_at`; the deletion guard reads open orders per customer (ROADMAP.md §17 Phase 3) |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | `idx_order_created` on `Order.created_at` (migration `0003`); the order-number year is taken in Nepal time |
| 1.0.1 | 2026-09-26 | AI (Claude Opus 5.5) | Status machine: added the staff-only `return_requested → delivered` (return rejected) edge that `constants.STATUS_MACHINE` has always allowed |
| 1.8.0 | 2026-12-08 | AI (Claude Opus 5.5) | No schema change: `RETURN_WINDOW_DAYS` is 3 (was 7; owner decision, ROADMAP.md §21) |
| 1.8.1 | 2026-12-08 | AI (Claude Opus 5.5) | No schema change: placement locks the variants before allocating the order number (ROADMAP.md §3.5) |
| 1.9.0 | 2026-12-11 | AI (Claude Opus 5.5) | Migration `0007_tidy_fk_indexes` (index-only, reversible): drops the single-column index on 4 foreign keys that already lead a composite or unique index (§Foreign-Key Indexes). No field, payload or API change. |

---

## Deliberate Deviations

Deviations from the legacy `orders` models (`LEGACY_ANALYSIS.md` §6), all deliberate:

- The legacy app was dead code with no cart, no order number, no state machine, and CASCADE from products through order history. The rebuild adds all four; `OrderItem.variant` is PROTECT so history outlives the catalogue.
- `PaymentHistory` (free-text, non-unique transaction ids, gateway-shaped) becomes `PaymentRecord`: an append-only staff-entered fact with `payment_status` **derived** from the records, never hand-set.
- Addresses are JSON snapshots taken from the customer's address book at placement — editing the book never rewrites an order (the legacy copied one free-text string).
- Prices are VAT-inclusive as displayed (Nepali retail convention); `vat_amount` is the extracted 13/113 share, presented for the invoice line — this is information, not tax accounting.

---

## 1. Cart

**Purpose:** The one open pre-order staging area per customer. Prices are NOT locked in the cart; they lock at placement.
**Table:** `orders_cart`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| customer | OneToOne → customers.Customer, CASCADE | Yes | No | No | One cart per customer, created on first use |
| coupon_code | CharField(40), blank | No | No | No | The coupon the shopper applied (upper-cased); `""` without one. Re-evaluated by the promotions app on every cart read and at checkout; cleared when checkout uses it |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** `coupon_code` is set only through `services.apply_coupon`, which refuses a code that does not apply to the cart's orderable lines now (the promotions app's `PROMOTIONS_COUPON_*` codes). A code that later stops applying stays on the cart, shown as not applicable.

**Soft Delete:** N/A — the cart persists; checkout empties its items.

**Example:**
```json
{ "id": "…", "customer": "…", "coupon_code": "DASHAIN10" }
```

**Cross-App Dependencies:** `customers.Customer` (OneToOne, CASCADE); the coupon is evaluated by `promotions.services.evaluate_coupon` (a service call, no key).

---

## 2. CartItem

**Purpose:** One variant in the cart with a quantity.
**Table:** `orders_cartitem`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| cart | FK → Cart, CASCADE | Yes | No | No | |
| variant | FK → inventory.ProductVariant, CASCADE | Yes | No | No | Cart rows are disposable; a removed variant clears them |
| quantity | PositiveSmallIntegerField | Yes | No | No | 1–20 |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(cart, variant)` (adding again adjusts quantity via the endpoint); 1 ≤ quantity ≤ 20; the variant must be orderable at add time — active, and its product on the storefront by `inventory.selectors.publicly_visible_q` (published, under an active brand, category and department). Every cart write and checkout holds the `Cart` row lock (`services._lock_cart`); checkout deletes only the lines it ordered.

**Soft Delete:** N/A — removed rows are deleted; checkout clears the cart.

**Example:**
```json
{ "id": "…", "variant": "…", "quantity": 2 }
```

**Cross-App Dependencies:** `inventory.ProductVariant` (FK, CASCADE).

---

## 3. Order

**Purpose:** The order of record. Totals and addresses are frozen at placement; only `delivery_fee` may be set/adjusted by staff while the order is still `pending`/`confirmed` (recomputing `grand_total`, logged).
**Table:** `orders_order`
**`status` choices:** `pending`, `confirmed`, `processing`, `shipped`, `delivered`, `cancelled`, `return_requested`, `returned`
**`payment_status` choices:** `unpaid`, `partial`, `paid`, `refunded`
**`channel` choices:** `online`, `phone`, `walk_in`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| order_number | CharField(20), unique | — | No | Yes | `MW-<year>-<6-digit seq>` from `OrderCounter`; `year` is the Gregorian year in Nepal time |
| customer | FK → customers.Customer, PROTECT | Yes, except `walk_in` | Yes | No | Order history outlives everything. Null only on a walk-in counter sale with no customer record (`chk_order_customer_or_walk_in`) |
| status | CharField(20), choices, default `pending` | — | No | Auto | **Choices above.** Transitions only through the whitelist (§ machine below) |
| payment_status | CharField(10), choices, default `unpaid` | — | No | Auto | **Choices above.** Derived from `PaymentRecord` sums; never client-set |
| channel | CharField(10), choices, default `online` | No | No | No | **Choices above.** `phone`/`walk_in` are staff-placed |
| shipping_address | JSONField | Yes | No | Auto | Snapshot of the chosen address (label, recipient_name, phone, street, city, district, landmark) |
| billing_address | JSONField | No | Yes | Auto | Snapshot (same shape as `shipping_address`) of a billing address chosen at checkout; null = same as shipping (always null for staff placements) |
| subtotal | DecimalField(12,2) | — | No | Auto | Sum of line totals at placement (VAT-inclusive prices) |
| coupon_code | CharField(40), blank | — | No | Auto | The coupon checkout charged; `""` without one (always for staff placements) |
| discount_amount | DecimalField(12,2), default 0 | — | No | Auto | What the coupon took off; the sum of the lines' `discount_amount` |
| vat_amount | DecimalField(12,2) | — | No | Auto | The 13/113 share of `subtotal − discount_amount` (prices include VAT, so VAT follows the amount actually charged), presented as an invoice line |
| delivery_fee | DecimalField(12,2), default 0 | — | No | No | Staff-entered while `pending`/`confirmed` |
| grand_total | DecimalField(12,2) | — | No | Auto | `subtotal − discount_amount + delivery_fee` |
| customer_note | CharField(500), blank | No | No | No | |
| staff_note | CharField(500), blank | No | No | No | Internal; never serialized to customers |
| placed_by | FK → authenticate.User, SET_NULL | No | Yes | Auto | Staff actor for `phone`/`walk_in`; null for online |
| delivered_at | DateTimeField | No | Yes | Auto | Set on the `delivered` transition |
| closed_at | DateTimeField | No | Yes | Auto | Set on `cancelled`/`returned` |
| created_at / updated_at | DateTimeField | — | No | Yes | `created_at` is placement time (user-facing → BS exposed, §39.4) |

**The status machine (whitelist — anything else is rejected):**
- `pending` → `confirmed` (staff) | `cancelled` (customer or staff)
- `confirmed` → `processing` (staff) | `cancelled` (customer or staff)
- `processing` → `shipped` (staff) | `cancelled` (staff only)
- `shipped` → `delivered` (staff; sets `delivered_at`)
- `delivered` → `return_requested` (customer within `RETURN_WINDOW_DAYS` = 3 days of `delivered_at`; staff at any time)
- `return_requested` → `returned` (staff) | `delivered` (staff — the return request is rejected; `delivered_at` unchanged)

**Coupons:** checkout evaluates the cart's code with the coupon row locked (`promotions.services.evaluate_coupon(lock=True)`), charges its discount, and records one redemption in the promotions ledger inside the same transaction; `transition_order` to `cancelled` records a reversal (`promotions.services.reverse_redemption`), `returned` does not.

**Stock:** locked at placement through `inventory.services.lock_variant_for_sale` before the order number is allocated, then consumed through `inventory.services.consume_stock_for_sale` (one ledger row per line, order number as reference; oversell aborts the whole placement); restored through `restore_stock` on `cancelled` and `returned`.

**Validation Rules:**
- Every transition writes one `OrderStatusLog` row.
- `delivery_fee` is editable only while `pending`/`confirmed`.
- A customer's `return_requested` needs `now ≤ delivered_at + 3 days` (owner decision 2026-09-27; 3 days since 2026-12-08, was 7). `delivered_at` is set once, by the first `delivered` transition, so a rejected return does not restart the window.
- A staff placement's `customer`, when given, must be active and not deleted (`customers.Customer.is_active`, `deleted_at`).
- `payment_status` is recomputed after every `PaymentRecord` write and on `cancelled`/`returned`.
- `customer` may be null only when `channel = walk_in`. The serializer, `services.place_order_for_customer` and the database check constraint all enforce this. A customerless order writes no `ActivityEvent`.
- `staff_note` (≤ 500) is set through `services.set_staff_note`: an overwrite at any status, audited as `changes.staff_note.{from,to}`.

**Constraints:** `chk_order_customer_or_walk_in`: `customer IS NOT NULL OR channel = 'walk_in'`.

**Migration & rollback (0002):** forward is additive: NOT NULL → NULL plus a check every existing row satisfies. Reversing restores NOT NULL on `customer` and **fails while any customerless walk-in order exists**. Assign those orders to a customer, for example a dedicated counter account, before rolling back.

**Indexes:**
- `order_number` (unique).
- `(status, created_at)`: the admin queue.
- `(customer, created_at)`: "my orders".
- `created_at` (`idx_order_created`, migration `0003`): placement-date windows across every status, used by the sales reports and the queue's date/fiscal-year filters.
- `(payment_status, created_at)` (`idx_order_payment_time`, migration `0004`): the queue's `?payment_status=` filter, newest first, and the summary report's owing set (`payment_status IN (unpaid, partial)`).
- `order_number` GIN `gin_trgm_ops` (`idx_order_number_trgm`, migration `0004`): the queue's `?q=` substring search (`order_number ILIKE '%…%'`), which the unique B-tree index cannot serve (§39.6).

**Migration & rollback (0006):** adds `Cart.coupon_code` (blank default), `Order.coupon_code`, `Order.discount_amount` and `OrderItem.discount_amount` (defaults `""` and 0, so every existing order reads as "no coupon" and its totals are unchanged). Reversing drops the four columns; an order placed with a coupon then shows a `grand_total` below its `subtotal + delivery_fee` with nothing to explain it, so take a copy of `coupon_code`/`discount_amount` first. The promotions ledger (`promotions_couponredemption`) is unaffected.

**Migration & rollback (0004):** index-only (plus the idempotent `pg_trgm` extension). No data change; reversing drops both indexes and leaves the extension.

**Soft Delete:** N/A — orders are never deleted; terminal states are `delivered` (with `returned` beyond it) and `cancelled`.

**Example:**
```json
{ "id": "…", "order_number": "MW-2026-000042", "status": "confirmed", "payment_status": "partial", "channel": "online", "subtotal": "250000.00", "coupon_code": "", "discount_amount": "0.00", "vat_amount": "28761.06", "delivery_fee": "300.00", "grand_total": "250300.00" }
```

**Cross-App Dependencies:** `customers.Customer` (FK, PROTECT, nullable for walk-in; staff placement reads `is_active` and `deleted_at`), `authenticate.User` (`placed_by`, SET_NULL), `inventory` (service calls — stock; selector reads — `publicly_visible_q` / `is_product_publicly_visible` decide orderability; recorded in both `INTEGRATION.md` §2s). Placement logs an `order_placed` `ActivityEvent` through `customers.services.log_activity`. `promotions` (service calls — `evaluate_coupon`, `record_redemption`, `reverse_redemption`; recorded in both `INTEGRATION.md` §2s). Checkout refuses a customer whose `email_verified_at` is null. `selectors.open_order_numbers_for_customer` is registered with `customers.services.register_deletion_guard`, so a customer with an open order or money owed either way cannot delete their account; a deleted customer's orders keep their shipping snapshot (recipient, phone, address) for the store's books.

---

## 4. OrderItem

**Purpose:** One order line with the variant's identity and price frozen at placement.
**Table:** `orders_orderitem`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| order | FK → Order, CASCADE | Yes | No | No | |
| variant | FK → inventory.ProductVariant, PROTECT | Yes | No | No | History outlives the catalogue |
| product_name | CharField(255) | — | No | Auto | Snapshot |
| variant_suffix | CharField(150), blank | — | No | Auto | Snapshot |
| sku | CharField(50) | — | No | Auto | Snapshot |
| unit_price | DecimalField(12,2) | — | No | Auto | The price charged, snapshot at placement: the live deal price when the variant was in a live campaign and the deal was below its regular price, otherwise the regular price |
| regular_unit_price | DecimalField(12,2) | — | No | Auto | The variant's regular price at placement. Equals `unit_price` when no deal applied |
| campaign_name | CharField(150), blank | — | No | Auto | The campaign whose deal priced the line; `""` when none |
| campaign_code | CharField(40), blank | — | No | Auto | That campaign's ASCII code (the storefront's "offer code"); `""` when none |
| discount_amount | DecimalField(12,2), default 0 | — | No | Auto | This line's share of the order's coupon discount (pricing rule 5: in proportion to the eligible lines' totals, exact to the paisa); 0 on a deal-priced line and without a coupon. The line's revenue is `line_total − discount_amount` |
| quantity | PositiveSmallIntegerField | Yes | No | No | |
| line_total | DecimalField(12,2) | — | No | Auto | `unit_price × quantity` |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** immutable after placement — no update path exists. A later change to the campaign, its deal price or the variant never alters a placed line.

**Migration & rollback (0005):** `regular_unit_price` is added nullable, backfilled with each line's `unit_price` (every line placed before deals existed was charged its regular price), then made non-null; the two campaign columns are added blank with default `""`. Reversing drops the three columns, losing only the deal snapshot of lines placed after the migration — their `unit_price` (the amount charged) is untouched.

**Soft Delete:** N/A — lives and dies with the order (which never dies).

**Example:**
```json
{ "id": "…", "product_name": "Zephyrus G14", "sku": "ZEP-G14-16", "unit_price": "229000.00", "regular_unit_price": "250000.00", "campaign_name": "Dashain Deals", "campaign_code": "DASHAIN-DEALS", "quantity": 1, "line_total": "229000.00", "discount_amount": "0.00" }
```

**Cross-App Dependencies:** `inventory.ProductVariant` (FK, PROTECT — recorded in inventory's contract). Deal prices are read through inventory's `selectors.live_deals` / `effective_price`, which the `promotions` app feeds through a registered provider; orders never imports promotions.

---

## 5. OrderStatusLog

**Purpose:** Append-only transition log — the customer's tracking timeline and the staff audit spine. Mirrored to the central audit for staff actions.
**Table:** `orders_orderstatuslog`
**`actor_type` choices:** `customer`, `staff`, `system`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| order | FK → Order, CASCADE | Yes | No | No | |
| from_status | CharField(20), blank | — | No | Auto | Empty on the placement row |
| to_status | CharField(20) | — | No | Auto | |
| actor_type | CharField(10), choices | — | No | Auto | **Choices above.** |
| actor_label | CharField(150), blank | — | No | Auto | Username / customer email / "system" |
| note | CharField(255), blank | No | No | No | Transition reason (customer-visible) |
| created_at / updated_at | DateTimeField | — | No | Yes | `created_at` is the transition time (user-facing → BS exposed) |

**Validation Rules:** append-only — no update/delete path.

**Indexes:** `(order, created_at)`.

**Soft Delete:** N/A — append-only.

**Example:**
```json
{ "from_status": "pending", "to_status": "confirmed", "actor_type": "staff", "actor_label": "ram.admin", "note": "" }
```

---

## 6. PaymentRecord

**Purpose:** One staff-entered payment fact (positive = received, negative = refunded). No gateway, no webhooks, no idempotency dance — a human records what happened; `Order.payment_status` derives from the net sum.
**Table:** `orders_paymentrecord`
**`method` choices:** `cash`, `bank_transfer`, `cod`, `other`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| order | FK → Order, CASCADE | Yes | No | No | |
| amount | DecimalField(12,2) | Yes | No | No | ≠ 0; negative records a refund |
| method | CharField(15), choices | Yes | No | No | **Choices above.** |
| reference | CharField(100), blank | No | No | No | Free-text (deposit slip no., etc.) |
| reverses | FK → PaymentRecord (self), PROTECT | No | Yes | No | For a negative record, the positive payment it undoes. Never edited |
| note | CharField(500), blank | No | No | No | Free-text reason, e.g. "charged twice" |
| recorded_by | FK → authenticate.User, SET_NULL | No | Yes | Auto | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Append-only: corrections are compensating records.
- A record with `reverses` (`services._check_reversal`, with the order row locked):
  - has a negative amount;
  - reverses a positive record on the same order;
  - uses the same method;
  - keeps `Σ reversals of it ≤ its amount`.
- A negative record without `reverses` (an unlinked refund) may not exceed the order's net paid at that moment, so unlinked refunds never drive the net below zero (owner decision 2026-09-27).
- A `cancelled` or `returned` order takes negative records only (owner decision 2026-09-27).
- The net paid has one definition, `selectors._with_amount_paid` (`Σ amount`), used by every order shape, the payment-status derivation and the refund bound.
- `payment_status` derivation: net ≤ 0 with prior payments on a `cancelled`/`returned` order → `refunded`; net ≤ 0 → `unpaid`; net < `grand_total` → `partial`; else `paid`.

**Indexes:** `(order, created_at)`; `reverses` (the FK index; serves the "already reversed" sum).

**Soft Delete:** N/A — append-only.

**Migration & rollback (0002):** `reverses` and `note` are new nullable/blank columns; reversing drops them, losing only links and notes written after the migration.

**Example:**
```json
{ "id": "…", "amount": "-400.00", "method": "bank_transfer", "reference": "NIC-rev-7790", "reverses": "<id of the 100000.00 payment>", "note": "Customer charged twice" }
```

**Cross-App Dependencies:** `authenticate.User` (`recorded_by`, SET_NULL).

---

## 7. OrderCounter (internal)

**Purpose:** Per-year sequential order-number allocator (`MW-<year>-<seq>`), incremented under a row lock so concurrent placements never collide. Never serialized; no endpoint.
**Table:** `orders_ordercounter`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| year | PositiveSmallIntegerField, unique | Yes | No | No | Gregorian year **in Nepal time** (`nepal_today().year`), so 00:00–05:45 NPT on 1 January belongs to the new year |
| last_value | PositiveIntegerField, default 0 | — | No | Auto | Last allocated sequence number |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Soft Delete:** N/A — one row per year, permanent.

**Example:**
```json
{ "year": 2026, "last_value": 42 }
```

## Foreign-Key Indexes

These foreign keys have no single-column index of their own (`db_index=False`). Each is the leading column of a full B-tree index on the same table, and that index serves every lookup, join and `ON DELETE` check on the column. Migration `0007_tidy_fk_indexes` dropped the redundant single-column indexes. `core/tests/test_schema_indexes.py` fails if any of these foreign keys stops leading an index.

| Foreign key | Covering index | Main query served |
|---|---|---|
| `CartItem.cart` | `uniq_cart_variant` (`cart`, `variant`) | a cart's lines |
| `Order.customer` | `idx_order_customer_time` (`customer`, `created_at`) | "my orders" |
| `OrderStatusLog.order` | `idx_statuslog_order_time` (`order`, `created_at`) | an order's history |
| `PaymentRecord.order` | `idx_payment_order_time` (`order`, `created_at`) | an order's payments |

**Migration & rollback (0007):** index-only. Each `AlterField` changes Django's state only; the database drops exactly one index per row (`DROP INDEX IF EXISTS`), so no foreign-key constraint is re-validated and no other index is touched. No data change. Reversing recreates each single-column index.
