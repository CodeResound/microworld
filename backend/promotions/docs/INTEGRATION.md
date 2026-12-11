# Integration — Promotions

**Owner app:** `promotions`
**Version:** 1.2.0
**Status:** Active
**Created:** 2026-12-08

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial contract (ROADMAP.md §20 Phase 1, storefront request PRO-1): campaigns with hand-picked deal prices — 9 staff endpoints and 2 public reads. The deal itself appears on inventory's cards and variants and on orders' cart lines. §19.5 consumer review applied before first publication: window boundaries and end-of-day guidance, code length and case, filter validation, list ordering, the deal code is not a coupon, cross-module field names, overlap and item rules, four new gaps |
| 1.1.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 2 (storefront PRO-2): coupons. Staff CRUD under `admin/coupons/` and the redemption ledger (6 endpoints); new **CouponAdmin** and **CouponRedemption** models and the `CouponAdmin.state`, `CouponAdmin.kind`, `CouponRedemption.kind` enums. Shoppers apply a code through the orders module's cart; the refusal codes `PROMOTIONS_COUPON_*` are defined here. §2 gains `customers` (FK) and the orders inbound calls. A §19.5 consumer review then fixed §3 (pagination, IDs, list params and Times cover coupons), a stale "not built yet" line, the example order number's year, and stated the minimum-spend base, null meanings, what an update may change, the redemption `amount` sign and `customer_email`, and why the ledger and the orders report differ; two gaps added |
| 1.1.1 | 2026-12-08 | AI (Claude Opus 5.5) | §3: a delete answers `data: {}` (the project envelope's empty object), not `data: null` as written since 1.0.0. Docs only |
| 1.2.0 | 2026-12-12 | AI (Claude Opus 5.5) | Campaign description and image (owner request 2026-12-12): CampaignAdmin and CampaignPublic carry `description` and `image_url`; campaign create/update take both (image as multipart); new public campaign image stream |

---

## 1. Module

- **Name:** Promotions — time-boxed sales ("campaigns") in which staff hand-pick variants and give each a deal price. While a campaign is live, every surface that shows or charges a price uses its deal price: product cards and variants show it as `deal` (inventory module), and the cart, checkout and staff-placed orders charge it (orders module). This module owns *why* a price is lower and *for how long*; the price itself stays with the inventory module. It also owns **coupons**: codes a shopper types at checkout that take a percentage or a fixed amount off the lines that are **not** on a deal. A shopper applies one through the orders module's cart; this module decides whether it applies and records each use.
- **Base path:** `/api/v1/promotions/`
- **Auth:** the two `public/…` endpoints need no auth, and a Bearer token sent to them is ignored, never refused. The campaign image stream (`campaigns/<id>/image/`) is public too while the campaign is live; it also reads a staff token, so a valid staff session may preview the image of a campaign in any state. Every other token is ignored there. The `admin/…` endpoints need a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, exception handler, pagination, the `storefront_read` throttle scope, Unicode normalization, BS dates | Responses lose the envelope and error codes; end times lose their BS date |
| `authenticate` | framework | The staff request user behind the `admin/…` access check | Every admin endpoint answers 401/403 |
| `inventory` | FK + service call | A campaign item points at an inventory variant (foreign key); adding one reads the variant's regular price; the public product list renders inventory ProductCards. Inventory reads deals back through a provider this module registers at start-up, so inventory never calls this module directly | No campaign can hold a variant; campaign products cannot be shown; cards and the cart show no deal |
| `audit` | service call | Every staff write records one central audit event | Staff writes fail |
| `customers` | FK | A coupon redemption names the customer who used it (PROTECT: the ledger outlives the account's anonymisation) | No use can be recorded, so no coupon can be charged |

**Consumed by (inbound):** the inventory module reads live deals through the registered provider and shows them as `deal` on ProductCard and on each product-detail variant. The orders module reads them through inventory to price cart lines, checkout and staff-placed orders, and snapshots the campaign on each order line. The orders module also calls this module's coupon services directly: to evaluate the cart's code on every cart read, to evaluate it with the coupon locked and record its use at checkout, and to record a reversal when an order is cancelled.

## 3. Conventions

- **Response:** project envelope `{ success: true, message, data, meta }`. Deletes answer an empty object, `data: {}`, with a `message`.

```json
{ "success": true, "message": "", "data": { "name": "Weekend deals", "code": "WEEKEND-DEALS", "headline": "Five deals, live until Sunday", "description": "Five laptops and two phones at their lowest price this year.", "image_url": "/api/v1/promotions/campaigns/7c1e2a9f-5b3d-4e61-a0c2-9d8f7e6b5a41/image/?v=1796792400000000", "starts_at": "2026-12-10T18:15:00Z", "ends_at": "2026-12-13T18:14:00Z", "ends_at_bs": { "year": 2083, "month": 8, "day": 27, "month_name": "Mangsir", "display": "2083 Mangsir 27" }, "product_count": 5 }, "meta": {} }
```

- **Error:** `{ success: false, error: { code, message, details }, meta }`; `details` holds per-field messages on a `VALIDATION_ERROR` and the clashing variants on `PROMOTIONS_CAMPAIGN_OVERLAP`.

```json
{ "success": false, "error": { "code": "PROMOTIONS_CAMPAIGN_OVERLAP", "message": "A variant is already in another campaign over the same dates.", "details": { "overlaps": ["ZEP-G14-16 is in DASHAIN-SALE"] } }, "meta": {} }
```

- **Auth failures** (admin endpoints only): `AUTHENTICATION_REQUIRED` (401) with no token; `AUTHENTICATION_FAILED` (401) for a bad, expired or revoked token or a shopper's token (`error.details.reason` says which); `PERMISSION_DENIED` (403) for a signed-in account without `is_staff`.
- **Pagination:** five endpoints paginate — the staff campaign list, a campaign's items, a live campaign's products, the staff coupon list and a coupon's redemptions: `?page=` / `?page_size=` (default 20, max 100). Paginated `data` is a **bare array**, with `meta` carrying `count`, `page`, `page_size`, `next`, `previous` (absolute URLs or null). `public/campaigns/` returns a bare, unpaginated array (live campaigns are few).
- **Throttling:** the public endpoints use the per-IP `storefront_read` scope (120/minute, shared with the inventory storefront's reads); the image stream uses `storefront_media`, shared with the other image streams. Staff endpoints use the project default (1000/hour). A trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
- **Caching:** a successful public response carries `Cache-Control: public, max-age=60`, so a campaign can appear or end up to a minute late on a cached page. Prices charged at checkout are never cached.
- **Write statuses:** creates answer 201; updates and deletes 200.
- **Uploads:** a campaign's `image` is sent as `multipart/form-data` on create or PATCH (the other fields go in the same form). JPEG, PNG or WEBP, checked by decoding, not by file name; at most 5 MB and 40 megapixels; anything else is a `VALIDATION_ERROR` on `image`. Send `image` as JSON `null` (or an empty multipart value) to clear it. The file is stored re-encoded without its metadata under a server-generated name; a replaced or cleared file is deleted. Images are never returned as raw paths: read `image_url`.
- **IDs:** UUID strings for campaigns, items, coupons and redemptions. A campaign and a coupon each also have a `code` (two separate sets, one format): 3–40 characters in total, capital letters and digits in hyphen-separated groups (e.g. `WEEKEND-DEALS`). It may be sent in any case and is stored upper-case, so uniqueness ignores case. The public products endpoint is addressed by a campaign's code, case-insensitively; a shopper's coupon code is matched case-insensitively too.
- **Times:** ISO 8601. Responses are UTC (`…Z`). On writes, a datetime **without** an offset is read as **Nepal time** (UTC+05:45); one with an offset is taken as given. `starts_at_bs` / `ends_at_bs` are the Bikram Sambat date in Nepal time: `{ year, month, day, month_name, display }`. A campaign is live from `starts_at` (inclusive) to `ends_at` (exclusive): to end a sale at Nepali midnight on Sunday, send Monday `00:00` (e.g. `2026-12-14T00:00:00+05:45`), not Sunday `23:59`. Send a full date-time. `starts_at` may be in the past; a published campaign is then live at once. The 90-day limit is measured exactly: `ends_at` at most 90 × 24 hours after `starts_at`. A PATCH that sends only one end of the window is checked against the stored other end. The server has no clock endpoint: a countdown runs on the client's clock, and only the cart and checkout decide whether a deal still applies. A coupon's window follows the same rules (offset-less writes are Nepal time; `starts_at` inclusive, `ends_at` exclusive) except that either end may be null (no start, no end) and there is no 90-day limit.
- **Money:** decimal strings with two places, in NPR (`"229000.00"`).
- **List/search/filter/order params:** staff campaign list — `?state=draft|scheduled|live|ended`, `?q=` (case-insensitive substring of name or code, at most 100 characters); another `state` value or a longer `q` is a `VALIDATION_ERROR`. Staff coupon list — `?state=draft|scheduled|active|ended`, `?q=` (case-insensitive substring of code or description, at most 100 characters), same validation. Order is fixed: the staff campaign list by `starts_at` newest first, then name; the coupon list newest created first, then code; a coupon's redemptions newest first; the public list by `ends_at` soonest first, then name; items in the order added. Nothing else filters or sorts.

## 4. Models

**CampaignAdmin** — `{ id, name, code, headline, description, image_url?, starts_at, starts_at_bs:json, ends_at, ends_at_bs:json, is_published, first_published_at?, state:[enum], item_count, created_at, updated_at }`
- `state` is derived when read: `draft` (unpublished), `scheduled` (published, not started), `live`, `ended`.
- `headline` and `description` are `""` when not given (never null). `description` is plain text up to 2000 characters, with line breaks kept; render it as text, not Markdown or HTML.
- `image_url` is a root-relative path to the image stream (`/api/v1/promotions/campaigns/<id>/image/?v=…`), or null without an image. The `?v=` part changes when the campaign is saved, so a replaced image never comes from a stale cache. The stream answers the public only while the campaign is `live`; on the admin screen send the staff token with the image request (for example fetch it and show a blob), or the preview of a draft or scheduled campaign is a 404.
- `first_published_at` is set the first time the campaign is published and never cleared. Once it is set, the code is frozen and the campaign cannot be deleted.
- `item_count` counts all of the campaign's variants, including inactive ones.

**CampaignItem** — `{ id, variant, sku, variant_suffix, product, product_name, product_slug, regular_price, deal_price, is_variant_active, created_at }`
- `variant` and `product` are UUIDs from the inventory module. `regular_price` is the variant's price now; `deal_price` applies only while it stays below `regular_price`.

**CampaignPublic** — `{ name, code, headline, description, image_url?, starts_at, ends_at, ends_at_bs:json, product_count }`
- `description` and `image_url` as on CampaignAdmin; every listed campaign is live, so its `image_url` always loads without a token.
- `product_count` counts the distinct products in the campaign that the storefront shows now (published product, active brand, category and department, active variant).

**Deal** (shown by other modules) — `{ campaign, code, price, ends_at, ends_at_bs:json }`
- The inventory module defines it and puts it on ProductCard (`deal`) and on each product-detail variant; the orders module puts it on each cart line. `campaign` is the campaign's name, `code` its code (the storefront's "Offer Code"), `price` the deal price, `ends_at` when it stops. `null` when no live campaign covers that variant below its regular price.
- `code` is shown, never typed: it is not a coupon, and no endpoint accepts it as one. Coupons are a separate set of codes (§4 CouponAdmin), applied through the orders module's cart.
- Field names differ by module: the orders module's cart line carries the regular price as `regular_price` and its order line as `regular_unit_price`, with the campaign as `campaign_name` / `campaign_code` — the same facts as `campaign` / `code` here.

**ProductCard** (inventory module) — the storefront card, with `deal`; returned by the campaign products endpoint. Its shape is defined in the inventory module's contract.

**CouponAdmin** — `{ id, code, description, kind:[enum], value, max_discount?, min_spend?, starts_at?, starts_at_bs?:json, ends_at?, ends_at_bs?:json, usage_limit?, per_customer_limit, is_published, first_published_at?, state:[enum], net_uses, discount_given, created_at, updated_at }`
- `kind: percent` — `value` is the percentage off (above 0, at most 100); `max_discount`, when set, is the most it takes off in rupees. `kind: fixed` — `value` is the rupees off; `max_discount` is always null.
- `min_spend` is measured over the cart's **orderable** lines (the orders module's `is_available: true`) **not on a deal** (a cart line is on a deal exactly when its `deal` is not null). `min_spend`, `max_discount`, `starts_at`, `ends_at` and `usage_limit` null mean no minimum, no cap, no start, no end and no total limit. `starts_at` / `ends_at` are optional: null means no start or no end (live from `starts_at` inclusive to `ends_at` exclusive).
- `usage_limit` caps the **net uses** across everyone (null = unlimited); `per_customer_limit` (default 1) caps one customer's net uses. Net uses = redemptions minus reversals, so a cancelled order gives its use back.
- `net_uses` and `discount_given` (rupees, decimal string) are the ledger's totals, reversals subtracted.
- `description` is internal: it is never shown to shoppers. `state` is derived when read: `draft` (unpublished), `scheduled` (published, not started), `active`, `ended`. A coupon whose uses ran out stays `active` — compare `net_uses` with `usage_limit`.
- The code freezes once `first_published_at` is set; a coupon with any redemption cannot be deleted.

**CouponRedemption** — `{ id, kind:[enum], customer, customer_email, order, order_number, amount, created_at }`
- One row per use (`redemption`) and one per give-back (`reversal`, written when the order is cancelled). Append-only: rows are never edited or deleted. `order` is the orders module's order UUID; `customer` the customers module's customer UUID. `amount` is the discount the order received, always positive — a `reversal` repeats it, and `kind` says which way it counts. `customer` is never null; `customer_email` is read live from the customers module, so after an account deletion it shows the anonymised address. `net_uses` and `discount_given` count `pending` orders and keep a returned order's use, so they do not equal the orders module's reported `discount`, which leaves out cancelled and returned orders.

**Coupon on a cart** (shown by the orders module) — `{ code, is_applicable, reason?, message?, amount_needed? }`
- The orders module's Cart carries this as `coupon`, with `discount` and `payable_total` beside it. `reason` is one of the refusal codes in §7 (Coupons on the cart) when `is_applicable` is false; `message` is the matching sentence for the shopper; `amount_needed` (rupees) is set only with `PROMOTIONS_COUPON_MIN_SPEND`.

### Worked examples

`GET /api/v1/promotions/admin/campaigns/<id>/` → 200, **CampaignAdmin** (as `data`):

```json
{
  "id": "7c1e2a9f-5b3d-4e61-a0c2-9d8f7e6b5a41",
  "name": "Weekend deals",
  "code": "WEEKEND-DEALS",
  "headline": "Five deals, live until Sunday",
  "description": "Five laptops and two phones at their lowest price this year.",
  "image_url": "/api/v1/promotions/campaigns/7c1e2a9f-5b3d-4e61-a0c2-9d8f7e6b5a41/image/?v=1796792400000000",
  "starts_at": "2026-12-10T18:15:00Z",
  "starts_at_bs": { "year": 2083, "month": 8, "day": 25, "month_name": "Mangsir", "display": "2083 Mangsir 25" },
  "ends_at": "2026-12-13T18:14:00Z",
  "ends_at_bs": { "year": 2083, "month": 8, "day": 27, "month_name": "Mangsir", "display": "2083 Mangsir 27" },
  "is_published": true,
  "first_published_at": "2026-12-09T05:00:00Z",
  "state": "live",
  "item_count": 5,
  "created_at": "2026-12-08T10:00:00Z",
  "updated_at": "2026-12-09T05:00:00Z"
}
```

`GET /api/v1/promotions/admin/campaigns/<id>/items/` → 200, list[**CampaignItem**] (one row shown):

```json
{
  "id": "0b9f3c55-2e41-4f7a-8d16-c4a1b2e3f405",
  "variant": "5a6b7c8d-1e2f-4a3b-9c4d-5e6f7a8b9c0d",
  "sku": "ZEP-G14-16",
  "variant_suffix": "16GB",
  "product": "1f2e3d4c-5b6a-4978-8a9b-0c1d2e3f4a5b",
  "product_name": "Zephyrus G14",
  "product_slug": "zephyrus-g14",
  "regular_price": "250000.00",
  "deal_price": "229000.00",
  "is_variant_active": true,
  "created_at": "2026-12-08T10:05:00Z"
}
```

A **Deal**, as it appears on a card's `deal`:

```json
{ "campaign": "Weekend deals", "code": "WEEKEND-DEALS", "price": "229000.00", "ends_at": "2026-12-13T18:14:00Z", "ends_at_bs": { "year": 2083, "month": 8, "day": 27, "month_name": "Mangsir", "display": "2083 Mangsir 27" } }
```

`GET /api/v1/promotions/admin/coupons/<id>/` → 200, **CouponAdmin** (as `data`):

```json
{
  "id": "4d3c2b1a-0f9e-4d8c-b7a6-5e4d3c2b1a0f",
  "code": "DASHAIN10",
  "description": "Dashain newsletter",
  "kind": "percent",
  "value": "10.00",
  "max_discount": "5000.00",
  "min_spend": "20000.00",
  "starts_at": null,
  "starts_at_bs": null,
  "ends_at": "2026-12-31T18:15:00Z",
  "ends_at_bs": { "year": 2083, "month": 9, "day": 17, "month_name": "Poush", "display": "2083 Poush 17" },
  "usage_limit": 500,
  "per_customer_limit": 1,
  "is_published": true,
  "first_published_at": "2026-12-08T11:00:00Z",
  "state": "active",
  "net_uses": 42,
  "discount_given": "131250.00",
  "created_at": "2026-12-08T10:50:00Z",
  "updated_at": "2026-12-08T11:00:00Z"
}
```

`GET /api/v1/promotions/admin/coupons/<id>/redemptions/` → 200, list[**CouponRedemption**] (one row shown):

```json
{ "id": "8a7b6c5d-4e3f-4a2b-9c1d-0e9f8a7b6c5d", "kind": "redemption", "customer": "2b3c4d5e-6f70-4812-9a3b-4c5d6e7f8091", "customer_email": "sita@example.com", "order": "9f8e7d6c-5b4a-4392-8170-6f5e4d3c2b1a", "order_number": "MW-2026-000042", "amount": "3125.00", "created_at": "2026-12-09T08:30:00Z" }
```

A cart's **coupon** that stopped applying, as the orders module returns it:

```json
{ "code": "DASHAIN10", "is_applicable": false, "reason": "PROMOTIONS_COUPON_MIN_SPEND", "message": "Add Rs. 1500.00 more of items not on a deal to use this code.", "amount_needed": "1500.00" }
```

## 5. Enums

- `CampaignAdmin.state`: `draft` | `scheduled` | `live` | `ended`
- `CouponAdmin.state`: `draft` | `scheduled` | `active` | `ended`
- `CouponAdmin.kind`: `percent` | `fixed`
- `CouponRedemption.kind`: `redemption` | `reversal`

## 6. Dependency order

- A campaign needs nothing; create it first.
- A campaign item needs a campaign and an active inventory variant `(inventory module)`.
- A public campaign needs to be published, inside its window, and to hold at least one variant of a product the storefront shows.
- A coupon needs nothing; it applies to carts once published. A redemption needs a coupon, a customer `(customers module)` and an order `(orders module)`; it is written only by checkout.

**Start here:** staff — `POST /api/v1/promotions/admin/campaigns/` (deals) or `POST /api/v1/promotions/admin/coupons/` (codes). Storefront — `GET /api/v1/promotions/public/campaigns/`.

## 7. Endpoints

### Campaigns — `/api/v1/promotions/admin/campaigns/`

**Use it when:** the admin campaigns screen — the list with its state filter, the create form, and the edit form, including the publish switch.
**Methods:**
- `GET /api/v1/promotions/admin/campaigns/` — paginated list, newest start first (permission: `promotions.campaign.list`, risk: low)
- `POST /api/v1/promotions/admin/campaigns/` — create (permission: `promotions.campaign.create`, risk: medium)
- `GET /api/v1/promotions/admin/campaigns/<id>/` — one campaign (permission: `promotions.campaign.read`, risk: low)
- `PATCH /api/v1/promotions/admin/campaigns/<id>/` — partial update, including `is_published` (permission: `promotions.campaign.update`, risk: high)
- `DELETE /api/v1/promotions/admin/campaigns/<id>/` — delete a never-published campaign (permission: `promotions.campaign.delete`, risk: medium)
**Send (create/update):**
- create: `name` (required, at most 150), `code` (required), `starts_at` and `ends_at` (required), `headline` (optional, at most 200), `description` (optional, at most 2000, plain text), `image` (optional file; send the request as `multipart/form-data` to include it), `is_published` (optional, default `false`)
- update: any subset of the same fields; `image: null` clears the image
**Returns:** CampaignAdmin (list: list[CampaignAdmin]).
**Requires state:** an administrator token. Update and delete need the campaign to exist.
**Side effects:**
- Every write records one audit event `(audit module)`.
- Publishing, or changing the window of a published campaign, changes what shoppers see and pay from the moment the campaign is live: cards and variants show its deal and the cart and checkout charge it `(inventory module, orders module)`. Unpublishing, or ending it early, returns every variant to its regular price at once.
- Delete removes the campaign's items, and its image file, with it.
- A replaced or cleared image file is deleted from storage; the new `image_url` differs from the old one.
**Notes:**
- `ends_at` must be after `starts_at` and at most 90 days later.
- Publishing, or moving the window of a published campaign, re-checks every variant: none may be in another published campaign whose window overlaps.
- The code can change only while `first_published_at` is null.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or malformed field, a code not matching the pattern, a blank name, a `description` over 2000 characters, an `image` that is not a JPEG, PNG or WEBP within 5 MB; per field in `error.details`.
- `PROMOTIONS_CAMPAIGN_WINDOW_INVALID` (400) — the end is not after the start, or the window is longer than 90 days.
- `PROMOTIONS_CAMPAIGN_CODE_TAKEN` (409) — another campaign has this code.
- `PROMOTIONS_CAMPAIGN_CODE_LOCKED` (409) — a code change on a campaign that has been published.
- `PROMOTIONS_CAMPAIGN_OVERLAP` (409) — publishing, or moving the window, would put a variant in two published campaigns at once; `error.details.overlaps` lists `"<sku> is in <code>"`.
- `PROMOTIONS_CAMPAIGN_DELETE_BLOCKED` (409) — the campaign has been published; unpublish it instead.
- `NOT_FOUND` (404) — no campaign with this id.

### Campaign variants — `/api/v1/promotions/admin/campaigns/<id>/items/`

**Use it when:** the campaign's products tab — picking variants, setting each deal price against its regular price, and removing them.
**Methods:**
- `GET /api/v1/promotions/admin/campaigns/<id>/items/` — paginated, in the order added (permission: `promotions.campaign_item.list`, risk: low)
- `POST /api/v1/promotions/admin/campaigns/<id>/items/` — add a variant (permission: `promotions.campaign_item.create`, risk: high)
- `PATCH /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/` — change its deal price (permission: `promotions.campaign_item.update`, risk: high)
- `DELETE /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/` — remove it (permission: `promotions.campaign_item.delete`, risk: medium)
**Send (create/update):**
- create: `variant` (UUID of an inventory variant), `deal_price` (decimal)
- update: `deal_price`
**Returns:** CampaignItem (list: list[CampaignItem]).
**Requires state:** the campaign exists. To add, the variant exists and is active, and is not already in this campaign.
**Side effects:**
- Every write records one audit event `(audit module)`.
- On a live campaign the change is immediate: the variant's card, variant entry and cart lines show the new deal or lose it, and checkout charges accordingly `(inventory module, orders module)`.
**Notes:**
- The deal price must be above zero and below the variant's regular price when it is set. If the regular price later falls to or below it, the deal stops applying until the regular price rises again.
- Add the variant the storefront card shows (the product's default variant, else its first active one) for the card to carry the deal. Other variants still carry it on the product page and in the cart.
- Variants may be added to a campaign in any state, including live (effective at once) and ended (no effect). Adding to a published one runs the overlap check for that variant. Changing a deal price runs no overlap check: it does not move a window.
- Two windows overlap when each starts before the other ends; an ended campaign therefore clashes only with a window that starts before it ended.
- A deal whose regular price has fallen to or below it is dormant: no flag marks it; compare `regular_price` with `deal_price` in the list.
**Errors:**
- `VALIDATION_ERROR` (400) — `variant` not a UUID or `deal_price` not a decimal; per field in `error.details`.
- `PROMOTIONS_ITEM_VARIANT_INVALID` (400) — no active variant has this id. It is 400 rather than 404 because the variant is a value in the request body, not the resource in the URL.
- `PROMOTIONS_ITEM_PRICE_INVALID` (400) — the deal price is zero or less, or not below the regular price; the message gives the limit.
- `PROMOTIONS_ITEM_DUPLICATE` (409) — the variant is already in this campaign; change its price instead.
- `PROMOTIONS_CAMPAIGN_OVERLAP` (409) — the campaign is published and the variant is in another published campaign over overlapping dates.
- `NOT_FOUND` (404) — no such campaign, or no such item in this campaign.

### Live campaigns — `/api/v1/promotions/public/campaigns/` — **PUBLIC**

**Use it when:** the home deals strip's title, subtitle, banner, description and countdown ("Five deals, live until Sunday"), and a deals page header.
**Methods:**
- `GET /api/v1/promotions/public/campaigns/` — every live campaign, soonest-ending first (permission: `promotions.storefront.campaigns`, risk: low)
**Send (create/update):** none.
**Returns:** list[CampaignPublic].
**Requires state:** none. Only published campaigns inside their window that hold at least one product the storefront shows are listed.
**Side effects:** none.
**Notes:**
- `[]` when nothing is live: hide the strip.
**Errors:**
- none (only `RATE_LIMIT_EXCEEDED` 429).

### Live campaign products — `/api/v1/promotions/public/campaigns/<code>/products/` — **PUBLIC**

**Use it when:** the products in a deals strip or on a deals page.
**Methods:**
- `GET /api/v1/promotions/public/campaigns/<code>/products/` — paginated ProductCards (permission: `promotions.storefront.campaign_products`, risk: low)
**Send (create/update):** none.
**Returns:** list[ProductCard] (inventory module), each with its `deal`.
**Requires state:** the campaign with this code is live.
**Side effects:** none.
**Notes:**
- Products appear in the order their first variant was added; products the storefront does not show are left out before paging.
- A card's `deal` is null when the campaign holds only a variant other than the one the card shows; the product page then shows the deal on that variant.
**Errors:**
- `NOT_FOUND` (404) — no campaign with this code, or it is not live (draft, scheduled or ended).

### Campaign image — `/api/v1/promotions/campaigns/<id>/image/` — **PUBLIC**

**Use it when:** showing a campaign's banner: load it from the `image_url` a campaign response carries, never by building the path.
**Methods:**
- `GET /api/v1/promotions/campaigns/<id>/image/` — the image bytes (permission: `promotions.storefront.campaign_image`, risk: low)
**Send (create/update):** none.
**Returns:** the image file (JPEG, PNG or WEBP), not JSON.
**Requires state:** the campaign has an image and is `live`; or the request carries a staff token, which may preview it in any state.
**Side effects:** none.
**Notes:**
- A public response is cacheable for a day (`Cache-Control: public, max-age=86400`); the URL is versioned, so a replaced image arrives under a new URL. A staff preview is `private, no-store`.
- Once the campaign ends the public gets a 404; drop the banner with the campaign.
**Errors:**
- `NOT_FOUND` (404) — no campaign with this id, a malformed id, no image, or the campaign is not live and the caller is not staff. Not JSON-wrapped differently from other 404s: the body is the standard error envelope.
- `RATE_LIMIT_EXCEEDED` (429) — wait for `Retry-After`.

### Coupons — `/api/v1/promotions/admin/coupons/`

**Use it when:** the admin coupons screen — the list with uses and discount given, the create form and the edit form, including the publish switch.
**Methods:**
- `GET /api/v1/promotions/admin/coupons/` — paginated list, newest first (permission: `promotions.coupon.list`, risk: low)
- `POST /api/v1/promotions/admin/coupons/` — create (permission: `promotions.coupon.create`, risk: high)
- `GET /api/v1/promotions/admin/coupons/<id>/` — one coupon (permission: `promotions.coupon.read`, risk: low)
- `PATCH /api/v1/promotions/admin/coupons/<id>/` — partial update, including `is_published` (permission: `promotions.coupon.update`, risk: high)
- `DELETE /api/v1/promotions/admin/coupons/<id>/` — delete a never-used coupon (permission: `promotions.coupon.delete`, risk: medium)
**Send (create/update):**
- create: `code` (required), `kind` (required), `value` (required), `max_discount`, `min_spend`, `starts_at`, `ends_at`, `usage_limit` (at least 1), `per_customer_limit` (1–1000, default 1), `description` (at most 500), `is_published` (default `false`) — every optional one may be `null` where the model allows it
- update: any subset of the same fields. Only `code` freezes (once published); `kind`, `value`, the cap, minimum spend, window and limits stay editable on a used coupon and apply to future uses only. `usage_limit` may be set below `net_uses`: the coupon is then used up. A PATCH sending one end of the window is checked against the stored other end.
**Returns:** CouponAdmin (list: list[CouponAdmin]).
**Requires state:** an administrator token. Update and delete need the coupon to exist; delete needs it never to have been used.
**Side effects:**
- Every write records one audit event `(audit module)`.
- A published coupon can be applied to carts at once. A change to a coupon applies to every cart holding its code on the cart's next read, and checkout's total check refuses a total shown before the change `(orders module)`.
**Notes:**
- `starts_at` / `ends_at` follow §3 Times (no offset = Nepal time). List filters: `?state=draft|scheduled|active|ended`, `?q=` (substring of code or description, at most 100 characters); another `state` value is a `VALIDATION_ERROR`. Order: newest created first, then code.
- Codes share the campaign code format (§3 IDs) but are a separate set: a coupon and a campaign may not be told apart by format, and a campaign code typed as a coupon is `PROMOTIONS_COUPON_UNKNOWN`.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or malformed field, a code not matching the pattern, an unknown `kind`, `usage_limit` below 1, `per_customer_limit` outside 1–1000; per field in `error.details`.
- `PROMOTIONS_COUPON_VALUE_INVALID` (400) — a percentage outside 0–100, a fixed value of 0 or less, a cap on a fixed coupon or a cap of 0 or less, or a negative minimum spend; `error.details` names the field.
- `PROMOTIONS_COUPON_WINDOW_INVALID` (400) — `ends_at` not after `starts_at`.
- `PROMOTIONS_COUPON_CODE_TAKEN` (409) — another coupon has this code.
- `PROMOTIONS_COUPON_CODE_LOCKED` (409) — a code change on a coupon that has been published.
- `PROMOTIONS_COUPON_DELETE_BLOCKED` (409) — the coupon has been used; unpublish it instead.
- `NOT_FOUND` (404) — no coupon with this id.

### Coupon redemptions — `/api/v1/promotions/admin/coupons/<id>/redemptions/`

**Use it when:** the coupon's redemptions tab — who used it, on which order, for how much, and which uses were given back.
**Methods:**
- `GET /api/v1/promotions/admin/coupons/<id>/redemptions/` — paginated, newest first (permission: `promotions.coupon_redemption.list`, risk: medium)
**Send (create/update):** none.
**Returns:** list[CouponRedemption].
**Requires state:** an administrator token; the coupon exists.
**Side effects:** none.
**Notes:**
- Rows are written only by the orders module: one `redemption` when an order is placed with the coupon, one `reversal` when that order is cancelled. A returned order keeps its redemption.
- `order` opens the order in the orders module's staff detail (`GET /api/v1/orders/admin/<id>/`).
**Errors:**
- `NOT_FOUND` (404) — no coupon with this id.

### Coupons on the cart — the refusal codes (served by the orders module)

**Use it when:** the checkout coupon field: showing why a code was refused, or why a code on the cart no longer applies.
**Methods:**
- none in this module — the shopper applies and removes a code with `POST` / `DELETE /api/v1/orders/cart/coupon/` (permissions `orders.cart.apply_coupon`, `orders.cart.remove_coupon`) `(orders module)`.
**Send (create/update):** none.
**Returns:** none.
**Requires state:** none.
**Side effects:** none.
**Notes:**
- A code is checked in this order, and the first failure is the answer: unknown, not started, expired, used up, already used by this customer, nothing eligible, below the minimum spend. On apply each is a 400 with that code; on a cart read the cart keeps the code and shows it as `is_applicable: false` with the same code as `reason`.
- The discount is a percentage (half up, to the paisa, then capped) or a fixed amount, of the cart's orderable lines that are not on a deal, never more than those lines are worth. The orders module spreads it over those lines in proportion to their value and records each line's share.
**Errors:**
- `PROMOTIONS_COUPON_UNKNOWN` (400) — no published coupon has this code.
- `PROMOTIONS_COUPON_NOT_STARTED` (400) — `starts_at` is in the future; the message names the BS date it starts.
- `PROMOTIONS_COUPON_EXPIRED` (400) — `ends_at` has passed.
- `PROMOTIONS_COUPON_EXHAUSTED` (400) — the net uses reached `usage_limit`.
- `PROMOTIONS_COUPON_ALREADY_USED` (400) — this customer's net uses reached `per_customer_limit`.
- `PROMOTIONS_COUPON_NOTHING_ELIGIBLE` (400) — every orderable line in the cart is on a deal.
- `PROMOTIONS_COUPON_MIN_SPEND` (400) — the lines not on a deal total less than `min_spend`; `error.details.amount_needed` (and the cart's `coupon.amount_needed`) is how much more.

## 8. Flows

**Run a weekend sale (staff)**
1. `POST /api/v1/promotions/admin/campaigns/` with `name`, `code: "weekend-deals"`, `starts_at: "2026-12-11T00:00:00"`, `ends_at: "2026-12-13T23:59:00"` (Nepal time) → 201 CampaignAdmin, `state: "draft"`; keep `id`.
   - `PROMOTIONS_CAMPAIGN_CODE_TAKEN` → choose another code.
2. Optional banner: `PATCH /api/v1/promotions/admin/campaigns/<id>/` multipart `image=<file>` → 200 with `image_url`.
   - `VALIDATION_ERROR` on `image` → JPEG, PNG or WEBP up to 5 MB.
3. For each variant: `POST /api/v1/promotions/admin/campaigns/<id>/items/` `{ variant, deal_price }` → 201 CampaignItem.
   - `PROMOTIONS_ITEM_PRICE_INVALID` → show the regular price beside the field.
4. `PATCH /api/v1/promotions/admin/campaigns/<id>/` `{ is_published: true }` → 200, `state: "scheduled"` (or `"live"` if the start has passed).
   - `PROMOTIONS_CAMPAIGN_OVERLAP` → show `error.details.overlaps`; remove those variants or move the dates.
5. At `starts_at` the deal prices show and are charged; at `ends_at` they stop, with no further call.

**Show the deals strip (visitor)**
1. `GET /api/v1/promotions/public/campaigns/` → list[CampaignPublic]; take the first: `headline` as the subtitle, `image_url` as the banner (when not null), `description` as the body text, `ends_at` for the countdown.
   - `[]` → hide the strip.
2. `GET /api/v1/promotions/public/campaigns/<code>/products/?page_size=12` → ProductCards; show `deal.price` with `price` struck through.
   - `NOT_FOUND` → the campaign ended between the calls; reload step 1.
3. "Add to cart" posts the card's `default_variant` to the cart `(orders module)`; the cart line's `unit_price` is the deal price while it is live.

**Run a coupon (staff)**
1. `POST /api/v1/promotions/admin/coupons/` `{ code: "DASHAIN10", kind: "percent", value: "10", max_discount: "5000", min_spend: "20000", ends_at: "2027-01-01T00:00:00", usage_limit: 500, is_published: true }` → 201 CouponAdmin (`state: "active"`).
   - `PROMOTIONS_COUPON_VALUE_INVALID` → fix the field in `error.details`.
   - `PROMOTIONS_COUPON_CODE_TAKEN` → choose another code.
2. Shoppers use it at checkout `(orders module)`; `GET /api/v1/promotions/admin/coupons/<id>/` shows `net_uses` and `discount_given`.
3. `GET /api/v1/promotions/admin/coupons/<id>/redemptions/` → the ledger; a cancelled order shows a `reversal` row.
4. To stop it: `PATCH /api/v1/promotions/admin/coupons/<id>/` `{ is_published: false }`. Carts holding it show it as `PROMOTIONS_COUPON_UNKNOWN`; a checkout with a total shown before is refused with the current total.

**Use a coupon (shopper — the calls are the orders module's)**
1. `POST /api/v1/orders/cart/coupon/` `{ code }` → 200 Cart with `coupon`, `discount`, `payable_total`.
   - Any `PROMOTIONS_COUPON_*` (400) → show `error.message` under the field; with `PROMOTIONS_COUPON_MIN_SPEND` also `error.details.amount_needed`.
2. `POST /api/v1/orders/checkout/` `{ address, expected_total: <payable_total> }` → 201; the order shows `coupon_code` and `discount_amount`, each line its share.
   - `ORDERS_CHECKOUT_PRICE_CHANGED` (409) → the coupon stopped applying (or a price moved) since the cart was read; re-read the cart.

**End a sale early (staff)**
1. `PATCH /api/v1/promotions/admin/campaigns/<id>/` `{ is_published: false }` (or an `ends_at` in the past) → 200; every variant returns to its regular price at once. A cart then shows the regular price, and a checkout with the old total is refused with the current one `(orders module)`.

## 9. Gaps

- **One coupon per cart.** Applying a second code replaces the first; codes do not stack.
- **Coupons are online-only.** Staff-placed orders take no coupon (owner decision in `concepts/promotions.txt`).
- **No bulk or single-use codes, no free-shipping coupons, no category or brand restrictions.** A coupon applies to every line not on a deal.
- **Refusal codes are 400s on an orders endpoint.** They are defined here because the rules are this module's; the orders module passes them through unchanged.
- **Shoppers cannot read a coupon's terms.** No public endpoint describes a code (minimum spend, cap, expiry); the storefront advertises codes in its own copy. The start date of a not-yet-started coupon appears only in the refusal's `message`, which is not contractual.
- **No dedicated throttle on applying codes.** The orders cart coupon endpoint runs under the project default (1000/hour per customer).
- **No coupon report beyond the ledger.** Net uses and discount given are per coupon; the orders module's sales reports show the total discount per day.
- **No percentage, category-wide or brand-wide deals, and no bundles.** Each variant is priced by hand (owner decision, 2026-12-08).
- **Deals do not move listing filters or sorts.** The inventory listing's price filters and price ordering use the regular price.
- **An overlap the check misses is resolved, not refused.** Two staff saving at the same moment can leave one variant in two published campaigns; every surface then uses the lower deal price, the earlier end, then the code, so all agree.
- **No campaign performance report.** Order lines carry `campaign_code`, but no endpoint sums sales per campaign yet.
- **The deals strip may lag a minute.** Public responses are cacheable for 60 seconds; the cart and checkout always use the live price.
- **Not-found is the generic `NOT_FOUND`.** This module declares no per-resource not-found code.
- **Overlap details are text.** `error.details.overlaps` holds strings like `"ZEP-G14-16 is in DASHAIN-SALE"`, not structured pairs; highlight rows by matching the SKU at the start.
- **Published campaigns are never deleted and there is no archive.** The staff list grows; filter with `?state=`.
- **One image per campaign, no size guidance.** The server neither crops nor resizes and returns no width or height; the storefront's layout decides the proportions. There is no alt-text field (use `name` or `headline`).
- **Success messages are not a contract.** Show them as given, or ignore them; do not branch on their text.
