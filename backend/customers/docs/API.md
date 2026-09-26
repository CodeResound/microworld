# API Documentation — Customers

**Owner app:** `customers`
**Version:** 1.1.0
**Status:** Active
**Created:** 2026-08-18
**Base prefix:** `/api/v1/customers/`
**Auth:** Three surfaces. (1) **Public account endpoints** (register/login/refresh): no auth, scoped per-IP throttles. (2) **Customer self-service** (`/me/…` + logout): Bearer customer access token via `CustomerJWTAuthentication` — every query is ownership-scoped, so another customer's record is a 404, never a 403. (3) **Staff admin oversight** (`/admin/…`): Bearer staff access token AND `is_staff` — interim access pattern (`CLAUDE.md` §9). See `SECURITY.md` §1 for why the two token surfaces are disjoint.
**Throttle:** `customer_register` 10/hour/IP (register), `customer_login_ip` 20/minute/IP (login), `customer_refresh` 60/minute/IP (refresh), `customer_activity` 120/minute per customer (activity tracking), `storefront_read` 120/minute/IP (public product reviews — inventory's storefront scope, reused deliberately: the review list renders inside inventory's product page). All other endpoints use the project defaults (`AnonRateThrottle` 100/hour / `UserRateThrottle` 1000/hour). Scoped throttles replace the defaults on their views; a trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
**Access level:** Mixed — public account + public review-read surface, customer-owned self-service surface, staff-only oversight surface.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial API docs for the customers rebuild — 28 endpoints: account/session, profile + consents, addresses, wishlist, reviews with moderation, activity log, admin oversight |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §9.1 moderation queue: `?customer=<uuid>` and `?status=all`; rows carry `edited_at` (migration `0002_review_edited_at`) |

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

**Paginated success** (`data` is a bare array; only the four endpoints marked "paginated" below use it — public product reviews §7.1, admin customer list §8.1, admin activity §8.5, moderation queue §9.1 — every other list endpoint returns an unpaginated bare array in `data`):
```json
{ "success": true, "message": "", "data": [ ... ], "meta": { "count": 100, "page": 1, "page_size": 20, "next": "…", "previous": null } }
```

**AI debugging notes (app-wide):**
- All business logic lives in `services.py`; views only translate. Domain errors (`CustomersError` subclasses, `customers/exceptions.py`) map onto the envelope in `views._domain_error`: `AuthError` → HTTP 401, **except** `CUSTOMERS_ACCOUNT_LOCKED` → 429 and `CUSTOMERS_PASSWORD_WEAK`/`CUSTOMERS_PASSWORD_INCORRECT` → 400; `RuleError` → 400. Serializer failures surface as the generic `VALIDATION_ERROR` (400) with per-field messages in `error.details`.
- Missing records surface as the core generic `NOT_FOUND` (404). On the self-service surface this includes records that exist but belong to a **different** customer — every selector filters on the authenticated customer first (`selectors.get_address`, `get_wishlist_item`, `get_own_review`), so "not mine" and "does not exist" are deliberately indistinguishable (no existence probing; `SECURITY.md` §4).
- Customer self-service actions land in the customer's own `ActivityEvent` log (`services.log_activity`); staff actions (block/restore/moderation) additionally emit one central audit event via the audit app's `record_event`. A missing audit row does not mean the write failed.
- User-entered text is Unicode-normalized on write (§39.2) via the `NormalizedTextMixin` serializers and `validate_<field>()` hooks; emails are lowercased in both serializer and service.
- Customer authentication failures (bad/expired token, revoked session, blocked account, stale session after password change) surface through the global handler as `AUTHENTICATION_FAILED` (401) — the per-cause detail codes (`session_revoked`, `session_expired`, `account_blocked`, `session_stale`, `wrong_token_kind`) are internal to `authentication.py` and not part of the contract.

---

## Token & session model (applies to §1–§6)

Customer access tokens are SimpleJWT `AccessToken`s (15-minute lifetime) carrying exactly three custom claims, defined in `customers/constants.py`:

| Claim | Value | Purpose |
|-------|-------|---------|
| `token_kind` | `"customer"` | Surface discriminator — `CustomerJWTAuthentication` rejects any token without it; the staff authenticator (which requires its own disjoint claims) rejects tokens that carry it |
| `customer_id` | Customer UUID | Subject; cross-checked against the session's owner on every request |
| `csid` | CustomerSession UUID | Server-side session binding — a valid signature is not sufficient; the session row is re-checked per request so logout, revocation, blocking, and password change take effect immediately |

The refresh credential is an **opaque** 48-byte token (never a JWT); only its SHA-256 lands in `CustomerSession.refresh_token_hash`. Refresh rotates the token: the old session row is revoked (`rotated`) and a new row is created in the same `family_id`. Presenting a retired (already-rotated) refresh token revokes **every active session in the family** (`rotated_reuse`) — the stolen-token containment rule. Sessions reuse the staff lifetimes (`AUTH_SESSION_IDLE_LIFETIME` 12h idle, `AUTH_SESSION_ABSOLUTE_LIFETIME` 7d absolute); at most `CUSTOMER_MAX_ACTIVE_DEVICES` (5) active devices per customer — logging in on a sixth device evicts the least-recently-used session (`device_limit`) rather than refusing the login, and re-login on a known `device_id` replaces that device's session (`replaced_same_device`). Full field contract: `DATA_CONTRACT.md §2`; design rationale: `SECURITY.md` §3.

---

## 1. Account (public)

### 1.1 Register — `POST /api/v1/customers/register/`

**Policy key(s):** `customers.customer.register` (risk: medium)
**Access:** **public** (no auth). Throttle scope `customer_register` — 10/hour/IP.
**Request:** `{ "email": "sita@example.com", "password": "…", "name": "Sita Sharma", "phone": "98XXXXXXXX", "gender": "female", "date_of_birth": "1998-04-14", "newsletter_opt_in": true, "marketing_opt_in": false, "preferred_channel": "email" }` — `email`, `password`, `name` required; the rest optional.
**Response:** 201, `data` = the customer's own Profile shape (§2.1) with `message` "Account created. Please log in." — **no tokens**; the client logs in next.
**Validation rules:** email lowercased + unique; password through Django's validators (min length 12, common/numeric/similarity checks — same set as staff) and hashed with Argon2; `name`/`phone` normalized (§39.2).
**Error codes:** `CUSTOMERS_EMAIL_TAKEN` (400 — an account with this email exists); `CUSTOMERS_PASSWORD_WEAK` (400 — validator messages joined in `error.message`); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** the account is live immediately — there is no email verification step (no outbound email channel yet; concept open question). Registration logs a `consent_changed` activity event recording the initial consent flags (provable opt-in baseline).

### 1.2 Login — `POST /api/v1/customers/login/`

**Policy key(s):** `customers.session.login` (risk: high)
**Access:** **public** (no auth). Throttle scope `customer_login_ip` — 20/minute/IP.
**Request:** `{ "email": "…", "password": "…", "device_id": "web-chrome", "device_name": "Chrome on Mac" }` — `device_id` is a client-chosen stable device identifier (required); `device_name` optional.
**Response:** `{ "access": "<jwt>", "refresh": "<opaque>", "customer": { …Profile (§2.1)… } }`, message "Logged in."
**Validation rules:** email lowercased; all credential failures return the same generic message (no enumeration).
**Error codes:** `CUSTOMERS_CREDENTIALS_INVALID` (401 — unknown email or wrong password, indistinguishable); `CUSTOMERS_ACCOUNT_LOCKED` (429 — lockout window active); `CUSTOMERS_ACCOUNT_BLOCKED` (401 — staff-blocked account, correct password); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:**
- **Lockout:** 5 consecutive failures → 15-minute lockout (`lockout_until`); the counter resets on success and on lockout. During the window even the correct password returns `CUSTOMERS_ACCOUNT_LOCKED`. Same numbers as the staff surface.
- Unknown-email requests burn a hash check anyway (timing equalization, `SECURITY.md` §2).
- Success resets the failure counter, stamps `last_login_at`, issues a session per the token model above (same-device replacement, LRU device eviction), and logs a `login` activity event.
- The block check runs **after** the password check, so a wrong password on a blocked account still reads `CUSTOMERS_CREDENTIALS_INVALID`.

### 1.3 Refresh — `POST /api/v1/customers/refresh/`

**Policy key(s):** `customers.session.refresh` (risk: high)
**Access:** **public** (no auth — the refresh token is the credential). Throttle scope `customer_refresh` — 60/minute/IP.
**Request:** `{ "refresh": "<opaque token>" }`
**Response:** `{ "access": "<new jwt>", "refresh": "<new opaque token>" }` — the old refresh token is dead the moment this returns.
**Error codes:** `CUSTOMERS_REFRESH_INVALID` (401 — unknown token, or the session passed its idle/absolute expiry); `CUSTOMERS_REFRESH_REUSED` (401 — a retired token was presented; the whole session family is now revoked); `CUSTOMERS_ACCOUNT_BLOCKED` (401 — account blocked since the session was issued; session revoked); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** rotation + family revocation per the token model above. The new session inherits `device_id`, `device_name`, and `family_id` from the old one.
**Query access pattern:** `selectors.get_active_session_by_refresh_hash_for_update` — row-locked (`select_for_update(of=("self",))`) inside the transaction so concurrent refreshes with one token serialize instead of violating the per-device active-session constraint.
**AI debugging notes:** reuse detection consults `get_session_by_refresh_hash` (active **or** revoked) after the active lookup misses — a hit there means rotation reuse, a miss means garbage. An expired session is revoked with reason `rotated` (no dedicated "expired" reason exists).

### 1.4 Logout — `POST /api/v1/customers/logout/`

**Policy key(s):** `customers.session.logout` (risk: low)
**Access:** customer (Bearer customer token).
**Request:** no body.
**Response:** `{ "success": true, "message": "Logged out." }`
**Error codes:** none beyond the global auth failures — logout of an already-gone session still returns success (idempotent).
**Business rules:** revokes the **calling** session server-side (the `csid` claim), reason `logout`. Other devices' sessions are untouched. The paired refresh token dies with the session.

---

## 2. Profile & Consents (customer)

### 2.1 My profile — `GET /api/v1/customers/me/`

**Policy key(s):** `customers.customer.me` (risk: low)
**Access:** customer.
**Response:** `data` = Profile: `id`, `email`, `name`, `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel`, `created_at` — `DATA_CONTRACT.md §1` (the hash, lockout internals, and block fields never serialize on this surface).
**Error codes:** none beyond the global auth failures.

### 2.2 Update my profile — `PATCH /api/v1/customers/me/`

**Policy key(s):** `customers.customer.update_me` (risk: medium)
**Request:** partial — any of `name`, `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel`. `email` is read-only (no change flow without a verification channel).
**Response:** the updated Profile (§2.1).
**Validation rules:** `name`/`phone` normalized; `gender`/`preferred_channel` must be valid choices.
**Error codes:** `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** **every consent change is logged** — if `newsletter_opt_in`, `marketing_opt_in`, or `preferred_channel` actually changes value, one `consent_changed` activity event records `{field: {from, to}}` for each changed field (provable opt-in, `SECURITY.md` §5). Unchanged submissions log nothing.

### 2.3 Change my password — `POST /api/v1/customers/me/password/`

**Policy key(s):** `customers.customer.change_password` (risk: high)
**Request:** `{ "current_password": "…", "new_password": "…" }`
**Response:** `{ "success": true, "message": "Password changed. Please log in again." }`
**Validation rules:** `new_password` through the same Django validators as registration.
**Error codes:** `CUSTOMERS_PASSWORD_INCORRECT` (400 — `current_password` wrong); `CUSTOMERS_PASSWORD_WEAK` (400); `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** on success, **every session is revoked** (reason `password_change`), including the calling one — the message means it. `password_changed_at` is stamped; the authenticator additionally rejects any session created before it (belt-and-braces, `SECURITY.md` §3). The client must log in again on every device.

---

## 3. Addresses (customer)

### 3.1 List — `GET /api/v1/customers/me/addresses/`

**Policy key(s):** `customers.address.list` (risk: low)
**Response:** unpaginated `data` = the calling customer's Address rows — `DATA_CONTRACT.md §3` — ordered default-shipping first, then newest.
**Error codes:** none beyond the global auth failures.

### 3.2 Create — `POST /api/v1/customers/me/addresses/`

**Policy key(s):** `customers.address.create` (risk: low)
**Request:** `{ "label": "Home", "recipient_name": "Sita Sharma", "phone": "98XXXXXXXX", "street": "Baluwatar-4", "city": "Kathmandu", "district": "Kathmandu", "landmark": "", "is_default_shipping": true, "is_default_billing": false }` — `landmark` and the default flags optional.
**Response:** 201, the created Address row.
**Validation rules:** all text fields normalized; `label` ≤ 50, `recipient_name` ≤ 150, `street`/`landmark` ≤ 255, `city`/`district` ≤ 100, `phone` ≤ 20.
**Error codes:** `CUSTOMERS_ADDRESS_LIMIT_REACHED` (400 — the book already holds 10); `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** the customer's **first** address becomes both defaults regardless of the flags sent. On later creates, sending `is_default_shipping: true` (or billing) atomically clears the flag from the previous holder — at most one of each per customer (partial unique constraints).

### 3.3 Update — `PATCH /api/v1/customers/me/addresses/<pk>/`

**Policy key(s):** `customers.address.update` (risk: low)
**Request:** partial — any §3.2 field.
**Response:** the updated Address row.
**Error codes:** `NOT_FOUND` (404 — unknown id **or another customer's address**); `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** setting a default flag `true` moves it from the previous holder atomically. Setting a flag `false` on the current default simply clears it — nothing is auto-promoted; the customer picks a new default (`DATA_CONTRACT.md §3`).

### 3.4 Delete — `DELETE /api/v1/customers/me/addresses/<pk>/`

**Policy key(s):** `customers.address.delete` (risk: medium)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:** `NOT_FOUND` (404); global auth failures.
**Business rules:** hard delete — safe because orders snapshot the chosen address at placement and never hold a reference (`DATA_CONTRACT.md §3`). Deleting a default promotes nothing automatically.

---

## 4. Wishlist (customer)

### 4.1 List — `GET /api/v1/customers/me/wishlist/`

**Policy key(s):** `customers.wishlist_item.list` (risk: low)
**Response:** unpaginated `data` = WishlistItem rows, newest first: `{ "id", "product": { …inventory ProductCard… }, "created_at" }` — the embedded `product` is inventory's public **ProductCard** shape (`inventory/docs/INTEGRATION.md` §4): `id`, `name`, `slug`, `brand_name`, `category_slug`, `short_description`, `is_featured`, `price`, `compare_at_price`, `availability`, `primary_image`.
**Error codes:** none beyond the global auth failures.
**Query access pattern:** `selectors.get_wishlist` — `select_related` product/brand/category, `prefetch_related` images + variants so the card serializes without N+1.

### 4.2 Add — `POST /api/v1/customers/me/wishlist/`

**Policy key(s):** `customers.wishlist_item.create` (risk: low)
**Request:** `{ "product": "<product uuid>" }`
**Response:** 201, the created WishlistItem row (§4.1 shape).
**Error codes:** `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE` (400 — the product exists but is not `published`); `CUSTOMERS_WISHLIST_DUPLICATE` (400 — already on the wishlist); `VALIDATION_ERROR` (400 — `product` is not a UUID); `NOT_FOUND` (404 — no such product); global auth failures.
**Business rules:** only **published** inventory products can be added; a product archived later stays on the wishlist but renders unavailable (its card's `availability` degrades). Logs a `wishlist_added` activity event.

### 4.3 Remove — `DELETE /api/v1/customers/me/wishlist/<pk>/`

**Policy key(s):** `customers.wishlist_item.delete` (risk: low)
**Response:** `{ "success": true, "message": "Removed." }` — `<pk>` is the **wishlist item** id, not the product id.
**Error codes:** `NOT_FOUND` (404); global auth failures.
**Business rules:** hard delete; logs a `wishlist_removed` activity event.

---

## 5. My Reviews (customer)

### 5.1 List my reviews — `GET /api/v1/customers/me/reviews/`

**Policy key(s):** `customers.review.list_own` (risk: low)
**Response:** unpaginated `data` = ReviewOwn rows, newest first: `id`, `product`, `product_name`, `product_slug`, `rating`, `title`, `body`, `status`, `is_edited`, `moderation_note`, `created_at`, `updated_at` — `DATA_CONTRACT.md §5`. Unlike the public shape (§7.1), the owner **does** see `status` and `moderation_note` (how a rejection's reason reaches the customer); moderator identity and timestamps stay internal.
**Error codes:** none beyond the global auth failures.

### 5.2 Submit — `POST /api/v1/customers/me/reviews/`

**Policy key(s):** `customers.review.create` (risk: medium)
**Request:** `{ "product": "<product uuid>", "rating": 5, "title": "Great battery", "body": "Two days per charge." }` — `title` optional, `body` required.
**Response:** 201, the created ReviewOwn row (§5.1) with `status: "pending"`.
**Validation rules:** `rating` 1–5 (serializer validators + DB check constraint); `title` ≤ 100, `body` ≤ 2000, both normalized; plain text only.
**Error codes:** `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE` (400 — product not `published`); `CUSTOMERS_REVIEW_DUPLICATE` (400 — this customer already reviewed this product; edit that review instead); `VALIDATION_ERROR` (400); `NOT_FOUND` (404 — no such product); global auth failures.
**Business rules:** one review per `(customer, product)` — a `rejected` review still occupies the slot (delete it to re-review). Every submission enters the moderation queue as `pending`; nothing is public until a moderator approves (§9.2). Logs a `review_submitted` activity event.

### 5.3 Edit — `PATCH /api/v1/customers/me/reviews/<pk>/`

**Policy key(s):** `customers.review.update` (risk: low)
**Request:** partial — `rating`, `title`, `body`.
**Response:** the updated ReviewOwn row (§5.1).
**Error codes:** `NOT_FOUND` (404); `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** **editing resets moderation** — the review returns to `pending` (leaving the storefront if it was `published`), `is_edited` becomes true, `edited_at` is stamped, and the prior moderation verdict (`moderated_by`, `moderated_at`, `moderation_note`) is cleared. The changed text must be re-approved. This applies to any edit, including a rejected review being reworked.

### 5.4 Delete — `DELETE /api/v1/customers/me/reviews/<pk>/`

**Policy key(s):** `customers.review.delete` (risk: low)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:** `NOT_FOUND` (404); global auth failures.
**Business rules:** hard delete — frees the one-review-per-product slot and removes the review from the storefront and its rating aggregate immediately.

---

## 6. Activity (customer)

### 6.1 Track — `POST /api/v1/customers/me/activity/`

**Policy key(s):** `customers.activity_event.track` (risk: low)
**Access:** customer. Throttle scope `customer_activity` — 120/minute per customer (page views are bursty).
**Request:** `{ "event_type": "product_viewed", "product": "<uuid>" }` or `{ "event_type": "product_searched", "search_query": "gaming laptop" }`.
**Response:** 201, `{ "success": true, "message": "Recorded." }` — no body payload; fire-and-forget from the client's perspective.
**Validation rules:** `event_type` restricted to the two **client-reportable** events (`product_viewed`, `product_searched`) — every other `ActivityEventType` value is written server-side by the action that causes it and is rejected here. `product` required for `product_viewed`; `search_query` (≤ 200, normalized) required for `product_searched`.
**Error codes:** `VALIDATION_ERROR` (400 — wrong/missing fields for the event type); `NOT_FOUND` (404 — `product` given but no such product); `RATE_LIMIT_EXCEEDED` (429); global auth failures.
**Business rules:** append-only — no update or delete endpoint exists; retention is enforced by `python manage.py prune_activity_events` (12-month default, `DATA_CONTRACT.md §6`). Logged-in activity only; there is no anonymous tracking.

### 6.2 Recently viewed — `GET /api/v1/customers/me/recently-viewed/`

**Policy key(s):** `customers.activity_event.recently_viewed` (risk: low)
**Response:** unpaginated `data` = up to 20 rows, newest first: `{ "product": { …inventory ProductCard… }, "created_at" }` — `created_at` is the **most recent** view of that product; each product appears once.
**Error codes:** none beyond the global auth failures.
**Business rules:** the one slice of the activity log the customer themself can read (the concept's "recently viewed" answer) — the full timeline is admin-only (§8.5).
**Query access pattern:** `selectors.get_recently_viewed` — reads the customer's `product_viewed` events off the `idx_activity_recent_viewed` index (over-fetching 3× the limit, deduplicating by product in Python, stopping at 20).

---

## 7. Product Reviews (public)

### 7.1 List published reviews — `GET /api/v1/customers/public/reviews/?product=<uuid>`

**Policy key(s):** `customers.review.list_public` (risk: low)
**Access:** **public** (no auth). Throttle scope `storefront_read` — 120/minute/IP (shared with inventory's storefront: this list renders inside the product detail page).
**Request:** `?product=<uuid>` **required**; standard `?page=`/`?page_size=`.
**Response:** **paginated** `data` = ReviewPublic rows, newest first: `{ "id", "reviewer", "rating", "title", "body", "is_edited", "created_at" }` — `reviewer` is the customer's display **name only**; no customer id, email, or moderation internals ever appear (`SECURITY.md` §5). `meta` additionally carries the derived rating aggregate:
```json
"meta": { "count": 12, "page": 1, "page_size": 20, "next": null, "previous": null, "rating": { "average": 4.6, "count": 12 } }
```
`rating.average` is rounded to 1 decimal, `null` when there are no published reviews; `rating.count` counts **published** reviews (equals `meta.count` unfiltered — both cover published only).
**Error codes:** `VALIDATION_ERROR` (400 — `product` missing or not a UUID); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** `published` reviews only — pending and rejected are invisible here. An unknown product UUID returns an empty page with `rating: { "average": null, "count": 0 }`, not a 404 (no product-existence probing through this app). The aggregate is **derived at read time**, never stored on the product (`DATA_CONTRACT.md §5`).
**Query access pattern:** `selectors.get_published_reviews_for_product` — `(product, status)` filter riding `idx_review_product_status`, customer `select_related` for the reviewer name; `selectors.get_rating_aggregate` — one `Avg`/`Count` aggregate over the same filter.

---

## 8. Admin Oversight (staff)

All §8 endpoints require a **staff** Bearer token (`is_staff` — interim §9 gate). A customer token is rejected here (`Customer.is_staff` is hardwired `False`); a staff token is rejected on §2–§6 (wrong `token_kind`). Auth failures: `AUTHENTICATION_REQUIRED` (401), `PERMISSION_DENIED` (403).

### 8.1 List customers — `GET /api/v1/customers/admin/`

**Policy key(s):** `customers.customer.list` (risk: medium)
**Access:** staff. **Paginated.**
**Request:** `?q=<term>` — case-insensitive substring over `name` (trigram-backed), `email`, or `phone`; `?status=active` (only unblocked) | `?status=blocked` (only blocked) — omitted or any other value means all.
**Response:** paginated `data` = CustomerAdminList rows: `id`, `email`, `name`, `phone`, `is_active`, `last_login_at`, `created_at`.
**Error codes:** auth codes only.
**Query access pattern:** `selectors.search_customers` — `icontains` OR across name/email/phone; the name leg rides the `idx_customer_name_trgm` GIN index (§39.6).

### 8.2 View customer — `GET /api/v1/customers/admin/<pk>/`

**Policy key(s):** `customers.customer.read` (risk: medium)
**Response:** `data` = CustomerAdminDetail: every §8.1 field plus `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel`, `blocked_reason`, and the full `addresses` array (§3.1 shape, read-only). Never the password hash or lockout internals.
**Error codes:** `NOT_FOUND` (404); auth codes.

### 8.3 Block — `POST /api/v1/customers/admin/<pk>/block/`

**Policy key(s):** `customers.customer.block` (risk: high)
**Request:** `{ "reason": "Chargeback fraud" }` — `reason` required, ≤ 255, normalized.
**Response:** the CustomerAdminDetail (§8.2) with `is_active: false` and the `blocked_reason`.
**Error codes:** `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED` (400); `VALIDATION_ERROR` (400 — missing reason); `NOT_FOUND` (404); auth codes.
**Business rules:** sets `is_active=false`, stores the reason, and **revokes every active session** (reason `blocked`) — in-flight access tokens die within the request-time session check. Login and refresh thereafter return `CUSTOMERS_ACCOUNT_BLOCKED`. Emits a `customer_blocked` central audit event with the reason.

### 8.4 Restore — `POST /api/v1/customers/admin/<pk>/restore/`

**Policy key(s):** `customers.customer.restore` (risk: high)
**Request:** `{ "reason": "Dispute resolved" }` — optional.
**Response:** the CustomerAdminDetail (§8.2) with `is_active: true`.
**Error codes:** `CUSTOMERS_CUSTOMER_NOT_BLOCKED` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** reverses the block, clears `blocked_reason` **and the lockout state** (`failed_login_count`, `lockout_until`) so the customer can log in immediately. Sessions are not resurrected — the customer logs in fresh. Emits a `customer_restored` audit event.

### 8.5 Activity timeline — `GET /api/v1/customers/admin/<pk>/activity/`

**Policy key(s):** `customers.activity_event.list` (risk: medium)
**Access:** staff. **Paginated.**
**Response:** paginated `data` = ActivityEventAdmin rows, newest first: `id`, `event_type`, `product`, `product_name` (null when the event has no product or the product was deleted), `search_query`, `metadata`, `created_at` — `DATA_CONTRACT.md §6`.
**Error codes:** `NOT_FOUND` (404 — unknown customer); auth codes.
**Business rules:** the full behavioural timeline (views, searches, wishlist, reviews, consent changes, logins) — admin-only; the customer sees only their recently-viewed slice (§6.2). This is behavioural data, not the staff audit log (`SECURITY.md` §5).
**Query access pattern:** `selectors.get_activity_for_customer` — the customer's rows off `idx_activity_customer_time`, product `select_related`.

---

## 9. Review Moderation (staff)

### 9.1 Moderation queue — `GET /api/v1/customers/admin/reviews/`

**Policy key(s):** `customers.review.moderation_queue` (risk: low)
**Access:** staff. **Paginated.**
**Request:**
- `?status=pending|published|rejected|all`, default `pending`. `all` means every status, which a customer record's review list needs.
- `?customer=<uuid>` narrows to one customer's reviews.
- Invalid values are rejected.
**Response:** paginated `data` = ReviewModeration rows, **oldest first** (a queue): `id`, `customer_email`, `customer_name`, `product`, `product_name`, `rating`, `title`, `body`, `status`, `is_edited`, `edited_at`, `moderation_note`, `created_at`.
- `edited_at` is when the customer last edited the review. Null if never edited, and for edits made before 2026-09-26 that were moderated since.
- Queue order stays `created_at`, so an edited review keeps its original place. Use `edited_at` to flag it.
**Error codes:** `VALIDATION_ERROR` (400 — bad `status` or `customer`); auth codes.
**Query access pattern:** `selectors.get_moderation_queue(status, customer_id=)` — the status filter rides `idx_review_status_time`, and the customer filter the `customer` FK index; customer + product `select_related`.

### 9.2 Moderate — `POST /api/v1/customers/admin/reviews/<pk>/moderate/`

**Policy key(s):** `customers.review.moderate` (risk: medium)
**Request:** `{ "approve": true, "note": "" }` — `approve` required; `note` optional (≤ 255, normalized), returned to the customer via §5.1 on rejection.
**Response:** the ReviewModeration row (§9.1) with the new `status`.
**Error codes:** `CUSTOMERS_REVIEW_STATUS_INVALID` (400 — only a `pending` review can be moderated); `VALIDATION_ERROR` (400); `NOT_FOUND` (404); auth codes.
**Business rules:** `approve: true` → `published` (appears on the storefront list and in the rating aggregate immediately); `approve: false` → `rejected` (invisible publicly; still occupies the customer's one-review-per-product slot). Stamps `moderated_by`/`moderated_at`. A published or rejected review re-enters the queue only if the customer edits it (§5.3). Emits a `review_moderated` audit event carrying the decision.

---

## Error code reference

All `CUSTOMERS_*` codes are defined in `customers/constants.py` (`ErrorCode`). Domain errors map to HTTP status in `views._domain_error`: `AuthError` → 401, except `CUSTOMERS_ACCOUNT_LOCKED` → 429 and `CUSTOMERS_PASSWORD_WEAK`/`CUSTOMERS_PASSWORD_INCORRECT` → 400; `RuleError` → 400. Generic codes come from `core/constants.py` via serializer validation and the global exception handler. See `SECURITY.md` §2 for the enumeration rationale behind the deliberately generic credential failures.

| Code | HTTP | Notes |
|---|---|---|
| `CUSTOMERS_EMAIL_TAKEN` | 400 | Registration with an email that already has an account |
| `CUSTOMERS_CREDENTIALS_INVALID` | 401 | Unknown email or wrong password — deliberately indistinguishable |
| `CUSTOMERS_ACCOUNT_LOCKED` | 429 | Login during the 15-minute lockout window (5 failures) |
| `CUSTOMERS_ACCOUNT_BLOCKED` | 401 | Login/refresh on a staff-blocked account |
| `CUSTOMERS_REFRESH_INVALID` | 401 | Unknown refresh token, or session past idle/absolute expiry |
| `CUSTOMERS_REFRESH_REUSED` | 401 | Retired refresh token presented — the session family is revoked |
| `CUSTOMERS_PASSWORD_INCORRECT` | 400 | `current_password` wrong on password change |
| `CUSTOMERS_PASSWORD_WEAK` | 400 | New password fails Django's validators (register + change) |
| `CUSTOMERS_ADDRESS_LIMIT_REACHED` | 400 | Address book already holds 10 |
| `CUSTOMERS_WISHLIST_DUPLICATE` | 400 | Product already on the wishlist |
| `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE` | 400 | Product exists but is not published |
| `CUSTOMERS_REVIEW_DUPLICATE` | 400 | Second review for the same product (edit the first) |
| `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE` | 400 | Reviewed product is not published |
| `CUSTOMERS_REVIEW_STATUS_INVALID` | 400 | Moderating a review that is not pending |
| `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED` | 400 | Block on an already-blocked customer |
| `CUSTOMERS_CUSTOMER_NOT_BLOCKED` | 400 | Restore on an active customer |
| `VALIDATION_ERROR` | 400 | Serializer/param validation failure; per-field messages in `error.details` |
| `AUTHENTICATION_REQUIRED` | 401 | No token on an authenticated endpoint |
| `AUTHENTICATION_FAILED` | 401 | Bad/expired token, revoked/expired session, wrong token kind, blocked account, stale session |
| `PERMISSION_DENIED` | 403 | Authenticated but not `is_staff` on an admin endpoint |
| `NOT_FOUND` | 404 | Unknown record — including records owned by a different customer |
| `RATE_LIMIT_EXCEEDED` | 429 | Throttle tripped (scopes above); carries `Retry-After` |
