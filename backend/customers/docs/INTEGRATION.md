# Integration — Customers

**Owner app:** `customers`
**Version:** 1.1.0
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial integration contract — 28 endpoints: public account/session surface, customer self-service (profile, consents, addresses, wishlist, reviews, activity), public product reviews, staff admin oversight and review moderation |
| 1.0.1 | 2026-08-18 | AI (Claude Fable 5) | §19.5 consumer-review fixes: session lifetimes and the 5-device ceiling stated; lockout semantics (per-account, no `Retry-After`) stated; password validator set listed; `meta.rating.count` declared authoritative for the aggregate; refresh single-flight guidance; three residuals added to §9 |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | Moderation queue: `?customer=` and `?status=all`; ReviewModeration gains `edited_at` (admin-portal requests 4.7, 4.9). Additive |
| 1.0.2 | 2026-09-26 | AI (Claude Opus 5.5) | §2 inbound note brought up to date: orders is live and also reads the store-wide `product_viewed` count for its trading report. No endpoint change |

---

## 1. Module

- **Name:** Customers — everything the store knows about a shopper: self-service accounts (register/login/session), profile and consent preferences, the address book, wishlist, product reviews with a moderation lifecycle, and the append-only activity log ("recently viewed" for the shopper, a full behavioural timeline for administrators). Customer identity is entirely separate from staff identity — a staff token never works here and a customer token never works on staff endpoints.
- **Base path:** `/api/v1/customers/`
- **Auth:** Three surfaces. Endpoints marked **PUBLIC** need no auth (register, login, refresh, public product reviews). The `/me/…` self-service endpoints and logout need a Bearer **customer** access token (obtained from login/refresh) — every record is ownership-scoped to the caller. The `/admin/…` endpoints need a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, pagination, global exception handler, throttle scopes (`customer_register` 10/hour/IP, `customer_login_ip` 20/min/IP, `customer_refresh` 60/min/IP, `customer_activity` 120/min, and inventory's `storefront_read` 120/min reused on public reviews), Unicode normalization of user-entered text | Responses lose the `{ success, message, data, meta }` shape; pagination meta and the 401/403/404/429 codes disappear; the account endpoints lose their anti-abuse rate limits |
| `authenticate` | framework | Supplies the staff request user for the admin-oversight gate (`is_authenticated` + `is_staff`); FK target for `Review.moderated_by` (which staff account moderated a review) | Every `/admin/…` endpoint returns 401/403 for everyone; moderation verdicts lose their author attribution |
| `inventory` | FK | Wishlist items (CASCADE), reviews (PROTECT — review history outlives catalogue edits), and activity events (SET_NULL) all reference inventory products; wishlist and recently-viewed responses embed inventory's public **ProductCard** shape; wishlist add and review submit require the product to be `published` | Wishlist, reviews, and product-scoped activity cannot exist at all; the storefront product cards inside wishlist/recently-viewed responses have no source |
| `audit` | service call | Staff actions — block, restore, review moderation — emit one central audit event through the audit module's `record_event` service | Those admin mutations fail (the emit is synchronous inside the write path); oversight actions lose their accountability trail |

**Consumed by (inbound):** the `orders` module references `Customer` on orders (nullable only for a walk-in counter sale). It snapshots `Address` rows at placement, never holding live references, and logs `order_placed` activity events. Its trading report reads the store-wide `product_viewed` count through the customers selector `count_activity_events`. All of this is service-level coupling; no customers endpoint is involved.

## 3. Conventions

- **Response:** project envelope — `{ success: true, message, data, meta }`. `message` is often an empty string; several deletes/actions return a message with empty `data`.
- **Error:** `{ success: false, error: { code, message, details }, meta }` — `details` carries per-field messages on validation failures.

```json
{ "success": true, "message": "Logged in.", "data": { "access": "eyJhbGciOi…", "refresh": "3q2xw…48-byte-opaque…", "customer": { "…Profile…": "" } }, "meta": {} }
```

```json
{ "success": false, "error": { "code": "CUSTOMERS_REVIEW_DUPLICATE", "message": "You have already reviewed this product — edit your review instead.", "details": {} }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) — no token; `AUTHENTICATION_FAILED` (401) — bad/expired token, revoked or expired session, wrong token kind (staff token on a customer endpoint), blocked account, or a session predating a password change; `PERMISSION_DENIED` (403) — authenticated but not an administrator, on `/admin/…` only. PUBLIC endpoints never return these.
- **Domain error statuses:** `CUSTOMERS_ACCOUNT_LOCKED` returns **429**; `CUSTOMERS_CREDENTIALS_INVALID`, `CUSTOMERS_ACCOUNT_BLOCKED`, `CUSTOMERS_REFRESH_INVALID`, `CUSTOMERS_REFRESH_REUSED` return **401**; every other `CUSTOMERS_*` code returns **400**. Missing records return the generic `NOT_FOUND` (404).
- **Ownership scoping:** on the `/me/…` surface, every id-addressed record (address, wishlist item, review) is looked up **within the calling customer's records only** — another customer's record returns `NOT_FOUND` (404), never 403. Do not treat a 404 as proof of non-existence.
- **Two token surfaces:** customer access tokens are short-lived (15 min) JWTs carrying `token_kind: "customer"`; the refresh credential is an opaque string (not a JWT), single-use, rotated on every refresh. Reusing an already-rotated refresh token revokes every session in its family — the client must then log in again. Staff tokens (from the authenticate module) are rejected on customer endpoints and vice versa.
- **Throttling:** scoped throttles **replace** the project defaults on their endpoints (they do not stack): register 10/hour/IP, login 20/minute/IP, refresh 60/minute/IP, activity tracking 120/minute per customer, public reviews 120/minute/IP (`storefront_read`, shared with the inventory storefront). A trip returns `RATE_LIMIT_EXCEEDED` (429) with a `Retry-After` header (seconds). Everything else uses the project defaults (100/hour anonymous, 1000/hour authenticated).
- **Write statuses:** creates (register, address, wishlist add, review submit, activity track) return **201**; login/refresh/updates/actions return **200**; deletes return **200** with a confirmation `message` (never 204).
- **Pagination:** exactly four endpoints paginate — public product reviews, admin customer list, admin activity timeline, and the moderation queue: `?page=` / `?page_size=` (default 20, max 100); paginated `data` is a **bare array** with `meta` carrying `count`, `page`, `page_size`, `next`, `previous`. **Every other list endpoint returns an unpaginated bare array in `data`** (addresses, wishlist, own reviews, recently viewed).
- **Rating aggregate:** the public reviews response carries `meta.rating = { average, count }` alongside the pagination keys — `average` is derived from **published** reviews only, rounded to 1 decimal, `null` when there are none; it is never stored on the product.
- **IDs:** UUID strings. `device_id` is a client-chosen stable string identifying the device/browser (pick once, persist locally, reuse on every login from that device).
- **Times:** ISO 8601 UTC. `date_of_birth` is a plain `YYYY-MM-DD` date.
- **List/search/filter/order params:**
  - Public reviews: `?product=<uuid>` (**required**), `?page=`/`?page_size=`. No sort/filter params — newest first, fixed.
  - Admin customer list: `?q=` (substring over name/email/phone, typo-tolerant on name), `?status=active` | `?status=blocked` (omitted/other = all), `?page=`/`?page_size=`.
  - Moderation queue: `?status=` (`pending` default | `published` | `rejected` | `all`), `?customer=<uuid>` (one customer's reviews), `?page=`/`?page_size=`. Anything else is a `VALIDATION_ERROR`. Oldest first (queue order).
  - Admin activity timeline: `?page=`/`?page_size=` only. Newest first.

## 4. Models

**Profile** — `{ id, email, name, phone, gender:[enum], date_of_birth?, newsletter_opt_in, marketing_opt_in, preferred_channel:[enum], created_at }`
- `email` is read-only after registration (no change flow yet). The password never appears in any shape.

**LoginResult** — `{ access, refresh, customer:Profile }`
- `access` is the customer JWT (put it in `Authorization: Bearer …`); `refresh` is the opaque rotating refresh credential. Refresh returns `{ access, refresh }` only.

**Address** — `{ id, label, recipient_name, phone, street, city, district, landmark, is_default_shipping, is_default_billing, created_at, updated_at }`
- At most one default shipping and one default billing per customer; the first address created becomes both automatically.

**WishlistItem** — `{ id, product:ProductCard, created_at }`
- `product` is inventory's public **ProductCard** shape exactly as defined in the inventory module's integration contract §4 (`id, name, slug, brand_name, category_slug, short_description, is_featured, price?, compare_at_price?, availability:[enum], primary_image?:json`). Image URLs inside it are relative paths to inventory's media endpoints.

**ReviewOwn** — `{ id, product, product_name, product_slug, rating, title, body, status:[enum], is_edited, moderation_note, created_at, updated_at }`
- The owner's view: includes moderation `status` and the staff `moderation_note` (how a rejection reason reaches the customer). Moderator identity/timestamps are never exposed.

**ReviewPublic** — `{ id, reviewer, rating, title, body, is_edited, created_at }`
- The storefront view: `reviewer` is the customer's display name only — no customer id or email, no moderation fields.

**ReviewModeration (admin)** — `{ id, customer_email, customer_name, product, product_name, rating, title, body, status:[enum], is_edited, edited_at?, moderation_note, created_at }`
- `edited_at` is when the customer last edited the text. Moderation does not change it. It is null if the review was never edited, and for older edits made before this field existed that were moderated since.

**ActivityTrack (input only)** — send `{ event_type:[enum], product?, search_query? }`
- `product` (UUID) required when `event_type` is `product_viewed`; `search_query` required when `product_searched`. Only those two event types may be sent; the rest are recorded server-side. Returns a confirmation message, no body payload.

**RecentlyViewed** — `{ product:ProductCard, created_at }`
- One entry per distinct product, newest first, max 20; `created_at` is the latest view.

**ActivityEventAdmin** — `{ id, event_type:[enum], product?, product_name?, search_query, metadata:json, created_at }`
- `metadata` holds event-specific detail, e.g. consent changes as `{ "<field>": { "from": …, "to": … } }`.

**CustomerAdminList** — `{ id, email, name, phone, is_active, last_login_at?, created_at }`

**CustomerAdminDetail** — CustomerAdminList plus `{ gender:[enum], date_of_birth?, newsletter_opt_in, marketing_opt_in, preferred_channel:[enum], blocked_reason, addresses:[Address] }`

### Worked examples

`POST /api/v1/customers/me/reviews/` → 201, **ReviewOwn** (as `data`):

```json
{
  "id": "7c1d2e3f-4a5b-4c6d-8e9f-0a1b2c3d4e5f",
  "product": "3f8e2a10-6c1d-4b7a-9e52-8d4f0a1b2c3d",
  "product_name": "MacBook Air M3",
  "product_slug": "macbook-air-m3",
  "rating": 5,
  "title": "Great battery",
  "body": "Two days per charge.",
  "status": "pending",
  "is_edited": false,
  "moderation_note": "",
  "created_at": "2026-08-18T09:20:00Z",
  "updated_at": "2026-08-18T09:20:00Z"
}
```

`GET /api/v1/customers/public/reviews/?product=3f8e2a10-…` → paginated list[**ReviewPublic**] with the rating aggregate in `meta`:

```json
{
  "success": true,
  "message": "",
  "data": [
    { "id": "7c1d2e3f-4a5b-4c6d-8e9f-0a1b2c3d4e5f", "reviewer": "Sita Sharma", "rating": 5, "title": "Great battery", "body": "Two days per charge.", "is_edited": false, "created_at": "2026-08-18T09:20:00Z" }
  ],
  "meta": { "count": 1, "page": 1, "page_size": 20, "next": null, "previous": null, "rating": { "average": 5.0, "count": 1 } }
}
```

`GET /api/v1/customers/me/wishlist/` → unpaginated list[**WishlistItem**] (as `data`):

```json
[
  {
    "id": "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
    "product": {
      "id": "3f8e2a10-6c1d-4b7a-9e52-8d4f0a1b2c3d", "name": "MacBook Air M3", "slug": "macbook-air-m3",
      "brand_name": "Apple", "category_slug": "laptops", "short_description": "13-inch, M3, all-day battery.",
      "is_featured": true, "price": "215000.00", "compare_at_price": "229000.00", "availability": "in_stock",
      "primary_image": { "url": "/api/v1/inventory/images/a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c/file/", "alt_text": "MacBook Air M3 front view" }
    },
    "created_at": "2026-08-18T09:10:00Z"
  }
]
```

## 5. Enums

- `Profile.gender`: `male` | `female` | `other` | `unspecified`
- `Profile.preferred_channel`: `email` | `sms` | `phone`
- `Review.status`: `pending` | `published` | `rejected`
- `ActivityEvent.event_type`: `product_viewed` | `product_searched` | `wishlist_added` | `wishlist_removed` | `review_submitted` | `consent_changed` | `login` | `order_placed` — only `product_viewed` and `product_searched` may be **sent** by the client; `order_placed` is reserved for the future orders module
- `ProductCard.availability` (from inventory, read-only): `in_stock` | `low_stock` | `out_of_stock`

## 6. Dependency order

- A `Customer` account needs nothing — registration is the entry point
- A customer session (login) needs a registered, unblocked `Customer`; every `/me/…` call needs a live session's access token
- `Address`, `WishlistItem`, `ReviewOwn`, activity tracking need a logged-in customer
- `WishlistItem` and a review need a **published** inventory product `(inventory module)`
- Recently-viewed needs prior `product_viewed` tracking calls
- Public reviews need a moderator to have **approved** at least one review (everything starts `pending`)
- Admin oversight needs a staff token from the authenticate module `(other app)` — nothing customer-side

**Start here:** as a shopper, `POST /api/v1/customers/register/` then `POST /api/v1/customers/login/`. As a storefront rendering a product page, `GET /api/v1/customers/public/reviews/?product=<id>` (no auth). As an administrator, `GET /api/v1/customers/admin/`.

## 7. Endpoints

### Account — `/api/v1/customers/register/`, `…/login/`, `…/refresh/`, `…/logout/` — **PUBLIC** (except logout)

**Use it when:** the storefront's register/login screens and the token-refresh loop that keeps a shopper signed in.
**Methods:**
- `POST /api/v1/customers/register/` — create an account; no auth; throttle 10/hour/IP (permission: `customers.customer.register`, risk: medium)
- `POST /api/v1/customers/login/` — exchange credentials + `device_id` for tokens; no auth; throttle 20/min/IP (permission: `customers.session.login`, risk: high)
- `POST /api/v1/customers/refresh/` — rotate the refresh token for a fresh pair; no auth; throttle 60/min/IP (permission: `customers.session.refresh`, risk: high)
- `POST /api/v1/customers/logout/` — revoke the calling session server-side; customer token (permission: `customers.session.logout`, risk: low)
**Send (create/update):**
- register: `email`, `password`, `name` (required); `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel` (optional)
- login: `email`, `password`, `device_id` (required); `device_name` (optional)
- refresh: `refresh`
- logout: none
**Returns:** register → 201 Profile (no tokens — log in next); login → LoginResult; refresh → `{ access, refresh }`; logout → message-only envelope.
**Requires state:** register: none. Login: a registered, unblocked account outside its lockout window. Refresh: an unexpired, unrevoked session whose current refresh token this is. Logout: a valid customer access token.
**Side effects:** register: account is live immediately (no email verification) and a `consent_changed` activity event records the initial consent flags. Login: failure increments the lockout counter (5 failures → 15-minute lock); success resets it, stamps `last_login_at`, logs a `login` activity event, replaces any prior session on the same `device_id`, and evicts the least-recently-used session when a 6th device signs in. Refresh: the old session is revoked and replaced (same family); presenting an already-rotated token revokes **every session in the family**. Logout: the calling session and its refresh token die; other devices are untouched.
**Notes:**
- All credential failures return one generic code — unknown email and wrong password are indistinguishable by design (and by timing).
- The refresh token arrives in the response body; store it in the most protected storage the platform offers (see §9 on cookie transport).
**Errors:**
- `CUSTOMERS_EMAIL_TAKEN` (400) — register with an email that has an account.
- `CUSTOMERS_PASSWORD_WEAK` (400) — password fails the strength validators (min length 12).
- `CUSTOMERS_CREDENTIALS_INVALID` (401) — unknown email or wrong password.
- `CUSTOMERS_ACCOUNT_LOCKED` (429) — login during the lockout window; back off, do not retry-loop.
- `CUSTOMERS_ACCOUNT_BLOCKED` (401) — login or refresh on a blocked account; show a support path, not a retry.
- `CUSTOMERS_REFRESH_INVALID` (401) — unknown refresh token or expired session; log in again.
- `CUSTOMERS_REFRESH_REUSED` (401) — rotation reuse detected; the family is revoked, log in again.
- `RATE_LIMIT_EXCEEDED` (429) — throttle tripped; honor `Retry-After`.

### Profile & consents — `/api/v1/customers/me/`

**Use it when:** the account screen's profile + preferences form.
**Methods:**
- `GET /api/v1/customers/me/` — the caller's own profile (permission: `customers.customer.me`, risk: low)
- `PATCH /api/v1/customers/me/` — partial update of profile and consent fields (permission: `customers.customer.update_me`, risk: medium)
**Send (create/update):**
- update: any of `name`, `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel` — `email` is read-only
**Returns:** Profile.
**Requires state:** a valid customer access token.
**Side effects:** any actual change to `newsletter_opt_in`, `marketing_opt_in`, or `preferred_channel` appends a `consent_changed` activity event capturing from/to values (the provable-opt-in trail). Other field edits log nothing.
**Errors:** none beyond the global auth failures and `VALIDATION_ERROR` (400).

### Password change — `/api/v1/customers/me/password/`

**Use it when:** the account screen's change-password form.
**Methods:**
- `POST /api/v1/customers/me/password/` — change the password, current password required (permission: `customers.customer.change_password`, risk: high)
**Send (create/update):**
- `current_password`, `new_password`
**Returns:** message-only envelope ("Password changed. Please log in again.").
**Requires state:** a valid customer access token; knowledge of the current password.
**Side effects:** **every session on every device is revoked**, including the calling one — all refresh tokens die and the client must log in again everywhere. Sessions created before the change are rejected even if a stale access token is presented.
**Errors:**
- `CUSTOMERS_PASSWORD_INCORRECT` (400) — current password wrong.
- `CUSTOMERS_PASSWORD_WEAK` (400) — new password fails the validators.

### Addresses — `/api/v1/customers/me/addresses/`

**Use it when:** the account screen's address book with default-shipping/billing toggles; checkout's address picker reads the same list.
**Methods:**
- `GET /api/v1/customers/me/addresses/` — the caller's address book, default shipping first (permission: `customers.address.list`, risk: low)
- `POST /api/v1/customers/me/addresses/` — add an address (permission: `customers.address.create`, risk: low)
- `PATCH /api/v1/customers/me/addresses/<id>/` — edit / move default flags (permission: `customers.address.update`, risk: low)
- `DELETE /api/v1/customers/me/addresses/<id>/` — remove (permission: `customers.address.delete`, risk: medium)
**Send (create/update):**
- `label`, `recipient_name`, `phone`, `street`, `city`, `district` (required on create); `landmark`, `is_default_shipping`, `is_default_billing` (optional)
**Returns:** list[Address] (unpaginated) | Address; delete returns a message-only envelope.
**Requires state:** a valid customer access token; create requires fewer than 10 addresses in the book; update/delete require the address to belong to the caller (else 404).
**Side effects:** the first address created becomes both defaults regardless of the flags sent; setting a default flag `true` clears it from the previous holder atomically. Deleting an address promotes nothing — a default can end up unset. Orders are unaffected (they snapshot addresses at placement).
**Errors:**
- `CUSTOMERS_ADDRESS_LIMIT_REACHED` (400) — the book already holds 10.
- `NOT_FOUND` (404) — unknown id or another customer's address.

### Wishlist — `/api/v1/customers/me/wishlist/`

**Use it when:** the heart/bookmark button on product cards and the wishlist grid screen.
**Methods:**
- `GET /api/v1/customers/me/wishlist/` — the caller's wishlist with embedded product cards, newest first (permission: `customers.wishlist_item.list`, risk: low)
- `POST /api/v1/customers/me/wishlist/` — bookmark a product (permission: `customers.wishlist_item.create`, risk: low)
- `DELETE /api/v1/customers/me/wishlist/<id>/` — remove; the id is the **wishlist item's**, not the product's (permission: `customers.wishlist_item.delete`, risk: low)
**Send (create/update):**
- add: `product` (UUID)
**Returns:** list[WishlistItem] (unpaginated) | WishlistItem (201); delete returns a message-only envelope.
**Requires state:** a valid customer access token; add requires the product to exist and be **published** `(inventory module)`; the pair must not already be wishlisted.
**Side effects:** add logs a `wishlist_added` activity event; remove logs `wishlist_removed`. A product archived later stays on the list but its card degrades (availability/price from inventory data).
**Errors:**
- `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE` (400) — the product is not published.
- `CUSTOMERS_WISHLIST_DUPLICATE` (400) — already wishlisted; treat as success in the UI.
- `NOT_FOUND` (404) — no such product (add) / not the caller's item (remove).

### My reviews — `/api/v1/customers/me/reviews/`

**Use it when:** the "write a review" box on the product page and the account screen's "my reviews" list with moderation status.
**Methods:**
- `GET /api/v1/customers/me/reviews/` — the caller's reviews with status + moderation note, newest first (permission: `customers.review.list_own`, risk: low)
- `POST /api/v1/customers/me/reviews/` — submit a review; enters moderation as `pending` (permission: `customers.review.create`, risk: medium)
- `PATCH /api/v1/customers/me/reviews/<id>/` — edit; **resets the review to `pending`** for re-moderation (permission: `customers.review.update`, risk: low)
- `DELETE /api/v1/customers/me/reviews/<id>/` — delete; frees the one-review-per-product slot (permission: `customers.review.delete`, risk: low)
**Send (create/update):**
- submit: `product` (UUID), `rating` (1–5), `body` (required, ≤ 2000); `title` (optional, ≤ 100)
- edit: any of `rating`, `title`, `body`
**Returns:** list[ReviewOwn] (unpaginated) | ReviewOwn; delete returns a message-only envelope.
**Requires state:** a valid customer access token. Submit: the product exists and is **published** `(inventory module)`, and the caller has no existing review for it (a `rejected` review still occupies the slot). Edit/delete: the review belongs to the caller (else 404).
**Side effects:** submit logs a `review_submitted` activity event and places the review in the staff moderation queue. Edit returns the review to `pending` (it leaves the storefront if it was `published`), marks `is_edited`, and clears the prior verdict and note. Delete removes it from the storefront and the product's rating aggregate immediately.
**Notes:**
- Nothing a customer writes is publicly visible until a moderator approves it.
**Errors:**
- `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE` (400) — the product is not published.
- `CUSTOMERS_REVIEW_DUPLICATE` (400) — a review for this product already exists; offer the edit flow.
- `NOT_FOUND` (404) — no such product / not the caller's review.

### Activity — `/api/v1/customers/me/activity/`, `…/me/recently-viewed/`

**Use it when:** fire a tracking beacon when a logged-in shopper opens a product page or runs a search; render the "recently viewed" strip on the home/account screens.
**Methods:**
- `POST /api/v1/customers/me/activity/` — record a `product_viewed` or `product_searched` event; throttle 120/min per customer (permission: `customers.activity_event.track`, risk: low)
- `GET /api/v1/customers/me/recently-viewed/` — up to 20 distinct recently viewed products as cards, newest first (permission: `customers.activity_event.recently_viewed`, risk: low)
**Send (create/update):**
- track: `event_type`; plus `product` (UUID) for `product_viewed`, or `search_query` (≤ 200) for `product_searched`
**Returns:** track → 201 message-only envelope; recently-viewed → list[RecentlyViewed] (unpaginated).
**Requires state:** a valid customer access token; a tracked `product` must exist. Recently-viewed is empty until `product_viewed` events have been tracked.
**Side effects:** track appends one immutable activity event (also visible to administrators in the customer's timeline). Recently-viewed: none.
**Notes:**
- Only the two event types above may be sent — everything else (`wishlist_added`, `login`, `consent_changed`, …) is written server-side by the action itself and rejected here.
- Events are pruned after 12 months (retention policy); recently-viewed only ever reflects the retained window.
**Errors:**
- `VALIDATION_ERROR` (400) — wrong event type, or missing `product`/`search_query` for the type.
- `NOT_FOUND` (404) — tracked `product` does not exist.
- `RATE_LIMIT_EXCEEDED` (429) — beacon bursts beyond 120/min; drop, don't queue.

### Public product reviews — `/api/v1/customers/public/reviews/` — **PUBLIC**

**Use it when:** the review list + star summary on the storefront product detail page (owned by the inventory module's UI; this endpoint plugs into it).
**Methods:**
- `GET /api/v1/customers/public/reviews/?product=<uuid>` — published reviews of one product, newest first; no auth; throttle `storefront_read` 120/min/IP; paginated (permission: `customers.review.list_public`, risk: low)
**Send (create/update):** none — `?product=` is required.
**Returns:** paginated list[ReviewPublic]; `meta.rating` carries `{ average, count }` derived from published reviews.
**Requires state:** none — an unknown product id yields an empty page with `rating: { average: null, count: 0 }`, not a 404.
**Side effects:** none.
**Notes:**
- Only `published` reviews appear; the reviewer is a display name only.
- Take the product's UUID from inventory's public product detail (`id` field) — this endpoint is UUID-addressed while inventory's detail is slug-addressed.
**Errors:**
- `VALIDATION_ERROR` (400) — `product` missing or not a UUID.
- `RATE_LIMIT_EXCEEDED` (429).

### Admin customer oversight — `/api/v1/customers/admin/`

**Use it when:** the admin customer list (search + status filter), the customer profile screen, and its block/restore action.
**Methods:**
- `GET /api/v1/customers/admin/` — paginated, searchable directory; `?q=`, `?status=active|blocked` (permission: `customers.customer.list`, risk: medium)
- `GET /api/v1/customers/admin/<id>/` — one customer: identity, consents, address book (permission: `customers.customer.read`, risk: medium)
- `POST /api/v1/customers/admin/<id>/block/` — block with a reason (permission: `customers.customer.block`, risk: high)
- `POST /api/v1/customers/admin/<id>/restore/` — reverse a block (permission: `customers.customer.restore`, risk: high)
**Send (create/update):**
- block: `reason` (required, ≤ 255)
- restore: `reason` (optional)
**Returns:** paginated list[CustomerAdminList] | CustomerAdminDetail (read, block, restore).
**Requires state:** an administrator (`is_staff`) token. Block requires the customer to be active; restore requires them to be blocked.
**Side effects:** block revokes **every** live session (the shopper is signed out everywhere within seconds) and stores the reason; restore clears the block reason **and** any login-lockout state, but does not resurrect sessions. Both emit a central audit event `(audit module)`.
**Errors:**
- `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED` (400) — block an already-blocked customer.
- `CUSTOMERS_CUSTOMER_NOT_BLOCKED` (400) — restore an active customer.
- `NOT_FOUND` (404) — unknown customer id.

### Admin activity timeline — `/api/v1/customers/admin/<id>/activity/`

**Use it when:** the activity timeline panel on the admin customer profile screen.
**Methods:**
- `GET /api/v1/customers/admin/<id>/activity/` — the customer's full behavioural timeline, paginated, newest first (permission: `customers.activity_event.list`, risk: medium)
**Send (create/update):** none.
**Returns:** paginated list[ActivityEventAdmin].
**Requires state:** an administrator token; the customer must exist.
**Side effects:** none.
**Errors:**
- `NOT_FOUND` (404) — unknown customer id.

### Review moderation — `/api/v1/customers/admin/reviews/`

**Use it when:** the admin review-moderation queue screen: pending reviews with product + customer context, approve/reject with a note.
**Methods:**
- `GET /api/v1/customers/admin/reviews/` — reviews by status (`?status=`, default `pending`; `all` for every status) and optionally one customer (`?customer=<id>`), oldest first, paginated (permission: `customers.review.moderation_queue`, risk: low)
- `POST /api/v1/customers/admin/reviews/<id>/moderate/` — approve (publish) or reject a pending review (permission: `customers.review.moderate`, risk: medium)
**Send (create/update):**
- moderate: `approve` (boolean, required); `note` (optional, ≤ 255 — shown to the review's author on rejection)
**Returns:** paginated list[ReviewModeration] | ReviewModeration (with the new `status`).
**Requires state:** an administrator token; moderate requires the review to be `pending` (an edited review re-enters `pending`; a published/rejected one cannot be re-moderated until the customer edits it).
**Side effects:** approve makes the review visible on the public list and in the product's rating aggregate immediately; reject hides it while keeping the customer's one-review-per-product slot occupied. Either verdict emits a central audit event `(audit module)`.
**Errors:**
- `CUSTOMERS_REVIEW_STATUS_INVALID` (400) — the review is not pending.
- `VALIDATION_ERROR` (400) — a bad `?status=` or `?customer=` value on the queue, or missing `approve`.
- `NOT_FOUND` (404) — unknown review id.

## 8. Flows

**Register & sign in (shopper)**
1. `POST /api/v1/customers/register/` `{ email, password, name, … }` → 201 Profile.
   - Failure `CUSTOMERS_EMAIL_TAKEN` → offer the login screen instead.
   - Failure `CUSTOMERS_PASSWORD_WEAK` → show the validator messages inline.
2. `POST /api/v1/customers/login/` `{ email, password, device_id }` → LoginResult; store `access` + `refresh`.
   - Failure `CUSTOMERS_ACCOUNT_LOCKED` (429) → show a "try again later" state.
   - Failure `CUSTOMERS_ACCOUNT_BLOCKED` (401) → show a support path.
3. When a request returns 401 with `AUTHENTICATION_FAILED`: `POST /api/v1/customers/refresh/` `{ refresh }` → new pair; retry.
   - Failure `CUSTOMERS_REFRESH_INVALID` / `CUSTOMERS_REFRESH_REUSED` → clear tokens, return to login.
4. `POST /api/v1/customers/logout/` on sign-out.

**Review a product (shopper + moderator + storefront)**
1. Shopper on a product page (product UUID from the inventory detail): `POST /api/v1/customers/me/reviews/` `{ product, rating, body }` → 201 ReviewOwn, `status: "pending"`.
   - Failure `CUSTOMERS_REVIEW_DUPLICATE` → load `GET /api/v1/customers/me/reviews/`, open the existing review in the edit flow.
2. Moderator: `GET /api/v1/customers/admin/reviews/` → the pending queue → `POST /api/v1/customers/admin/reviews/<id>/moderate/` `{ approve: true }` → `status: "published"`.
   - Reject branch: `{ approve: false, note }` → the shopper sees the note in their "my reviews" list.
3. Any visitor: `GET /api/v1/customers/public/reviews/?product=<id>` → the review appears, `meta.rating` updated.
4. Shopper edits: `PATCH /api/v1/customers/me/reviews/<id>/` → back to `pending`, off the public list until re-approved.

**Wishlist round trip (shopper)**
1. From a product card: `POST /api/v1/customers/me/wishlist/` `{ product }` → 201.
   - Failure `CUSTOMERS_WISHLIST_DUPLICATE` → already saved; reflect the filled-heart state.
2. Wishlist screen: `GET /api/v1/customers/me/wishlist/` → cards with live price/availability; tap-through uses the card's `slug` against inventory's public product detail `(inventory module)`.
3. `DELETE /api/v1/customers/me/wishlist/<item_id>/` to remove.

**Track & recall (shopper)**
1. On each product-detail view: `POST /api/v1/customers/me/activity/` `{ event_type: "product_viewed", product }` (fire-and-forget, drop on 429).
2. Home/account screen: `GET /api/v1/customers/me/recently-viewed/` → up to 20 distinct product cards.

**Oversee a customer (administrator)**
1. `GET /api/v1/customers/admin/?q=sita` → rows → pick `id`.
2. `GET /api/v1/customers/admin/<id>/` → profile + consents + addresses; `GET /api/v1/customers/admin/<id>/activity/` → timeline.
3. `POST /api/v1/customers/admin/<id>/block/` `{ reason }` → all sessions revoked, audit event `(audit module)`.
4. Later: `POST /api/v1/customers/admin/<id>/restore/` → the customer may log in again.

**Session numbers (stated here because the §19.5 review could not find them):** customer sessions share the staff lifetimes — 7-day absolute, 12-hour idle (pushed forward on refresh); access tokens live 15 minutes (24 hours in development); at most **5** active devices per customer, the least-recently-used evicted on the 6th. The login lockout is **per account** (5 consecutive failures → 15 minutes), independent of the per-IP throttle, and its 429 carries **no** `Retry-After`. Password rules: minimum 12 characters, not entirely numeric, not a common password, not similar to the account's attributes. `device_id` is a client-chosen stable string (≤ 100 chars); re-login with the same id replaces that device's session. **Serialize refresh calls (single-flight)** — there is no grace window for concurrent rotation, and a race trips reuse detection, revoking the whole family. In `meta`, `rating.count` is the aggregate's own count of published reviews; `meta.count` is the paginator's row count — they coincide on page requests but only `rating.count` is the aggregate.

## 9. Gaps

- **No email verification and no password reset.** There is no outbound email channel yet — accounts are live immediately after registration, and a forgotten password has no self-service recovery (a staff-side path also does not exist). The forgot-password screen cannot be built against this version.
- **No guest/anonymous activity tracking.** Only logged-in shoppers are tracked; there is no cookie/fingerprint identity for pre-login browsing, and nothing to merge at login.
- **No OAuth/social login and no OTP flows** — email + password is the only credential.
- **The public review list has no sort or filter params** — newest first, fixed; no rating filter, no "verified purchase" flag (no orders module yet).
- **Production refresh-token transport is not configured.** The refresh token is returned in the JSON body (development transport); the HttpOnly-cookie transport used by the staff surface has not been wired for the customer surface. Where the client stores the refresh token is currently the client's problem.
- **The `staff` authority tier is locked out of oversight.** The `/admin/…` gate is the Django `is_staff` flag, which only the `superadmin`/`admin` tiers carry — a `staff`-tier account (the concept drafts read-only customer lookup for them) gets 403 on everything here. Permission keys are descriptive for the registry, not enforced per-key.
- **`email` cannot be changed** — read-only on the profile; an email-change flow needs the verification channel above.
- **No admin view of a customer's wishlist or review list** — oversight covers profile, addresses, activity, and the moderation queue; a per-customer review/wishlist listing does not exist.
- **Customer-facing auth failure detail is generic.** Revoked session, expired session, wrong token kind, and post-password-change staleness all surface as `AUTHENTICATION_FAILED` (401); a client cannot distinguish them — treat any 401 as "refresh, then re-login".
- **`?status=` on the admin customer list is not validated** — values other than `active`/`blocked` silently mean "all", not an error.
- **`meta.rating.count` vs `meta.count`:** both count published reviews for the product; they diverge only in that `count` reflects the paginator (they should always match — no filter params exist).
- **Recently-viewed product cards may include products no longer published** — the tracker accepts any existing product id, and the recall path does not re-check status; render defensively (a card whose detail 404s).
- **No account-deletion / data-erasure endpoint** — a privacy path is not designed yet (concept-level open question; customers are never hard-deleted today because orders/reviews reference them).
- **Published reviews of an archived product remain in the public list** — harmless (the storefront no longer links the product page), but the rows are reachable by product id.
- **Moderation `note` on approval** is stored but only surfaces to the customer on rejection; nothing exposes approval notes.
