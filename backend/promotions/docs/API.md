# API Documentation — Promotions

**Owner app:** `promotions`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-08
**Base prefix:** `/api/v1/promotions/`
**Auth:** Two surfaces. (1) **Public storefront** (`public/…`): no auth — no authentication class runs, so a sent Bearer token is ignored, never refused; explicitly public (§9). (2) **Staff** (`admin/…`): Bearer staff access token AND `is_staff` — the interim pattern (`CLAUDE.md` §9.3).
**Throttle:** Public endpoints use the scoped per-IP `storefront_read` throttle (120/minute, shared with the inventory storefront; replaces the anonymous default). Staff endpoints use the project default (`UserRateThrottle` 1000/hour).
**Access level:** Mixed — public read surface, staff-only management.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial API (ROADMAP.md §20 Phase 1, PRO-1): staff campaigns and campaign items, public live campaigns and their products |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "", "data": { }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "ERROR_CODE", "message": "...", "details": {} }, "meta": {} }
```

Paginated lists (§1.1, §2.1, §3.2) use `core.pagination.StandardPagination`: `data` is a bare array and `meta` is `{ count, page, page_size, next, previous }`.

**AI debugging notes (app-wide):**
- Business rules live in `services.py` and raise `PromotionsError` (code, message, details, http_status); views map it with `_domain_error`. Serializer failures are the generic `VALIDATION_ERROR`.
- The deal is not computed here at request time for other apps: inventory's `live_deals` asks the provider `selectors.live_deals_for_variants`, registered in `apps.py`. A card with no deal while a campaign looks live usually means the item's variant is not the card's variant, the deal price is no longer below the regular price, or the campaign is unpublished or outside its window (`live_q`).
- Datetimes without an offset are read as Nepal time on write (`CampaignWriteSerializer`, `default_timezone=Asia/Kathmandu`); responses are UTC.

---

## 1. Campaigns

### 1.1 List and create — `GET` / `POST /api/v1/promotions/admin/campaigns/`

**Policy key(s):** `promotions.campaign.list` (low), `promotions.campaign.create` (medium)
**Access:** staff.
**Request (GET):** `?state=draft|scheduled|live|ended`, `?q=` (substring of name or code, ≤ 100 characters), `?page=`, `?page_size=`.
**Request (POST):**
```json
{ "name": "Weekend deals", "code": "weekend-deals", "headline": "Five deals, live until Sunday", "starts_at": "2026-12-11T00:00:00", "ends_at": "2026-12-13T23:59:00", "is_published": false }
```
**Response:** CampaignAdmin (`INTEGRATION.md` §4): the `DATA_CONTRACT.md` §1 fields plus `state`, `item_count`, `starts_at_bs`, `ends_at_bs`. POST answers 201.
**Validation Rules:** `DATA_CONTRACT.md` §1.
**Error codes:** `VALIDATION_ERROR` (400), `PROMOTIONS_CAMPAIGN_WINDOW_INVALID` (400), `PROMOTIONS_CAMPAIGN_CODE_TAKEN` (409).
**Business rules:** a campaign may be created published; it has no items yet, so nothing can overlap. `first_published_at` is set then.
**Query access pattern:** `selectors.list_campaigns_admin` — one query with `Count("items")`; `state` filters through `state_q` at the request's `now`.

### 1.2 Read, update, delete — `GET` / `PATCH` / `DELETE /api/v1/promotions/admin/campaigns/<pk>/`

**Policy key(s):** `promotions.campaign.read` (low), `promotions.campaign.update` (high), `promotions.campaign.delete` (medium)
**Access:** staff.
**Request (PATCH):** any subset of the §1.1 POST fields.
**Response:** CampaignAdmin; DELETE answers `data: null`, `message: "Deleted."`.
**Error codes:** `VALIDATION_ERROR` (400), `PROMOTIONS_CAMPAIGN_WINDOW_INVALID` (400), `PROMOTIONS_CAMPAIGN_CODE_TAKEN` (409), `PROMOTIONS_CAMPAIGN_CODE_LOCKED` (409), `PROMOTIONS_CAMPAIGN_OVERLAP` (409, `details.overlaps`), `PROMOTIONS_CAMPAIGN_DELETE_BLOCKED` (409), `NOT_FOUND` (404).
**Business rules:** the update runs on the locked row and saves only changed fields. Publishing, or moving a published window, runs the overlap check over every item. The first publish sets `first_published_at`. Delete only while `first_published_at` is null; items go with it (CASCADE). Risk is high because publishing and the window decide what checkout charges.

---

## 2. Campaign items

### 2.1 List and add — `GET` / `POST /api/v1/promotions/admin/campaigns/<pk>/items/`

**Policy key(s):** `promotions.campaign_item.list` (low), `promotions.campaign_item.create` (high)
**Access:** staff.
**Request (POST):**
```json
{ "variant": "5a6b7c8d-1e2f-4a3b-9c4d-5e6f7a8b9c0d", "deal_price": "229000.00" }
```
**Response:** CampaignItem (`INTEGRATION.md` §4); POST answers 201.
**Error codes:** `VALIDATION_ERROR` (400), `PROMOTIONS_ITEM_VARIANT_INVALID` (400), `PROMOTIONS_ITEM_PRICE_INVALID` (400), `PROMOTIONS_ITEM_DUPLICATE` (409), `PROMOTIONS_CAMPAIGN_OVERLAP` (409), `NOT_FOUND` (404).
**Business rules:** the variant is read through `inventory.selectors.get_variant_by_id` and must be active; `0 < deal_price < variant.price`; on a published campaign, the overlap check runs for this variant.
**Query access pattern:** `selectors.list_campaign_items` — one query, `select_related("variant", "variant__product")`, ordered by `created_at`.

### 2.2 Change price, remove — `PATCH` / `DELETE /api/v1/promotions/admin/campaigns/<pk>/items/<item_pk>/`

**Policy key(s):** `promotions.campaign_item.update` (high), `promotions.campaign_item.delete` (medium)
**Access:** staff.
**Request (PATCH):** `{ "deal_price": "225000.00" }`
**Response:** CampaignItem; DELETE answers `data: null`, `message: "Removed."`.
**Error codes:** `VALIDATION_ERROR` (400), `PROMOTIONS_ITEM_PRICE_INVALID` (400), `NOT_FOUND` (404 — also an item of another campaign).

---

## 3. Public storefront

### 3.1 Live campaigns — `GET /api/v1/promotions/public/campaigns/`

**Policy key(s):** `promotions.storefront.campaigns` (low)
**Access:** public. A 200 carries `Cache-Control: public, max-age=60`.
**Response:** a bare array of CampaignPublic (`INTEGRATION.md` §4), soonest-ending first.
**Error codes:** `RATE_LIMIT_EXCEEDED` (429) only.
**Business rules:** live (`live_q`) and at least one product the storefront shows (`inventory.selectors.publicly_visible_q` on the item's product, active variant).
**Query access pattern:** `selectors.list_live_campaigns` — one grouped query, `Count(distinct product, filter=visible)`.

### 3.2 Live campaign products — `GET /api/v1/promotions/public/campaigns/<code>/products/`

**Policy key(s):** `promotions.storefront.campaign_products` (low)
**Access:** public, cacheable for 60 seconds.
**Response:** paginated inventory ProductCards (`inventory.services.published_product_cards`), each with `deal`.
**Error codes:** `NOT_FOUND` (404 — unknown code or not live), `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** visible products only, filtered before paging, ordered by the first time one of their variants was added.
**Query access pattern:** `selectors.live_campaign_product_ids` (one grouped query), then one page of cards: `published_product_cards` prefetches the card data in a fixed number of queries and reads the live deals once.
