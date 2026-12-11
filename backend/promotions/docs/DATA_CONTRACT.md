# Data Contract — Promotions

**Owner app:** `promotions`
**Version:** 1.3.0
**Status:** Active
**Created:** 2026-12-08
**Purpose:** Owns time-boxed sales: a `Campaign` and its `CampaignItem`s, each a hand-picked inventory variant at a deal price (owner decision 2026-12-08, `concepts/promotions.txt`). It does NOT own the price — inventory's `ProductVariant.price` stays the regular price and this app never writes to it — nor order lines, which snapshot the deal themselves (orders `DATA_CONTRACT.md`). It also owns coupons — `Coupon` and its append-only `CouponRedemption` ledger (§4, §5) — which the orders app applies through this app's services.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial contract (ROADMAP.md §20 Phase 1): `Campaign`, `CampaignItem`; the live-deal provider registered with inventory |
| 1.1.0 | 2026-12-08 | AI (Claude Opus 5.5) | Migration `0002_coupons` (ROADMAP.md §20 Phase 2): `Coupon`, `CouponRedemption` (append-only); the computed `CouponQuote` the orders app reads |
| 1.1.1 | 2026-12-08 | AI (Claude Opus 5.5) | Purpose names the coupon models (it still called coupons a later phase). Docs only |
| 1.2.0 | 2026-12-11 | AI (Claude Opus 5.5) | Migration `0003_tidy_fk_indexes` (index-only, reversible): drops the single-column index on 2 foreign keys that already lead a composite or unique index (§Foreign-Key Indexes). No field, payload or API change. |
| 1.3.0 | 2026-12-12 | AI (Claude Opus 5.5) | Migration `0004_campaign_image_description` (additive): §1 `Campaign.description` and `Campaign.image` (owner request 2026-12-12) |

---

## Deliberate Deviations

The 2026-08-18 concept draft is narrowed by the owner's 2026-12-08 decisions:
- No `CampaignRule` with percentage, category or brand scope, and no bundles: a campaign item is one variant at one hand-picked price.
- No campaign priority: an overlap between published campaigns is refused at write time (§1 Validation Rules), and the rare race that slips through resolves deterministically to the lowest price (§3).

---

## 1. Campaign

**Purpose:** A named sale, live between `starts_at` (inclusive) and `ends_at` (exclusive) while published.
**Table:** `promotions_campaign`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| name | CharField(150) | Yes | No | No | Shown to shoppers as `deal.campaign`; normalized (§39.2) |
| code | CharField(40), unique | Yes | No | No | ASCII (§39.7), stored upper-case: `^[A-Z0-9]+(-[A-Z0-9]+)*$`, 3–40 characters. Shown as the offer code; snapshotted on order lines; frozen once `first_published_at` is set |
| headline | CharField(200), blank | No | No | No | The deals strip's subtitle; normalized |
| description | TextField(2000), blank | No | No | No | Shopper-facing text about the sale; plain text (line breaks kept, no Markdown or HTML rendering promised); normalized (§39.2) and trimmed |
| image | ImageField, blank | No | Yes | No | The campaign banner under `MEDIA_ROOT/promotions/campaigns/<uuid4 hex>.<ext>`: JPEG/PNG/WEBP ≤ 5 MB and ≤ 40 megapixels, content-validated and re-encoded without metadata (`core.media`); the client's filename is never used. Exposed only as `image_url`, the versioned stream path; public while the campaign is live |
| starts_at | DateTimeField | Yes | No | No | UTC; writes without an offset are read as Nepal time (§39.5) |
| ends_at | DateTimeField | Yes | No | No | UTC; after `starts_at`, at most 90 days later |
| is_published | BooleanField, default False | No | No | No | Only a published campaign prices anything |
| first_published_at | DateTimeField | No | Yes | Yes | Set by the service the first time `is_published` becomes true; never cleared |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Derived, never stored:** `state` — `draft` (unpublished), `scheduled` (published, before `starts_at`), `live`, `ended` (published, at or after `ends_at`); `selectors.campaign_state` and the matching `selectors.state_q`.

**Validation Rules:** `ends_at > starts_at` (also `chk_campaign_window`) and at most `CAMPAIGN_MAX_DAYS` (90) apart. Code pattern by `validators.validate_promo_code`; uniqueness is checked by the service (409 `PROMOTIONS_CAMPAIGN_CODE_TAKEN`), with the unique index as the backstop for a race. The code cannot change once `first_published_at` is set (409 `PROMOTIONS_CAMPAIGN_CODE_LOCKED`). Publishing, or moving the window of a published campaign, refuses when any of its variants is in another published campaign whose window overlaps (`services._check_no_overlap`, 409 `PROMOTIONS_CAMPAIGN_OVERLAP`). Writes to a campaign or its items lock the campaign row first (`selectors.lock_campaign`).

**Files:** `image` follows the project upload rules (§14): type by decoding, never by extension; a replaced or cleared file, and a deleted campaign's file, are deleted from storage after the transaction commits. The stream (`GET /api/v1/promotions/campaigns/<id>/image/`) serves it publicly only while the campaign is live; staff may preview it in any state.

**Migration & rollback (0004):** additive, two optional columns (blank and null by default). Reversing drops both; uploaded files stay on disk.

**Constraints:** `chk_campaign_window` (`ends_at > starts_at`); unique `code`.

**Indexes:** `idx_campaign_live` on (`is_published`, `ends_at`, `starts_at`) — the live-deal lookup every card, cart and checkout makes (`live_q`: published, `starts_at <= now < ends_at`).

**Soft Delete:** N/A — a campaign that was ever published is never deleted (it is unpublished or left to end; 409 `PROMOTIONS_CAMPAIGN_DELETE_BLOCKED`), so order lines' `campaign_code` always names a real campaign. A never-published campaign is hard-deleted with its items.

**Example:**
```json
{ "id": "7c1e2a9f-5b3d-4e61-a0c2-9d8f7e6b5a41", "name": "Weekend deals", "code": "WEEKEND-DEALS", "headline": "Five deals, live until Sunday", "description": "Five laptops and two phones at their lowest price this year.", "image": "promotions/campaigns/3f9c0e6b2a7d4c1e8b5a9f0d2c4e6a8b.jpg", "starts_at": "2026-12-10T18:15:00Z", "ends_at": "2026-12-13T18:14:00Z", "is_published": true, "first_published_at": "2026-12-09T05:00:00Z" }
```

---

## 2. CampaignItem

**Purpose:** One variant in a campaign at its hand-picked deal price.
**Table:** `promotions_campaignitem`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| campaign | FK → `Campaign`, CASCADE | Yes | No | No | `related_name="items"` |
| variant | FK → `inventory.ProductVariant`, CASCADE | Yes | No | No | Deleting a variant (inventory allows it only for one never ordered) removes it from campaigns |
| deal_price | DecimalField(12,2) | Yes | No | No | NPR; above 0 (`chk_campaign_item_price_positive`) and below the variant's regular price when set |
| created_at / updated_at | DateTimeField | — | No | Yes | `created_at` orders the items and the public product list |

**Validation Rules:** the variant must exist and be active when added (`PROMOTIONS_ITEM_VARIANT_INVALID`); one row per (campaign, variant) (`uniq_campaign_item_variant`, 409 `PROMOTIONS_ITEM_DUPLICATE`); `0 < deal_price < variant.price` at write time (`PROMOTIONS_ITEM_PRICE_INVALID`). Added to a published campaign, the variant passes the overlap check of §1.

**Constraints:** `uniq_campaign_item_variant` (`campaign`, `variant`); `chk_campaign_item_price_positive` (`deal_price > 0`).

**Soft Delete:** N/A — removing an item deletes the row; order lines keep their own snapshot.

**Example:**
```json
{ "id": "0b9f3c55-2e41-4f7a-8d16-c4a1b2e3f405", "campaign": "7c1e2a9f-5b3d-4e61-a0c2-9d8f7e6b5a41", "variant": "5a6b7c8d-1e2f-4a3b-9c4d-5e6f7a8b9c0d", "deal_price": "229000.00" }
```

**Cross-App Dependencies:** FK `variant` → `inventory.ProductVariant` (recorded in inventory `DATA_CONTRACT.md` too).

---

## 3. LiveDeal (computed, never stored)

**Purpose:** The deal on a variant at a moment, as inventory and orders read it.
**Owner:** the shape is `inventory.selectors.LiveDeal` (`variant_id`, `price`, `campaign_name`, `campaign_code`, `ends_at`); this app supplies it through `selectors.live_deals_for_variants`, registered with `inventory.selectors.register_deal_provider` in `PromotionsConfig.ready()`.

**Rules:** one query over `CampaignItem` joined to live campaigns (`idx_campaign_live`). When two rows cover one variant, `inventory.selectors.live_deals` keeps the lowest `price`, then the earliest `ends_at`, then the lowest `campaign_code`. A deal applies only while its price is below the variant's current price (`inventory.selectors.effective_price`). The public form is inventory's **Deal** (`{ campaign, code, price, ends_at, ends_at_bs }`).

**Soft Delete:** N/A — not stored.

---

## 4. Coupon

**Purpose:** A code a shopper types at checkout that takes a percentage or a fixed amount off the cart lines not on a deal (`concepts/promotions.txt` pricing rules 3–8).
**Table:** `promotions_coupon`
**`kind` choices:** `percent`, `fixed`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| code | CharField(40), unique | Yes | No | No | ASCII (§39.7), stored upper-case, same format as a campaign code; frozen once `first_published_at` is set |
| description | CharField(500), blank | No | No | No | Internal note, never shown to shoppers; normalized (§39.2) |
| kind | CharField(10) | Yes | No | No | `percent` or `fixed` |
| value | DecimalField(12,2) | Yes | No | No | Percent (0 < value ≤ 100) or NPR (> 0) per `kind` |
| max_discount | DecimalField(12,2) | No | Yes | No | Percent coupons only: the most taken off, NPR, > 0 |
| min_spend | DecimalField(12,2) | No | Yes | No | NPR ≥ 0, measured over the lines not on a deal |
| starts_at | DateTimeField | No | Yes | No | Null = no start; written in Nepal time when sent without an offset |
| ends_at | DateTimeField | No | Yes | No | Null = no end; exclusive |
| usage_limit | PositiveIntegerField | No | Yes | No | ≥ 1; caps net uses across all customers; null = unlimited |
| per_customer_limit | PositiveSmallIntegerField | No | No | No | ≥ 1, default 1 (the API caps it at 1000) |
| is_published | BooleanField | No | No | No | Default `false`; only a published coupon applies to carts |
| first_published_at | DateTimeField | — | Yes | Auto | Set on first publish, never cleared |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** the field rules above, together (`PROMOTIONS_COUPON_VALUE_INVALID`, `PROMOTIONS_COUPON_WINDOW_INVALID`), checked in the service on create and on every partial update against the merged row; unique code (`PROMOTIONS_COUPON_CODE_TAKEN`, 409, also on a lost insert race); no code change after first publish (`PROMOTIONS_COUPON_CODE_LOCKED`); delete only without redemptions (`PROMOTIONS_COUPON_DELETE_BLOCKED`, and `PROTECT` from `CouponRedemption`). State is derived, never stored: `draft` / `scheduled` / `active` / `ended`.

**Constraints:** `chk_coupon_value_positive`, `chk_coupon_percent_max` (`kind = fixed OR value ≤ 100`), `chk_coupon_cap_percent_only`, `chk_coupon_min_spend`, `chk_coupon_window`, `chk_coupon_per_customer_min`, `chk_coupon_usage_min`.

**Indexes:** the unique index on `code` serves the case-insensitive lookup (codes are stored upper-case and looked up upper-cased).

**Soft Delete:** N/A — a used coupon is unpublished, never deleted; an unused one is deleted outright.

**Example:**
```json
{ "id": "4d3c2b1a-0f9e-4d8c-b7a6-5e4d3c2b1a0f", "code": "DASHAIN10", "kind": "percent", "value": "10.00", "max_discount": "5000.00", "min_spend": "20000.00", "starts_at": null, "ends_at": "2026-12-31T18:15:00Z", "usage_limit": 500, "per_customer_limit": 1, "is_published": true }
```

---

## 5. CouponRedemption

**Purpose:** The append-only ledger of coupon uses. One `redemption` row when an order is placed with a coupon; one `reversal` row when that order is cancelled. Net uses = redemptions − reversals.
**Table:** `promotions_couponredemption`
**`kind` choices:** `redemption`, `reversal`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| coupon | FK → `Coupon`, PROTECT | Yes | No | No | `related_name="redemptions"` |
| customer | FK → `customers.Customer`, PROTECT | Yes | No | No | Who used it (customers are anonymised, never deleted) |
| order_id | UUIDField | Yes | No | No | The orders app's `Order.id` — a reference, **not** a foreign key: orders calls this app, so a key back would make each depend on the other |
| order_number | CharField(20) | Yes | No | No | Snapshot for the ledger screen |
| kind | CharField(12) | Yes | No | No | `redemption` or `reversal` |
| amount | DecimalField(12,2) | Yes | No | No | The discount the order received; the reversal repeats it |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** written only through `services.record_redemption` (checkout, inside the order's transaction, the coupon row locked) and `services.reverse_redemption` (order cancelled; idempotent). Never updated or deleted.

**Constraints:** `uniq_redemption_order_kind` (`order_id`, `kind`) — one redemption per order and at most one reversal; `chk_redemption_amount_positive`.

**Indexes:**
- `idx_redemption_customer` (`coupon`, `customer`, `kind`) — the per-customer net-use count every evaluation makes.
- `idx_redemption_coupon` (`coupon`, `kind`) — the total net-use count and the staff figures.

**Migration & rollback (0002):** two new tables; no data change. Reversing drops both tables and with them the coupon ledger; order rows keep their own `coupon_code` and `discount_amount` (orders `DATA_CONTRACT.md` §3).

**Soft Delete:** N/A — append-only; a use is undone by a reversal row.

**Example:**
```json
{ "id": "8a7b6c5d-4e3f-4a2b-9c1d-0e9f8a7b6c5d", "coupon": "4d3c2b1a-0f9e-4d8c-b7a6-5e4d3c2b1a0f", "customer": "2b3c4d5e-6f70-4812-9a3b-4c5d6e7f8091", "order_id": "9f8e7d6c-5b4a-4392-8170-6f5e4d3c2b1a", "order_number": "MW-2083-000042", "kind": "redemption", "amount": "3125.00" }
```

**Cross-App Dependencies:** FK `customer` → `customers.Customer` (recorded in customers `DATA_CONTRACT.md`); `order_id` references `orders.Order` by value.

---

## 6. CouponQuote (computed, never stored)

**Purpose:** What a coupon does to a set of lines at a moment — the one evaluation the cart read, apply and checkout share.
**Owner:** `promotions.services.evaluate_coupon(code, customer_id, lines, at, lock)` → `CouponQuote(code, coupon_id, is_applicable, reason, message, amount_needed, discount, allocations)`. Lines are `CouponLine(key, amount, is_deal)`.

**Rules:** checks in order — unknown or unpublished, not started, expired, total net uses ≥ `usage_limit`, the customer's net uses ≥ `per_customer_limit`, no line that is not on a deal, eligible total < `min_spend`. The discount is `value`% of the eligible total (half up, to the paisa, capped by `max_discount`) or `value`, never more than the eligible total. `allocations` spreads it over the eligible lines in proportion to their amounts: each share rounded down to the paisa, the leftover paisa one each to the largest remainders (ties in line order), so the shares sum exactly. With `lock` the coupon row is `SELECT … FOR UPDATE` for the caller's transaction.

**Soft Delete:** N/A — not stored.

## Foreign-Key Indexes

These foreign keys have no single-column index of their own (`db_index=False`). Each is the leading column of a full B-tree index on the same table, and that index serves every lookup, join and `ON DELETE` check on the column. Migration `0003_tidy_fk_indexes` dropped the redundant single-column indexes. `core/tests/test_schema_indexes.py` fails if any of these foreign keys stops leading an index.

| Foreign key | Covering index | Main query served |
|---|---|---|
| `CampaignItem.campaign` | `uniq_campaign_item_variant` (`campaign`, `variant`) | a campaign's items |
| `CouponRedemption.coupon` | `idx_redemption_coupon` (`coupon`, `kind`) | the net-use counts |

**Migration & rollback (0003):** index-only. Each `AlterField` changes Django's state only; the database drops exactly one index per row (`DROP INDEX IF EXISTS`), so no foreign-key constraint is re-validated and no other index is touched. No data change. Reversing recreates each single-column index.
