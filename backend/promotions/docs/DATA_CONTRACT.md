# Data Contract — Promotions

**Owner app:** `promotions`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-08
**Purpose:** Owns time-boxed sales: a `Campaign` and its `CampaignItem`s, each a hand-picked inventory variant at a deal price (owner decision 2026-12-08, `concepts/promotions.txt`). It does NOT own the price — inventory's `ProductVariant.price` stays the regular price and this app never writes to it — nor order lines, which snapshot the deal themselves (orders `DATA_CONTRACT.md`). Coupons are a later phase (ROADMAP.md §20).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial contract (ROADMAP.md §20 Phase 1): `Campaign`, `CampaignItem`; the live-deal provider registered with inventory |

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
| starts_at | DateTimeField | Yes | No | No | UTC; writes without an offset are read as Nepal time (§39.5) |
| ends_at | DateTimeField | Yes | No | No | UTC; after `starts_at`, at most 90 days later |
| is_published | BooleanField, default False | No | No | No | Only a published campaign prices anything |
| first_published_at | DateTimeField | No | Yes | Yes | Set by the service the first time `is_published` becomes true; never cleared |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Derived, never stored:** `state` — `draft` (unpublished), `scheduled` (published, before `starts_at`), `live`, `ended` (published, at or after `ends_at`); `selectors.campaign_state` and the matching `selectors.state_q`.

**Validation Rules:** `ends_at > starts_at` (also `chk_campaign_window`) and at most `CAMPAIGN_MAX_DAYS` (90) apart. Code pattern by `validators.validate_promo_code`; uniqueness is checked by the service (409 `PROMOTIONS_CAMPAIGN_CODE_TAKEN`), with the unique index as the backstop for a race. The code cannot change once `first_published_at` is set (409 `PROMOTIONS_CAMPAIGN_CODE_LOCKED`). Publishing, or moving the window of a published campaign, refuses when any of its variants is in another published campaign whose window overlaps (`services._check_no_overlap`, 409 `PROMOTIONS_CAMPAIGN_OVERLAP`). Writes to a campaign or its items lock the campaign row first (`selectors.lock_campaign`).

**Constraints:** `chk_campaign_window` (`ends_at > starts_at`); unique `code`.

**Indexes:** `idx_campaign_live` on (`is_published`, `ends_at`, `starts_at`) — the live-deal lookup every card, cart and checkout makes (`live_q`: published, `starts_at <= now < ends_at`).

**Soft Delete:** N/A — a campaign that was ever published is never deleted (it is unpublished or left to end; 409 `PROMOTIONS_CAMPAIGN_DELETE_BLOCKED`), so order lines' `campaign_code` always names a real campaign. A never-published campaign is hard-deleted with its items.

**Example:**
```json
{ "id": "7c1e2a9f-5b3d-4e61-a0c2-9d8f7e6b5a41", "name": "Weekend deals", "code": "WEEKEND-DEALS", "headline": "Five deals, live until Sunday", "starts_at": "2026-12-10T18:15:00Z", "ends_at": "2026-12-13T18:14:00Z", "is_published": true, "first_published_at": "2026-12-09T05:00:00Z" }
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
