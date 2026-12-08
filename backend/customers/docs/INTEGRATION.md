# Integration — Customers

**Owner app:** `customers`
**Version:** 3.2.1
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial integration contract — 28 endpoints: public account/session surface, customer self-service (profile, consents, addresses, wishlist, reviews, activity), public product reviews, staff admin oversight and review moderation |
| 1.0.1 | 2026-08-18 | AI (Claude Fable 5) | §19.5 consumer-review fixes: session lifetimes and the 5-device ceiling stated; lockout semantics (per-account, no `Retry-After`) stated; password validator set listed; `meta.rating.count` declared authoritative for the aggregate; refresh single-flight guidance; three residuals added to §9 |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | Moderation queue: `?customer=` and `?status=all`; ReviewModeration gains `edited_at` (admin-portal requests 4.7, 4.9). Additive |
| 2.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | **Contract changes** (ROADMAP.md §17 Phase 3): `register` always answers 202 with empty `data` (was 201 Profile / 400 `CUSTOMERS_EMAIL_TAKEN`); `login` from an untrusted device answers 401 `CUSTOMERS_OTP_REQUIRED` and is finished by the new `login/verify/`; staging/production carry the refresh token and the trusted-device secret in cookies, not the body; `refresh`/`logout` check `Origin` there. New: email verification, password reset, email change with "this wasn't me", trusted devices, the always-ask setting, account deletion, the staff wishlist read. Profile gains `email_verified`, `pending_email`, `always_require_otp`. 401s carry `error.details.reason` |
| 2.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | Newsletter: opting out in the profile cancels queued announcement mail; §2 inbound note for the notifications announcement audience and one-click unsubscribe (ROADMAP.md §17 Phase 5). Additive |
| 1.0.2 | 2026-09-26 | AI (Claude Opus 5.5) | §2 inbound note brought up to date: orders is live and also reads the store-wide `product_viewed` count for its trading report. No endpoint change |
| 2.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | The public review list carries `Cache-Control: public, max-age=60` on success. Additive |
| 2.1.1 | 2026-09-26 | AI (Claude Opus 5.5) | §2 inbound note: the orders trading report no longer reads customer activity (its product views now come from inventory's anonymous counter). No endpoint change |
| 2.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1: the public review list now really ignores a sent token (it refused a customer token with 401, contradicting §3); the wishlist and recently-viewed reads show only products the storefront still shows — hidden wishlist items are kept and reappear. §2 inventory row gains the selector call |
| 2.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 2: embedded ProductCards gain `default_variant`, `price_min`, `price_max`, `rating_average`, `rating_count`; review edit, delete and moderation also update the product cards' rating in inventory (§2 service call); `meta.rating.average` rounds halves up |
| 2.5.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 5 (storefront 1.2, 1.6, 6.1–6.6): new Session model and the signed-in sessions endpoints; `CUSTOMERS_ACCOUNT_LOCKED` carries `details.locked_until`; ReviewPublic gains `is_verified_purchase`; public reviews take `?ordering=` and `?rating=` and `meta.rating` gains `breakdown`; `?product=` on my reviews and my wishlist; WishlistItem gains `variant` (new `CUSTOMERS_WISHLIST_VARIANT_INVALID`). §2 inbound note: orders' purchase checker. §9 review sort gap retired |
| 2.6.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 6 (storefront 6.7): the StockAlert model and the back-in-stock alert endpoints; deletion also deletes alerts; §2 notifications row names the new template |
| 2.6.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fixes, no shape change: refresh keeps the sign-in's 7-day absolute expiry (it restarted on every rotation, so a session refreshed at least every 12 hours never expired); racing duplicate wishlist saves and reviews answer the documented duplicate codes instead of a 500; `password/reset/` answers a non-object body with `VALIDATION_ERROR` instead of a 500; the wishlist and recently-viewed reads also hide products under an inactive department (inventory's storefront visibility rule gained that check) |
| 2.7.0 | 2026-09-27 | AI (Claude Opus 5.5) | Auth hardening, no shape change and no new code: an email with no account now locks after 5 failures exactly like a real account (429 `CUSTOMERS_ACCOUNT_LOCKED`), so a lockout no longer proves an account exists; `login/resend/` resends a code at most 3 times and each resend spends one of the 5 codes an hour (429 `CUSTOMERS_OTP_RATE_LIMITED`); `me/password/`, `me/email/` and `me/delete/` share a 10/hour per-customer throttle and `me/email/` has its own 5/hour (429 `RATE_LIMIT_EXCEEDED`). §3 throttling, §7 errors and §8 updated; the §7 "resend has no other limit" note retired |
| 3.0.0 | 2026-09-27 | AI (Claude Opus 5.5) | Remaining-audit batch (owner-approved). **Breaking:** moderate requires `expected_updated_at` (ReviewModeration's new `updated_at`) and answers 409 `CUSTOMERS_REVIEW_CHANGED` when the review changed since it was read; `login` and `login/verify/` accept JSON bodies only (415 `UNSUPPORTED_MEDIA_TYPE`) and in staging/production need an allowed `Origin` (403 `CUSTOMERS_ORIGIN_NOT_ALLOWED`). **New:** 409 `CUSTOMERS_SESSION_CONFLICT`. **Changed behaviour:** a "this wasn't me" link stops working once the new address is verified and the password was changed after the email change; only a token retired by rotation counts as refresh reuse; wishlist add, review submit and activity tracking follow the storefront's visibility rule; `?status=blocked` leaves deleted accounts out; non-object bodies are `VALIDATION_ERROR`; restore's `reason` is ≤ 255. §2 documents `lock_customer_for_update` for orders' checkout; §9 gap on revert-link lifetime added |
| 3.0.1 | 2026-09-27 | AI (Claude Opus 5.5) | §2: the `core` row names the shared auth primitives (`core.security`, `core.network.submitted_text`) this module now uses instead of its own copies; the notifications row and inbound note: the newsletter audience is a provider this module registers with notifications (no import the other way). Internal refactor: no endpoint, shape, behaviour or error-code change |
| 3.0.2 | 2026-12-08 | AI (Claude Opus 5.5) | §3 and §4 caught up with §7 and the API (served since 2.5.0): `meta.rating` carries `breakdown`; public reviews accept `?ordering=newest\|highest\|lowest` and `?rating=1…5` (the "no sort/filter params" line was stale); the worked ReviewPublic example shows `is_verified_purchase` and `breakdown`; §7's empty-product case shows the all-zero `breakdown`. Docs only: no behaviour change |
| 3.1.0 | 2026-12-08 | AI (Claude Opus 5.5) | Embedded ProductCards (wishlist, recently viewed) gain `swatches` (ROADMAP.md §19 Phase 1, storefront INV-3). §2 inventory row: the card rows are loaded with `inventory.selectors.card_variants_prefetch`. Additive |
| 3.2.0 | 2026-12-08 | AI (Claude Opus 5.5) | Embedded ProductCards (wishlist, recently viewed) gain `deal`: the live campaign deal on the card's variant, or null (ROADMAP.md §20 Phase 1, storefront PRO-1). Additive |
| 3.2.1 | 2026-12-08 | AI (Claude Opus 5.5) | §2 inbound: the `promotions` module references `Customer` on each coupon redemption (PROTECT), ROADMAP.md §20 Phase 2. No endpoint change. (The 3.1.0 and 3.2.0 rows are now in order.) |

---

## 1. Module

- **Name:** Customers — everything the store knows about a shopper: self-service accounts (register/login/session), profile and consent preferences, the address book, wishlist, product reviews with a moderation lifecycle, and the append-only activity log ("recently viewed" for the shopper, a full behavioural timeline for administrators). Customer identity is entirely separate from staff identity — a staff token never works here and a customer token never works on staff endpoints.
- **Base path:** `/api/v1/customers/`
- **Auth:** Three surfaces. Endpoints marked **PUBLIC** need no auth (register, login, `login/verify/`, `login/resend/`, refresh, `verify-email/`, `password/reset/`, `password/reset/confirm/`, `email/revert/`, public product reviews). The `/me/…` self-service endpoints and logout need a Bearer **customer** access token (obtained from login/refresh) — every record is ownership-scoped to the caller. The `/admin/…` endpoints need a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, pagination, global exception handler, throttle scopes (`customer_register` 10/hour/IP, `customer_login_ip` 20/min/IP, `customer_refresh` 60/min/IP, `customer_activity` 120/min, `customer_password_check` 10/hour and `customer_email_change` 5/hour per customer, and inventory's `storefront_read` 120/min reused on public reviews), Unicode normalization of user-entered text, the shared auth primitives (`core.security`: refresh-token, trusted-device and emailed-link secret generation and hashing, session lifetimes, the password-epoch check; `core.network.submitted_text`: the reset throttle's key) | Responses lose the `{ success, message, data, meta }` shape; pagination meta and the 401/403/404/429 codes disappear; the account endpoints lose their anti-abuse rate limits |
| `authenticate` | framework | Supplies the staff request user for the admin-oversight gate (`is_authenticated` + `is_staff`); FK target for `Review.moderated_by` (which staff account moderated a review) | Every `/admin/…` endpoint returns 401/403 for everyone; moderation verdicts lose their author attribution |
| `inventory` | FK, selector call, service call | Wishlist items (CASCADE), reviews (PROTECT — review history outlives catalogue edits), and activity events (SET_NULL) all reference inventory products; wishlist and recently-viewed responses embed inventory's public **ProductCard** shape, loaded with inventory's own card prefetch (`inventory.selectors.card_variants_prefetch`, so the card's variants and swatches cost no query per row); wishlist add, review submit, stock-alert create and activity tracking require the storefront to show the product (`inventory.selectors.is_product_publicly_visible`), and the wishlist and recently-viewed reads apply the same rule (`inventory.selectors.publicly_visible_q`: published, active brand, active category, active department) so they show exactly what the storefront shows; every review edit, deletion and moderation rewrites the product's rating copy through `inventory.services.refresh_product_rating` | Wishlist, reviews, and product-scoped activity cannot exist at all; the storefront product cards inside wishlist/recently-viewed responses have no source |
| `notifications` | service call | Every email this module causes — back-in-stock alerts (template `customer_back_in_stock`), verification links, login and confirmation codes, reset links, the "this wasn't me" notice, security notices — is queued in the notifications outbox and sent by its worker; this module registers the renderers that create each link or code at send time, and the newsletter audience notifications' announcements and one-click unsubscribe read | No email is ever sent: nobody can verify an address, finish a login from a new device, reset a password, change email or delete an account. Trusted-device logins and everything else keep working |
| `audit` | service call | Staff actions — block, restore, review moderation — and a customer's own account deletion or email-change revert emit one central audit event through the audit module's `record_event` service | Those admin mutations fail (the emit is synchronous inside the write path); oversight actions lose their accountability trail |

**Consumed by (inbound):** the `notifications` module reads the newsletter audience (active, not deleted, email verified, `newsletter_opt_in`) for product announcements, and its public one-click unsubscribe turns `newsletter_opt_in` off, through the newsletter-audience provider this module registers with it at start-up (`email_handlers.CustomerNewsletterAudience`, from `CustomersConfig.ready`; notifications never imports this module, and fails loudly if the provider is missing). The unsubscribe runs the customers consent service (recorded as a `consent_changed` event with `via: "unsubscribe_link"`, cancelling queued announcement mail). The `orders` module refuses checkout to a customer whose email is not verified, and registers a guard at start-up that names a customer's open orders so account deletion can be refused while they exist. It references `Customer` on orders (nullable only for a walk-in counter sale). It snapshots `Address` rows at placement, never holding live references, and logs `order_placed` activity events. All of this is service-level coupling; no customers endpoint is involved. It also registers a checker (`services.register_purchase_checker`) that tells the public review list which reviewers hold a delivered order for the product (`is_verified_purchase`). The `promotions` module references `Customer` on each coupon redemption (`CouponRedemption.customer`, PROTECT) to enforce per-customer coupon limits; deleting an account anonymises the row, so the ledger keeps pointing at it, and the squatted-account purge keeps an account that has a redemption. **Customer row lock for orders:** `lock_customer_for_update(customer_id)` in this module's `selectors.py` returns the customer row locked (`SELECT … FOR UPDATE`) until the caller's transaction ends (None for an unknown id; must run inside `transaction.atomic()`). Account deletion runs its open-obligation guards after taking this lock, inside the anonymizing transaction; orders' checkout takes the same lock first, before it creates the order, so a deletion confirmed at the same moment either sees the new order and is refused (`CUSTOMERS_DELETION_BLOCKED`) or completes first and the checkout then finds a deleted account. Take it first, before locking any order or stock row, to keep one lock order. Address writes take it too. The squatted-account purge also asks the registered deletion guards, and keeps any account another module still references through a protected foreign key.

## 3. Conventions

- **Response:** project envelope — `{ success: true, message, data, meta }`. `message` is often an empty string; several deletes/actions return a message with empty `data`.
- **Error:** `{ success: false, error: { code, message, details }, meta }` — `details` carries per-field messages on validation failures.

```json
{ "success": true, "message": "Logged in.", "data": { "access": "eyJhbGciOi…", "refresh": "3q2xw…48-byte-opaque (development only)…", "customer": { "…Profile…": "" } }, "meta": {} }
```

```json
{ "success": false, "error": { "code": "CUSTOMERS_OTP_REQUIRED", "message": "A sign-in code was sent to your email.", "details": { "challenge_id": "5d0c9e7a-2b41-4f5e-9a3c-8e1f6d2b7c40", "expires_at": "2026-09-26T10:10:00+00:00" } }, "meta": {} }
```

```json
{ "success": false, "error": { "code": "CUSTOMERS_REVIEW_DUPLICATE", "message": "You have already reviewed this product — edit your review instead.", "details": {} }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) — no token; `AUTHENTICATION_FAILED` (401) — bad/expired token, revoked or expired session, wrong token kind (staff token on a customer endpoint), blocked account, or a session predating a password change; `PERMISSION_DENIED` (403) — authenticated but not an administrator, on `/admin/…` only. PUBLIC endpoints ignore any `Authorization` header and never return these. An `AUTHENTICATION_FAILED` carries `error.details.reason` naming why: `token_not_valid` (the access JWT is expired or malformed — the only reason a refresh can fix), `session_revoked` (signed out: logout, a password change or reset, a block, a revert, a deletion, device eviction — a password change revokes the session first, so this is what a client sees then), `session_expired` (the session's own 7-day/12-hour limit), `session_stale` (a backstop: the session predates a password change without having been revoked), `account_blocked`, `wrong_token_kind` (a staff token), `session_mismatch`, `bad_header`. Only `token_not_valid` should trigger a refresh; every other reason means "sign in again".
- **Domain error statuses:** `CUSTOMERS_ACCOUNT_LOCKED` and `CUSTOMERS_OTP_RATE_LIMITED` return **429** (no `Retry-After`; `CUSTOMERS_ACCOUNT_LOCKED` carries `error.details.locked_until`, ISO 8601 UTC, when the lock ends); `CUSTOMERS_CREDENTIALS_INVALID`, `CUSTOMERS_ACCOUNT_BLOCKED`, `CUSTOMERS_OTP_REQUIRED`, `CUSTOMERS_REFRESH_INVALID`, `CUSTOMERS_REFRESH_REUSED` return **401**; `CUSTOMERS_EMAIL_TAKEN`, `CUSTOMERS_DELETION_BLOCKED`, `CUSTOMERS_CUSTOMER_DELETED`, `CUSTOMERS_REVIEW_CHANGED`, `CUSTOMERS_SESSION_CONFLICT` return **409**; `CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED` returns **403**; `CUSTOMERS_ORIGIN_NOT_ALLOWED` returns **403**; every other `CUSTOMERS_*` code returns **400**. Missing records return the generic `NOT_FOUND` (404).
- **`details`:** `{}` except (note `CUSTOMERS_PASSWORD_WEAK` puts the validator messages, joined, in `error.message` and leaves `details` empty): validation failures (per field); `CUSTOMERS_OTP_REQUIRED` → `{ challenge_id, expires_at }`; `CUSTOMERS_DELETION_BLOCKED` → `{ order_numbers: [...] }`; `CUSTOMERS_PASSWORD_INCORRECT` → `{ current_password: [...] }`; 401 `AUTHENTICATION_FAILED` → `{ reason }`.
- **Ownership scoping:** on the `/me/…` surface, every id-addressed record (address, wishlist item, review) is looked up **within the calling customer's records only** — another customer's record returns `NOT_FOUND` (404), never 403. Do not treat a 404 as proof of non-existence.
- **Token transport:**
  - **Development:** `login`/`login/verify` return `refresh` in `data`, and `login/verify` with `trust_device: true` returns `trust_token`; send them back in the body (`refresh` to `refresh/`, `trust_token` to `login/`).
  - **Staging and production:** neither is ever in a body. Both are cookies — `microworld_customer_refresh` and `microworld_customer_device` (the latter for 90 days) — with `Secure; HttpOnly; SameSite=Lax; Path=/api/v1/customers/`, host-only. Call `login`, `login/verify`, `refresh` and `logout` with credentials included (`fetch(..., { credentials: "include" })`); the server reads the cookies itself. All four also require the request's `Origin` header to be one of the deployment's allowed origins — the same list the operator configures for cross-origin requests (CORS), which must contain the storefront's origin exactly (scheme, host, port) — else `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403). Browsers set `Origin` themselves on these POSTs. The storefront and the API must be the same site (share a registrable domain) or the browser will not send the cookies.
- **Two token surfaces:** customer access tokens are short-lived (15 min) JWTs carrying `token_kind: "customer"`; the refresh credential is an opaque string (not a JWT), single-use, rotated on every refresh. Reusing an already-rotated refresh token revokes every session in its family — the client must then log in again. Staff tokens (from the authenticate module) are rejected on customer endpoints and vice versa.
- **Emailed links and codes:** links open the storefront at `/verify-email#token=…`, `/reset-password#token=…` and `/revert-email#token=…` (the host is the deployment's configured storefront URL). The token is in the **fragment**: the page must read it, clear it from the address bar (`history.replaceState`), load no third-party scripts, send no referrer (`Referrer-Policy: no-referrer`), and POST it. Opening a link changes nothing. Those three must be real path routes (a hash-router app needs them outside its router). Codes are 6 digits, expire in 10 minutes, allow 5 tries each; 10 wrong codes in an hour across all codes lock the account for 15 minutes (`CUSTOMERS_ACCOUNT_LOCKED`); at most 5 codes may be sent per hour, new codes and resends together, and one code may be resent at most 3 times (`CUSTOMERS_OTP_RATE_LIMITED`). A resend replaces the code and keeps the try count. Links last 24 hours (verify), 30 minutes (reset) and 7 days (revert), work once, and a newer verify or reset link replaces the older one.
- **Throttling:** scoped throttles **replace** the project defaults on their endpoints (they do not stack): register 10/hour/IP, login 20/minute/IP, refresh 60/minute/IP, `login/verify`, `login/resend` and the `/confirm/` code endpoints 20/minute/IP, `verify-email`, `password/reset/confirm` and `email/revert` 20/minute/IP, `password/reset` 20/hour/IP and 5/hour per submitted email (counted whether or not an account has it), `me/verify-email/resend` 5/hour per customer, `me/password`, `me/email` and `me/delete` (the first step) 10/hour per customer **shared between the three** (every request counts, right password or wrong), `me/email` additionally 5/hour per customer, activity tracking 120/minute per customer, public reviews 120/minute/IP (`storefront_read`, shared with the inventory storefront). A trip returns `RATE_LIMIT_EXCEEDED` (429) with a `Retry-After` header (seconds). Everything else — including `me/security/otp` — uses the project defaults (100/hour anonymous, 1000/hour authenticated); the code-sending ones are also bound by the 5-codes-an-hour cap.
- **Request bodies:** JSON objects (`Content-Type: application/json`). `login` and `login/verify/` accept JSON only — a form-encoded or multipart body is 415 `UNSUPPORTED_MEDIA_TYPE`. A body that is not a JSON object (an array, a bare string) is `VALIDATION_ERROR` (400) everywhere.
- **Write statuses:** creates (address, wishlist add, review submit, activity track) return **201**; `register`, `login/resend`, `password/reset`, `me/verify-email/resend`, `me/email`, and the first step of `me/security/otp` and `me/delete` return **202**; login/refresh/updates/actions return **200**; deletes return **200** with a confirmation `message` (never 204). Empty `data` is always `{}`.
- **Pagination:** exactly four endpoints paginate — public product reviews, admin customer list, admin activity timeline, and the moderation queue: `?page=` / `?page_size=` (default 20, max 100); paginated `data` is a **bare array** with `meta` carrying `count`, `page`, `page_size`, `next`, `previous`. **Every other list endpoint returns an unpaginated bare array in `data`** (addresses, wishlist, own reviews, recently viewed).
- **Rating aggregate:** the public reviews response carries `meta.rating = { average, count, breakdown }` alongside the pagination keys — `average` is derived from **published** reviews only, rounded to 1 decimal with halves up, `null` when there are none; `breakdown` is `{ "5": n, "4": n, "3": n, "2": n, "1": n }` with every key always present. The aggregate covers every published review of the product, even when `?rating=` narrows the page. The product card in the inventory module carries the same figures (`rating_average`, `rating_count`), so a grid never needs this endpoint for its stars.
- **IDs:** UUID strings. `device_id` is a client-chosen stable string identifying the device/browser (pick once, persist locally, reuse on every login from that device).
- **Times:** ISO 8601 UTC. `date_of_birth` is a plain `YYYY-MM-DD` date.
- **List/search/filter/order params:**
  - Public reviews: `?product=<uuid>` (**required**), `?ordering=newest` (default) | `highest` | `lowest`, `?rating=1…5` (one star value), `?page=`/`?page_size=`. Any other `ordering` or `rating` is a `VALIDATION_ERROR`.
  - Admin customer list: `?q=` (substring over name/email/phone, typo-tolerant on name), `?status=active` | `?status=blocked` (accounts staff blocked; deleted accounts are not included) (omitted = all; any other value is a `VALIDATION_ERROR`), `?page=`/`?page_size=`.
  - Moderation queue: `?status=` (`pending` default | `published` | `rejected` | `all`), `?customer=<uuid>` (one customer's reviews), `?page=`/`?page_size=`. Anything else is a `VALIDATION_ERROR`. Oldest first (queue order).
  - Admin activity timeline: `?page=`/`?page_size=` only. Newest first.

## 4. Models

**Profile** — `{ id, email, email_verified, pending_email, always_require_otp, name, phone, gender:[enum], date_of_birth?, newsletter_opt_in, marketing_opt_in, preferred_channel:[enum], created_at }`
- `email`, `email_verified`, `pending_email` and `always_require_otp` are read-only here: email changes through `me/email/`, the setting through `me/security/otp/`. `email_verified` must be `true` before checkout `(orders module)`. `pending_email` is a requested new address awaiting its link, the empty string `""` when none (never `null`). The password never appears in any shape.

**LoginResult** — `{ access, refresh?, trust_token?, customer:Profile }`
- `access` is the customer JWT (put it in `Authorization: Bearer …`). `refresh` and `trust_token` appear in development only (cookies in staging/production); `trust_token` only after `login/verify` with `trust_device: true`. Refresh returns `{ access, refresh? }` only.

**CodeChallenge** — `{ challenge_id, expires_at }`
- Returned in `error.details` of `CUSTOMERS_OTP_REQUIRED` at login, and in `data` (202) by `me/security/otp/` and `me/delete/`. Send `challenge_id` back with the emailed code.

**StockAlert** — `{ id, variant, product_name, product_slug, variant_suffix, notified_at?, created_at }`
- A back-in-stock alert. `notified_at` is null while pending and set when the email was queued.

**Session** — `{ id, device_name, signed_in_at, last_used_at, is_current }`
- One signed-in session. `signed_in_at` is when its login happened; `is_current` marks the session making the request. The `id` changes whenever the session refreshes, so re-read the list instead of keeping ids.

**TrustedDevice** — `{ id, device_id, device_name, last_seen_at, trusted_until, created_at }`
- A device that may skip the login code until `trusted_until` (90 days from trusting). `id` is the record's UUID used to forget it; `device_id` is the client's own label.

**Address** — `{ id, label, recipient_name, phone, street, city, district, landmark, is_default_shipping, is_default_billing, created_at, updated_at }`
- At most one default shipping and one default billing per customer; the first address created becomes both automatically.

**WishlistItem** — `{ id, product:ProductCard, variant?, created_at }`
- `variant` is the saved variant's id, or null for a product-level entry — then add the card's `default_variant` to the cart.
- `product` is inventory's public **ProductCard** shape exactly as defined in the inventory module's integration contract §4 (`id, name, slug, brand_name, category_slug, short_description, is_featured, default_variant?, price?, compare_at_price?, price_min?, price_max?, availability:[enum], primary_image?:json, rating_average?, rating_count, swatches, deal?:json`). `deal` is the inventory module's **Deal** `{ campaign, code, price, ends_at, ends_at_bs }` — the live campaign price on the card's variant, read at request time — or null. `swatches` is `[ { id, code, value, swatch_hex } ]`, the colour dots (at most 6; `[]` without a colour axis). `default_variant` lets a wishlist row go straight to the orders module's add-to-cart. Image URLs inside it are relative paths to inventory's media endpoints.

**ReviewOwn** — `{ id, product, product_name, product_slug, rating, title, body, status:[enum], is_edited, moderation_note, created_at, updated_at }`
- The owner's view: includes moderation `status` and the staff `moderation_note` (how a rejection reason reaches the customer). Moderator identity/timestamps are never exposed.

**ReviewPublic** — `{ id, reviewer, rating, title, body, is_edited, is_verified_purchase, created_at }`
- `is_verified_purchase`: the reviewer holds a delivered order containing the product ("Verified buyer").
- The storefront view: `reviewer` is the customer's display name only — no customer id or email, no moderation fields.

**ReviewModeration (admin)** — `{ id, customer_email, customer_name, product, product_name, rating, title, body, status:[enum], is_edited, edited_at?, moderation_note, created_at, updated_at }`
- `updated_at` is the review's version (changes on every edit and every verdict). Send it back unchanged as `expected_updated_at` when moderating.
- `edited_at` is when the customer last edited the text. Moderation does not change it. It is null if the review was never edited, and for older edits made before this field existed that were moderated since.

**ActivityTrack (input only)** — send `{ event_type:[enum], product?, search_query? }`
- `product` (UUID) required when `event_type` is `product_viewed`; `search_query` required when `product_searched`. Only those two event types may be sent; the rest are recorded server-side. Returns a confirmation message, no body payload.

**RecentlyViewed** — `{ product:ProductCard, created_at }`
- One entry per distinct product, newest first, max 20; `created_at` is the latest view.

**ActivityEventAdmin** — `{ id, event_type:[enum], product?, product_name?, search_query, metadata:json, created_at }`
- `metadata` holds event-specific detail, e.g. consent changes as `{ "<field>": { "from": …, "to": … } }`.

**CustomerAdminList** — `{ id, email, email_verified, name, phone, is_active, deleted_at?, last_login_at?, created_at }`
- A deleted account keeps its row, anonymized: `email` is `deleted-<hex>@invalid`, `name` is `Former customer`, `deleted_at` is set and it can be neither blocked nor restored.

**CustomerAdminDetail** — CustomerAdminList plus `{ gender:[enum], date_of_birth?, newsletter_opt_in, marketing_opt_in, preferred_channel:[enum], blocked_reason, addresses:[Address] }`

### Worked examples

`GET /api/v1/customers/me/` → 200, **Profile** (as `data`):

```json
{
  "id": "2f6c1b9e-8d4a-4c3e-9b7f-1a2d3c4e5f60",
  "email": "sita@example.com",
  "email_verified": true,
  "pending_email": "",
  "always_require_otp": false,
  "name": "Sita Sharma",
  "phone": "9800000000",
  "gender": "female",
  "date_of_birth": "1998-04-14",
  "newsletter_opt_in": true,
  "marketing_opt_in": false,
  "preferred_channel": "email",
  "created_at": "2026-08-18T09:00:00Z"
}
```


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
    { "id": "7c1d2e3f-4a5b-4c6d-8e9f-0a1b2c3d4e5f", "reviewer": "Sita Sharma", "rating": 5, "title": "Great battery", "body": "Two days per charge.", "is_edited": false, "is_verified_purchase": true, "created_at": "2026-08-18T09:20:00Z" }
  ],
  "meta": { "count": 1, "page": 1, "page_size": 20, "next": null, "previous": null, "rating": { "average": 5.0, "count": 1, "breakdown": { "5": 1, "4": 0, "3": 0, "2": 0, "1": 0 } } }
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
- Public review list `ordering` param: `newest` (default) | `highest` | `lowest`
- `ActivityEvent.event_type`: `product_viewed` | `product_searched` | `wishlist_added` | `wishlist_removed` | `review_submitted` | `consent_changed` | `login` | `order_placed` — only `product_viewed` and `product_searched` may be **sent** by the client; `order_placed` is written by the orders module. A `consent_changed` event's `metadata` also holds `ip_address` and `wording_version` (the consent text version shown).
- `ProductCard.availability` (from inventory, read-only): `in_stock` | `low_stock` | `out_of_stock`

## 6. Dependency order

- A `Customer` account needs nothing — registration is the entry point
- A customer session (login) needs a registered, unblocked `Customer` and — on a device not trusted, or when the customer asked to always be asked — the emailed code (`login/verify/`); every `/me/…` call needs a live session's access token
- Checkout `(orders module)` needs a verified email — refused with `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` (403) otherwise; a login code, a verification link, or a password reset verifies it
- Account deletion needs no open order and no money owed either way `(orders module)`
- `Address`, `WishlistItem`, `ReviewOwn`, activity tracking need a logged-in customer
- `WishlistItem`, a review and a tracked `product_viewed` need a product the storefront shows — published, with an active brand, category and department `(inventory module)`
- Recently-viewed needs prior `product_viewed` tracking calls
- Public reviews need a moderator to have **approved** at least one review (everything starts `pending`)
- Admin oversight needs a staff token from the authenticate module `(other app)` — nothing customer-side

**Start here:** as a shopper, `POST /api/v1/customers/register/` then `POST /api/v1/customers/login/` and `POST /api/v1/customers/login/verify/` with the emailed code. As a storefront rendering a product page, `GET /api/v1/customers/public/reviews/?product=<id>` (no auth). As an administrator, `GET /api/v1/customers/admin/`.

## 7. Endpoints

### Account — `/api/v1/customers/register/`, `…/login/`, `…/refresh/`, `…/logout/` — **PUBLIC** (except logout)

**Use it when:** the storefront's register and login screens and the token-refresh loop that keeps a shopper signed in.
**Methods:**
- `POST /api/v1/customers/register/` — create an account; no auth; throttle 10/hour/IP (permission: `customers.customer.register`, risk: medium)
- `POST /api/v1/customers/login/` — exchange credentials + `device_id` for tokens, or for a code challenge; no auth; JSON body only; throttle 20/min/IP (permission: `customers.session.login`, risk: high)
- `POST /api/v1/customers/refresh/` — rotate the refresh token for a fresh pair; no auth; throttle 60/min/IP (permission: `customers.session.refresh`, risk: high)
- `POST /api/v1/customers/logout/` — revoke the calling session server-side; customer token (permission: `customers.session.logout`, risk: low)
**Send (create/update):**
- register: `email`, `password`, `name` (required); `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel` (optional)
- login: `email`, `password`, `device_id` (required); `device_name` (optional); `trust_token` (development only — the value `login/verify` returned; staging/production send the device cookie instead)
- refresh: `refresh` (development only; staging/production send the cookie and an empty body)
- logout: none
**Returns:** register → **202**, empty `data`, the same body whether or not the address already had an account; login → LoginResult, or 401 `CUSTOMERS_OTP_REQUIRED` with a CodeChallenge in `error.details`; refresh → `{ access, refresh? }`; logout → message-only envelope.
**Requires state:** register: none. Login: a registered, unblocked account outside its lockout window; tokens come back directly only on a **trusted device** (its secret presented) of an account not set to always ask. Login: in staging/production an allowed `Origin`. Refresh: an unexpired, unrevoked session whose current refresh token this is, whose login happened after the last password change; in staging/production an allowed `Origin`. Logout: a valid customer access token (and the same `Origin` rule).
**Side effects:**
- register: a **new** address gets an account (unverified) plus a verification link, and a `consent_changed` activity event records the initial consents; an address that **already has an account** gets a "you already have an account" email and nothing else changes `(notifications module)`.
- login: a wrong password increments the lockout counter (5 failures → 15-minute lock). An email with no account is counted and locked the same way. A right password on an untrusted device creates a code challenge and emails the code; the counter is **not** reset until the code is entered. On success: the counter resets, `last_login_at` is stamped, a `login` activity event is logged, any prior session on the same `device_id` is replaced, and the least-recently-used session is evicted when a 6th device signs in.
- refresh: the old session is revoked and replaced (same family); presenting a token that was already rotated revokes **every session in the family**; a token whose session ended any other way (signed out, evicted, expired) is just invalid and revokes nothing else; a rejected refresh clears the cookie.
- logout: the calling session and its refresh token die; the refresh cookie is cleared; other devices are untouched.
**Notes:**
- All credential failures return one generic code — unknown email and wrong password are indistinguishable by design (and by timing), including the lockout: an address with no account is locked after 5 failures with the same 429 body, so the lock says nothing about whether an account exists. A blocked account is refused before any code is sent.
- Registration never reveals whether the address has an account: always show "check your email".
**Errors:**
- `CUSTOMERS_PASSWORD_WEAK` (400) — register with a password that fails the strength validators (min length 12); messages joined in `error.message`.
- `VALIDATION_ERROR` (400) — a missing or malformed field (register, login, refresh).
- `CUSTOMERS_CREDENTIALS_INVALID` (401) — unknown email or wrong password.
- `CUSTOMERS_OTP_REQUIRED` (401) — the password was right; enter the emailed code at `login/verify/`.
- `CUSTOMERS_OTP_RATE_LIMITED` (429) — 5 codes already sent this hour (new codes and resends together).
- `CUSTOMERS_ACCOUNT_LOCKED` (429) — login during the lockout window (also returned for an address with no account after 5 failures); `error.details.locked_until` says when it ends — show it, do not retry-loop.
- `CUSTOMERS_ACCOUNT_BLOCKED` (401) — login or refresh on a blocked account; show a support path, not a retry.
- `CUSTOMERS_REFRESH_INVALID` (401) — no, unknown or expired refresh token, a session from before a password change, or a session already signed out or evicted; log in again.
- `CUSTOMERS_REFRESH_REUSED` (401) — a token that was already rotated was presented again; the family is revoked, log in again.
- `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403) — login, refresh or logout from a missing or disallowed origin (staging/production).
- `CUSTOMERS_SESSION_CONFLICT` (409) — login or refresh: another sign-in on the same `device_id` collided while the session was being issued; retry once.
- `UNSUPPORTED_MEDIA_TYPE` (415) — login with a body that is not JSON.
- `RATE_LIMIT_EXCEEDED` (429) — throttle tripped; honor `Retry-After`.

### Login code — `/api/v1/customers/login/verify/`, `…/login/resend/` — **PUBLIC**

**Use it when:** the storefront's "enter the code we emailed you" step, with a "trust this device" checkbox and a "send a new code" link.
**Methods:**
- `POST /api/v1/customers/login/verify/` — finish the login with the code; JSON body only, and an allowed `Origin` in staging/production (permission: `customers.session.verify_code`, risk: high)
- `POST /api/v1/customers/login/resend/` — email a fresh code for the same challenge (permission: `customers.session.resend_code`, risk: low)
**Send (create/update):**
- verify: `challenge_id`, `code` (6 digits), `device_id` (the same one sent to `login`) (required); `trust_device` (optional boolean)
- resend: `challenge_id`, `device_id`
**Returns:** verify → LoginResult (with `trust_token` in development when trusting); resend → 202 message-only envelope.
**Requires state:** a live challenge from `login` (10 minutes, fewer than 5 wrong tries, not used) for this `device_id`; the account unblocked and outside its lockout.
**Side effects:** verify: the challenge is used up; the email the code went to becomes **verified**; then everything a successful login does (see Account). With `trust_device: true` the device may skip the code for 90 days (the device cookie in staging/production). A wrong code counts toward the per-code and per-hour limits. Resend: the old code stops working; the try count is kept; one of the account's 5 codes this hour is spent, and one of this code's 3 resends.
**Errors:**
- `CUSTOMERS_OTP_INVALID` (400) — verify: wrong code; try again.
- `CUSTOMERS_CHALLENGE_INVALID` (400) — verify or resend: expired, used up, 5 wrong tries, another device's, or the account was blocked meanwhile; start again at `login`.
- `CUSTOMERS_ACCOUNT_LOCKED` (429) — verify: too many wrong codes this hour.
- `CUSTOMERS_OTP_RATE_LIMITED` (429) — resend: this code was already resent 3 times, or the account already had 5 codes this hour; hide "send a new code" and let the customer retype or start again later. No `Retry-After`.
- `VALIDATION_ERROR` (400) — missing field or `challenge_id` not a UUID.
- `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403) — verify: missing or disallowed `Origin` (staging/production).
- `CUSTOMERS_SESSION_CONFLICT` (409) — verify: another sign-in on the same device collided; start again at `login`.
- `UNSUPPORTED_MEDIA_TYPE` (415) — verify: the body is not JSON.
- `RATE_LIMIT_EXCEEDED` (429) — 20/minute per IP.
**Notes:**
- A code can be resent 3 times, and every resend counts toward the account's 5 codes an hour. Separately, beyond 5 security emails an hour to one account the extra emails are silently dropped.
- The trust granted by `trust_device` is bound to this `device_id` and the secret together; refresh needs neither.

### Email links and recovery — `/api/v1/customers/verify-email/`, `…/password/reset/`, `…/password/reset/confirm/`, `…/email/revert/` — **PUBLIC**

**Use it when:** the "Forgot password?" page and the three pages the emailed links open: verify email, reset password, "this wasn't me".
**Methods:**
- `POST /api/v1/customers/verify-email/` — confirm an address from its link (permission: `customers.customer.verify_email`, risk: medium)
- `POST /api/v1/customers/password/reset/` — ask for a reset link (permission: `customers.customer.reset_password_request`, risk: medium)
- `POST /api/v1/customers/password/reset/confirm/` — set a new password from the link (permission: `customers.customer.reset_password_confirm`, risk: high)
- `POST /api/v1/customers/email/revert/` — undo an email change from the previous address (permission: `customers.customer.revert_email`, risk: high)
**Send (create/update):**
- verify, revert: `token` (from the link fragment)
- reset request: `email`
- reset confirm: `token`, `new_password`
**Returns:** reset request → **202** empty `data`, always the same body; the others → 200 message-only envelope. None returns the Profile; re-fetch `GET /me/` if signed in.
**Requires state:** reset request: none; a link is emailed only to an **active** account with that current email (never to a `pending_email`). Reset confirm: a live link (30 minutes); it dies after use, when a newer one is sent, and when the password or email changes. Verify: a live link (24 hours) for the account's pending or unverified address. Revert: a live link (7 days) from a change notice; it survives a password change or reset **until the change is settled** — once the new address has been verified **and** the password was changed after the email change, the link is dead (`CUSTOMERS_TOKEN_INVALID`).
**Side effects:**
- verify: a pending address becomes the account's `email`, verified, and the new address is told; an unverified `email` becomes verified.
- reset confirm: sets the password, **signs out every device**, forgets every trusted device, clears the lockout, **verifies the email**, cancels a pending email change, kills every other link and code, and emails a "password changed" notice. If the email was unverified until then, the account's addresses and consents are cleared (whoever registered the address may not have been its owner).
- revert: puts the previous address back (verified), clears the pending change, **signs out every device**, forgets trusted devices, kills every link and code, and makes the password unusable — the owner then uses "Forgot password" at the restored address. Nobody else is involved.
**Notes:**
- After a reset request always show the same confirmation; say nothing about whether the account exists.
**Errors:**
- `CUSTOMERS_TOKEN_INVALID` (400) — the link is unknown, used, expired or no longer matches the account; offer to send a new one.
- `CUSTOMERS_PASSWORD_WEAK` (400) — reset confirm; the same link can be retried.
- `CUSTOMERS_EMAIL_TAKEN` (409) — verify: another account took the address meanwhile; the link is not spent.
- `RATE_LIMIT_EXCEEDED` (429).

### Profile & consents — `/api/v1/customers/me/`

**Use it when:** the account screen's profile + preferences form.
**Methods:**
- `GET /api/v1/customers/me/` — the caller's own profile (permission: `customers.customer.me`, risk: low)
- `PATCH /api/v1/customers/me/` — partial update of profile and consent fields (permission: `customers.customer.update_me`, risk: medium)
**Send (create/update):**
- update: any of `name`, `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel` — `email` is read-only
**Returns:** Profile.
**Requires state:** a valid customer access token.
**Side effects:** only the fields sent are written. Any actual change to `newsletter_opt_in`, `marketing_opt_in`, or `preferred_channel` appends a `consent_changed` activity event capturing from/to values, the request IP and the consent wording version (the provable-opt-in trail). Turning `newsletter_opt_in` off also cancels any product-announcement email still queued for the customer `(notifications module)`. Other field edits log nothing.
**Errors:** none beyond the global auth failures and `VALIDATION_ERROR` (400).

### Password change — `/api/v1/customers/me/password/`

**Use it when:** the account screen's change-password form.
**Methods:**
- `POST /api/v1/customers/me/password/` — change the password, current password required (permission: `customers.customer.change_password`, risk: high)
**Send (create/update):**
- `current_password`, `new_password`
**Returns:** message-only envelope ("Password changed. Please log in again.").
**Requires state:** a valid customer access token; knowledge of the current password; fewer than 10 password re-checks by this customer in the last hour (shared with `me/email/` and `me/delete/`).
**Side effects:** **every session on every device is revoked**, including the calling one — all refresh tokens die and the client must log in again everywhere. Sessions created before the change are rejected even if a stale access token is presented. Trusted devices are forgotten (the next login asks for a code), outstanding links and codes die, and a "password changed" notice is emailed to a verified address.
**Errors:**
- `CUSTOMERS_PASSWORD_INCORRECT` (400) — current password wrong; `error.details.current_password`.
- `CUSTOMERS_PASSWORD_WEAK` (400) — new password fails the validators; the validator messages are joined in `error.message` (`details` is `{}`).
- `RATE_LIMIT_EXCEEDED` (429) — 10 password re-checks this hour (with `me/email/` and `me/delete/`); honor `Retry-After`.

### Email, verification and sign-in security — `/api/v1/customers/me/…`

**Use it when:** the account screen's email section ("Resend verification", "Change email"), its security section (trusted devices, "always ask for a code"), and "Delete my account".
**Methods:**
- `POST /api/v1/customers/me/verify-email/resend/` — another verification link (permission: `customers.customer.resend_verification`, risk: low)
- `POST /api/v1/customers/me/email/` — move the account to a new address (permission: `customers.customer.change_email`, risk: high)
- `GET /api/v1/customers/me/devices/` — trusted devices (permission: `customers.trusted_device.list`, risk: low)
- `DELETE /api/v1/customers/me/devices/<id>/` — stop trusting one (permission: `customers.trusted_device.delete`, risk: low)
- `POST /api/v1/customers/me/security/otp/` — start switching "always ask for a code" (permission: `customers.customer.request_otp_setting`, risk: medium)
- `POST /api/v1/customers/me/security/otp/confirm/` — apply it with the emailed code (permission: `customers.customer.confirm_otp_setting`, risk: medium)
- `POST /api/v1/customers/me/delete/` — start deleting the account (permission: `customers.customer.request_deletion`, risk: critical)
- `POST /api/v1/customers/me/delete/confirm/` — delete it with the emailed code (permission: `customers.customer.confirm_deletion`, risk: critical)
**Send (create/update):**
- resend: none
- email: `new_email`, `current_password`
- otp setting: `enabled` (boolean)
- delete: `password`
- the two confirms: `challenge_id`, `code`
**Returns:** resend → 202 `{ email }` (where the link went); email → 202 Profile (with `pending_email`); devices → list[TrustedDevice] (unpaginated) | message-only envelope; otp setting → 202 CodeChallenge, or 200 Profile with message "Nothing to change." when the value is already set; otp confirm → Profile; delete → 202 CodeChallenge; delete confirm → message-only envelope.
**Requires state:** a valid customer access token. Resend: a pending or unverified address. Email: the current password. Email and delete: fewer than 10 password re-checks by this customer in the last hour (shared with `me/password/`); email also fewer than 5 email-change requests in the last hour. Device delete: the device belongs to the caller (else 404). Confirms: a live challenge of that kind belonging to the caller. Delete: the password, and **no open order and no money owed either way** `(orders module)` — checked again at confirm.
**Side effects:**
- email: the address becomes `pending_email` and is emailed a verification link — or, if another account already uses it, a plain notice with no link (the response is the same either way). A verified current address gets a notice with a 7-day "this wasn't me" link, which stops working early once the new address is verified and the password is then changed. Sending the current address cancels a pending change. `email` changes only when the link is opened; then trusted devices are forgotten and old links and codes die, but signed-in sessions stay signed in.
- otp confirm: the setting changes, the code proves the inbox (email verified), and a notice is emailed.
- delete confirm: the account is **anonymized** — name becomes "Former customer", email a random `deleted-<hex>@invalid`, phone, birth date and consents cleared; addresses, wishlist, stock alerts, activity, trusted devices, links and codes deleted; every session revoked; queued email cancelled; a central audit event `(audit module)`. Orders keep their shipping snapshot for the store's books and reviews stay, shown as "Former customer". It cannot be undone and the old email and password no longer sign in.
**Errors:**
- `CUSTOMERS_EMAIL_NOTHING_TO_VERIFY` (400) — resend with nothing unverified.
- `CUSTOMERS_PASSWORD_INCORRECT` (400) — email or delete with a wrong password; `error.details.current_password`.
- `CUSTOMERS_OTP_INVALID` (400), `CUSTOMERS_CHALLENGE_INVALID` (400) — as at login.
- `CUSTOMERS_OTP_RATE_LIMITED` (429) — 5 codes already sent this hour.
- `RATE_LIMIT_EXCEEDED` (429) — email or delete: the password re-check budget (10/hour, shared with `me/password/`) or, for email, the 5/hour email-change budget is spent; honor `Retry-After`.
- `CUSTOMERS_DELETION_BLOCKED` (409) — an order is open or money is owed; `error.details.order_numbers` lists them as order-number strings (`MW-2026-000123`). Returned by `me/delete/` and again by `me/delete/confirm/` if an order opened in between — including one placed at the same moment as the confirm (the code is then spent; start over).
- `NOT_FOUND` (404) — device id not the caller's.
### Back-in-stock alerts — `/api/v1/customers/me/stock-alerts/`

**Use it when:** the "notify me" button on an out-of-stock variant of the product page, and the account screen's list of alerts.
**Methods:**
- `GET /api/v1/customers/me/stock-alerts/` — the caller's alerts, newest first (permission: `customers.stock_alert.list`, risk: low)
- `POST /api/v1/customers/me/stock-alerts/` — ask to be emailed when a variant is back (permission: `customers.stock_alert.create`, risk: low)
- `DELETE /api/v1/customers/me/stock-alerts/<id>/` — cancel a pending alert or clear a notified one (permission: `customers.stock_alert.delete`, risk: low)
**Send (create/update):**
- create: `variant` (UUID of the out-of-stock variant, from the product detail in the inventory module)
**Returns:** list[StockAlert] (unpaginated) | StockAlert (201) | message-only envelope.
**Requires state:** a valid customer access token; create: a **verified email**, and the variant active on a product the storefront shows `(inventory module)` and out of stock; no pending alert for it yet.
**Side effects:** none at once. A job run every 30 minutes emails the customer once the variant is in stock and on sale again `(notifications module)` and sets `notified_at`. Stock is not held for them. Deleting the account deletes its alerts.
**Notes:**
- Offer the button only where the variant's `availability` is `out_of_stock`.
- The email can arrive up to about 30 minutes after the restock (plus the email worker's delay).
**Errors:**
- `CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED` (403) — send the shopper to verify their email first.
- `CUSTOMERS_STOCK_ALERT_VARIANT_UNAVAILABLE` (400) — the variant is withdrawn or off the storefront.
- `CUSTOMERS_STOCK_ALERT_IN_STOCK` (400) — it is in stock; offer "add to cart" instead.
- `CUSTOMERS_STOCK_ALERT_DUPLICATE` (400) — already waiting; treat as success.
- `VALIDATION_ERROR` (400) — `variant` missing or not a UUID, or a body that is not a JSON object.
- `NOT_FOUND` (404) — unknown variant (create) / not the caller's alert (delete).

### Signed-in sessions — `/api/v1/customers/me/sessions/`

**Use it when:** the account screen's "where you're signed in" list, with "sign out" per device and "sign out everywhere else".
**Methods:**
- `GET /api/v1/customers/me/sessions/` — the caller's live sessions, most recently used first (permission: `customers.session.list`, risk: low)
- `DELETE /api/v1/customers/me/sessions/<id>/` — sign one session out, this one included (permission: `customers.session.sign_out`, risk: medium)
- `POST /api/v1/customers/me/sessions/revoke-others/` — sign out every session except this one (permission: `customers.session.sign_out_others`, risk: medium)
**Send (create/update):** none.
**Returns:** list[Session] (unpaginated) | message-only envelope `"Signed out."` | `{ revoked }` (how many were signed out).
**Requires state:** a valid customer access token; for `DELETE`, a live session of the caller with that id (else 404).
**Side effects:** the signed-out sessions die at once: their next call gets 401 `AUTHENTICATION_FAILED` (`details.reason: "session_revoked"`) and their refresh tokens stop working. Signing out the current session also clears the refresh cookie — treat it as a logout. Trusted devices are not forgotten (use the devices endpoints for that).
**Notes:**
- At most 5 sessions exist; a sixth login signs out the least recently used.
- `id` changes on every refresh; re-read the list after any change.
**Errors:**
- `NOT_FOUND` (404) — no live session with that id belongs to the caller.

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
**Side effects:** the first address created becomes both defaults regardless of the flags sent (also when two creates arrive at once: they are serialized per customer); setting a default flag `true` clears it from the previous holder atomically. Deleting an address promotes nothing — a default can end up unset. Orders are unaffected (they snapshot addresses at placement).
**Errors:**
- `CUSTOMERS_ADDRESS_LIMIT_REACHED` (400) — the book already holds 10.
- `NOT_FOUND` (404) — unknown id or another customer's address.

### Wishlist — `/api/v1/customers/me/wishlist/`

**Use it when:** the heart/bookmark button on product cards and the wishlist grid screen.
**Methods:**
- `GET /api/v1/customers/me/wishlist/` — the caller's wishlist with embedded product cards, newest first; `?product=<uuid>` narrows to one product (permission: `customers.wishlist_item.list`, risk: low)
- `POST /api/v1/customers/me/wishlist/` — bookmark a product, or one variant of it (permission: `customers.wishlist_item.create`, risk: low)
- `DELETE /api/v1/customers/me/wishlist/<id>/` — remove; the id is the **wishlist item's**, not the product's (permission: `customers.wishlist_item.delete`, risk: low)
**Send (create/update):**
- add: `product` (UUID, required); `variant` (UUID, optional — one variant of that product)
**Returns:** list[WishlistItem] (unpaginated) | WishlistItem (201); delete returns a message-only envelope.
**Requires state:** a valid customer access token; add requires the product to exist and be on the storefront — published, with an active brand, category and department `(inventory module)`; the pair must not already be wishlisted.
**Side effects:** add logs a `wishlist_added` activity event; remove logs `wishlist_removed`. A product that later leaves the storefront (archived, or its brand or category deactivated) is hidden from the GET but kept; it reappears if the product returns.
**Errors:**
- `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE` (400) — the storefront does not show the product.
- `CUSTOMERS_WISHLIST_VARIANT_INVALID` (400) — the `variant` is not an active variant of the `product`.
- `CUSTOMERS_WISHLIST_DUPLICATE` (400) — that product (or that variant) is already wishlisted, also when two identical saves race; treat as success in the UI.
- `VALIDATION_ERROR` (400) — `product` missing, `product` or `variant` not a UUID, or a body that is not a JSON object.
- `NOT_FOUND` (404) — no such product or variant (add) / not the caller's item (remove).

### My reviews — `/api/v1/customers/me/reviews/`

**Use it when:** the "write a review" box on the product page and the account screen's "my reviews" list with moderation status.
**Methods:**
- `GET /api/v1/customers/me/reviews/` — the caller's reviews with status + moderation note, newest first; `?product=<uuid>` returns only the review of that product (permission: `customers.review.list_own`, risk: low)
- `POST /api/v1/customers/me/reviews/` — submit a review; enters moderation as `pending` (permission: `customers.review.create`, risk: medium)
- `PATCH /api/v1/customers/me/reviews/<id>/` — edit; **resets the review to `pending`** for re-moderation (permission: `customers.review.update`, risk: low)
- `DELETE /api/v1/customers/me/reviews/<id>/` — delete; frees the one-review-per-product slot (permission: `customers.review.delete`, risk: low)
**Send (create/update):**
- submit: `product` (UUID), `rating` (1–5), `body` (required, ≤ 2000); `title` (optional, ≤ 100)
- edit: any of `rating`, `title`, `body`
**Returns:** list[ReviewOwn] (unpaginated) | ReviewOwn; delete returns a message-only envelope.
**Requires state:** a valid customer access token. Submit: the product exists and is on the storefront — published, with an active brand, category and department `(inventory module)` — and the caller has no existing review for it (a `rejected` review still occupies the slot). Edit/delete: the review belongs to the caller (else 404).
**Side effects:** submit logs a `review_submitted` activity event and places the review in the staff moderation queue. Edit returns the review to `pending` (it leaves the storefront if it was `published`), marks `is_edited`, and clears the prior verdict and note. Delete removes it from the storefront and the product's rating aggregate immediately. Edit and delete also update the rating shown on the product's cards `(inventory module)`.
**Notes:**
- Nothing a customer writes is publicly visible until a moderator approves it.
**Errors:**
- `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE` (400) — the storefront does not show the product.
- `CUSTOMERS_REVIEW_DUPLICATE` (400) — a review for this product already exists (also when two submissions race); offer the edit flow.
- `VALIDATION_ERROR` (400) — a missing or malformed field (checked before the product is looked up), or a body that is not a JSON object.
- `NOT_FOUND` (404) — no such product / not the caller's review.

### Activity — `/api/v1/customers/me/activity/`, `…/me/recently-viewed/`

**Use it when:** fire a tracking beacon when a logged-in shopper opens a product page or runs a search; render the "recently viewed" strip on the home/account screens.
**Methods:**
- `POST /api/v1/customers/me/activity/` — record a `product_viewed` or `product_searched` event; throttle 120/min per customer (permission: `customers.activity_event.track`, risk: low)
- `GET /api/v1/customers/me/recently-viewed/` — up to 20 distinct recently viewed products as cards, newest first (permission: `customers.activity_event.recently_viewed`, risk: low)
**Send (create/update):**
- track: `event_type`; plus `product` (UUID) for `product_viewed`, or `search_query` (≤ 200) for `product_searched`
**Returns:** track → 201 message-only envelope; recently-viewed → list[RecentlyViewed] (unpaginated).
**Requires state:** a valid customer access token; a tracked `product` must exist and be on the storefront. Recently-viewed is empty until `product_viewed` events have been tracked.
**Side effects:** track appends one immutable activity event (also visible to administrators in the customer's timeline). Recently-viewed: none; products no longer published are left out.
**Notes:**
- Only the two event types above may be sent — everything else (`wishlist_added`, `login`, `consent_changed`, …) is written server-side by the action itself and rejected here.
- Events are pruned after 12 months (retention policy); recently-viewed only ever reflects the retained window.
**Errors:**
- `VALIDATION_ERROR` (400) — wrong event type, or missing `product`/`search_query` for the type.
- `NOT_FOUND` (404) — tracked `product` does not exist or the storefront does not show it.
- `RATE_LIMIT_EXCEEDED` (429) — beacon bursts beyond 120/min; drop, don't queue.

### Public product reviews — `/api/v1/customers/public/reviews/` — **PUBLIC**

**Use it when:** the review list + star summary on the storefront product detail page (owned by the inventory module's UI; this endpoint plugs into it).
**Methods:**
- `GET /api/v1/customers/public/reviews/?product=<uuid>` — published reviews of one product, newest first or `?ordering=highest|lowest`, optionally `?rating=1…5`; no auth; throttle `storefront_read` 120/min/IP; paginated (permission: `customers.review.list_public`, risk: low)
**Send (create/update):** none — `?product=` is required.
**Returns:** paginated list[ReviewPublic]; `meta.rating` carries `{ average, count, breakdown }` derived from published reviews — `breakdown` is `{ "5": n, "4": n, "3": n, "2": n, "1": n }` (every key present), for the star-bar chart. The summary covers all published reviews even when `?rating=` narrows the page.
**Requires state:** none — an unknown product id yields an empty page with `rating: { average: null, count: 0, breakdown: { "5": 0, … "1": 0 } }`, not a 404.
**Side effects:** none.
**Notes:**
- Only `published` reviews of a product that is itself still published appear; the reviewer is a display name only ("Former customer" once its author deleted the account).
- Take the product's UUID from inventory's public product detail (`id` field) — this endpoint is UUID-addressed while inventory's detail is slug-addressed.
- A successful response carries `Cache-Control: public, max-age=60`, so a review a moderator just published may take up to a minute to appear through a cache.
**Errors:**
- `VALIDATION_ERROR` (400) — `product` missing or not a UUID, an unknown `ordering`, or `rating` outside 1–5.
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
- restore: `reason` (optional, ≤ 255)
**Returns:** paginated list[CustomerAdminList] | CustomerAdminDetail (read, block, restore).
**Requires state:** an administrator (`is_staff`) token. Block requires the customer to be active; restore requires them to be blocked; neither works on a deleted account.
**Side effects:** block revokes **every** live session (the shopper is signed out everywhere within seconds), forgets trusted devices, kills outstanding links and codes, and stores the reason; restore clears the block reason **and** any login-lockout state, but does not resurrect sessions. Both emit a central audit event `(audit module)`.
**Errors:**
- `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED` (400) — block an already-blocked customer.
- `CUSTOMERS_CUSTOMER_NOT_BLOCKED` (400) — restore an active customer.
- `CUSTOMERS_CUSTOMER_DELETED` (409) — the customer deleted the account.
- `VALIDATION_ERROR` (400) — `?status=` other than `active`/`blocked`; block without a reason; a reason over 255 characters; a body that is not a JSON object.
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

### Admin customer wishlist — `/api/v1/customers/admin/<id>/wishlist/`

**Use it when:** the wishlist panel on the admin customer profile screen.
**Methods:**
- `GET /api/v1/customers/admin/<id>/wishlist/` — the customer's wishlist, newest first, unpaginated (permission: `customers.wishlist_item.list_admin`, risk: low)
**Send (create/update):** none.
**Returns:** list[WishlistItem].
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
- moderate: `approve` (boolean, required); `expected_updated_at` (required — the row's `updated_at` exactly as the queue returned it); `note` (optional, ≤ 255 — shown to the review's author on rejection)
**Returns:** paginated list[ReviewModeration] | ReviewModeration (with the new `status`).
**Requires state:** an administrator token; moderate requires the review to be `pending` (an edited review re-enters `pending`; a published/rejected one cannot be re-moderated until the customer edits it) **and unchanged since the moderator read it** (`expected_updated_at` equals its current `updated_at`).
**Side effects:** approve makes the review visible on the public list and in the product's rating aggregate (and the product cards' rating `(inventory module)`) immediately; reject hides it while keeping the customer's one-review-per-product slot occupied. Either verdict emits a central audit event `(audit module)`.
**Errors:**
- `CUSTOMERS_REVIEW_STATUS_INVALID` (400) — the review is not pending.
- `CUSTOMERS_REVIEW_CHANGED` (409) — the review changed after it was read (usually the customer edited the text); reload the queue row and decide again on what it now says.
- `VALIDATION_ERROR` (400) — a bad `?status=` or `?customer=` value on the queue, or missing `approve` or `expected_updated_at`.
- `NOT_FOUND` (404) — unknown review id.

## 8. Flows

**Register, verify and sign in (shopper)**
1. `POST /api/v1/customers/register/` `{ email, password, name, … }` → 202. Always show "check your email".
   - Failure `CUSTOMERS_PASSWORD_WEAK` → show the validator messages inline.
2. The email opens `/verify-email#token=<t>` → `POST /api/v1/customers/verify-email/` `{ token }` → 200. (Optional: step 4's code also verifies the address.)
3. `POST /api/v1/customers/login/` `{ email, password, device_id }` → on a trusted device, LoginResult; otherwise 401 `CUSTOMERS_OTP_REQUIRED` with `error.details.challenge_id`.
   - Failure `CUSTOMERS_ACCOUNT_LOCKED` (429) → show a "try again later" state with `locked_until` (the same for an address with no account).
   - Failure `CUSTOMERS_ACCOUNT_BLOCKED` (401) → show a support path.
4. Show the code screen → `POST /api/v1/customers/login/verify/` `{ challenge_id, code, device_id, trust_device }` → LoginResult.
   - Failure `CUSTOMERS_OTP_INVALID` → let them retype; "send a new code" → `POST /api/v1/customers/login/resend/` `{ challenge_id, device_id }`.
   - Resend failure `CUSTOMERS_OTP_RATE_LIMITED` (429) → the code was resent 3 times or 5 codes went out this hour; hide "send a new code".
   - Failure `CUSTOMERS_CHALLENGE_INVALID` → back to step 3.
5. When an authenticated request returns 401 `AUTHENTICATION_FAILED` with `details.reason: "token_not_valid"`: `POST /api/v1/customers/refresh/` → new access; retry once. Any other reason → sign in again. (Never route the `login` endpoints through this refresh interceptor: `CUSTOMERS_OTP_REQUIRED` is also a 401.)
   - Failure `CUSTOMERS_REFRESH_INVALID` / `CUSTOMERS_REFRESH_REUSED` → clear tokens, return to login.
6. `POST /api/v1/customers/logout/` on sign-out.

**Forgot password (shopper)**
1. `POST /api/v1/customers/password/reset/` `{ email }` → 202; always "If an account uses that email, a link is on its way".
2. `/reset-password#token=<t>` → `POST /api/v1/customers/password/reset/confirm/` `{ token, new_password }` → 200; every device is signed out.
   - Failure `CUSTOMERS_PASSWORD_WEAK` → inline; the same link can be retried.
   - Failure `CUSTOMERS_TOKEN_INVALID` → offer step 1 again.
   - If the account's email was never verified before, its saved addresses and marketing consents are cleared by this step; the reset page can say "if you had saved addresses, check them after signing in".
3. Log in (a code is asked, since trusted devices were forgotten).

**Change email (shopper)**
1. `POST /api/v1/customers/me/email/` `{ new_email, current_password }` → 202 Profile with `pending_email`.
   - Failure `CUSTOMERS_PASSWORD_INCORRECT` → inline on the password field.
   - Failure `RATE_LIMIT_EXCEEDED` (429) → "too many attempts, try again later" (`Retry-After`).
2. The new address's link → `POST /api/v1/customers/verify-email/` → `email` switches.
3. If the change was not the owner's: the old address's notice → `/revert-email#token=<t>` → `POST /api/v1/customers/email/revert/` → address restored, everyone signed out → Forgot password.
   - Failure `CUSTOMERS_TOKEN_INVALID` → the link is used, older than 7 days, or the change is settled (the new address was verified and the password changed afterwards); the owner must contact the store.

**Delete my account (shopper)**
1. `POST /api/v1/customers/me/delete/` `{ password }` → 202 `{ challenge_id }`.
   - Failure `CUSTOMERS_DELETION_BLOCKED` → list `error.details.order_numbers`; the customer waits for them to finish or be settled.
   - Failure `RATE_LIMIT_EXCEEDED` (429) → too many password attempts this hour (shared with password and email change); honor `Retry-After`.
2. `POST /api/v1/customers/me/delete/confirm/` `{ challenge_id, code }` → 200; drop all local tokens.

**Review a product (shopper + moderator + storefront)**
1. Shopper on a product page (product UUID from the inventory detail): `POST /api/v1/customers/me/reviews/` `{ product, rating, body }` → 201 ReviewOwn, `status: "pending"`.
   - Failure `CUSTOMERS_REVIEW_DUPLICATE` → load `GET /api/v1/customers/me/reviews/`, open the existing review in the edit flow.
2. Moderator: `GET /api/v1/customers/admin/reviews/` → the pending queue → `POST /api/v1/customers/admin/reviews/<id>/moderate/` `{ approve: true, expected_updated_at: <row.updated_at> }` → `status: "published"`.
   - Reject branch: `{ approve: false, expected_updated_at, note }` → the shopper sees the note in their "my reviews" list.
   - Failure `CUSTOMERS_REVIEW_CHANGED` (409) → the shopper edited it meanwhile; reload the queue and read it again.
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
3. `GET /api/v1/customers/admin/<id>/wishlist/` → saved products; `POST /api/v1/customers/admin/<id>/block/` `{ reason }` → all sessions revoked, audit event `(audit module)`.
4. Later: `POST /api/v1/customers/admin/<id>/restore/` → the customer may log in again.

**Session numbers (stated here because the §19.5 review could not find them):** customer sessions share the staff lifetimes — 7-day absolute (counted from sign-in; a refresh never extends it), 12-hour idle (pushed forward on refresh); access tokens live 15 minutes (24 hours in development); at most **5** active devices per customer, the least-recently-used evicted on the 6th. The login lockout is **per email address** (5 consecutive failures → 15 minutes, whether or not the address has an account), independent of the per-IP throttle, and its 429 carries **no** `Retry-After`. Password rules: minimum 12 characters, not entirely numeric, not a common password, not similar to the account's attributes. `device_id` is a client-chosen stable string (≤ 100 chars); re-login with the same id replaces that device's session. **Serialize refresh calls (single-flight)** — there is no grace window for concurrent rotation, and a race trips reuse detection, revoking the whole family. In `meta`, `rating.count` is the aggregate's own count of published reviews; `meta.count` is the paginator's row count — they coincide on page requests but only `rating.count` is the aggregate.

## 9. Gaps

- **Email is delivered by a separate worker process** (`notifications` module). If the operator has not configured SMTP or is not running the worker, codes and links never arrive; the API still answers normally, and a customer on an untrusted device cannot finish logging in.
- **No guest/anonymous activity tracking.** Only logged-in shoppers are tracked; there is no cookie/fingerprint identity for pre-login browsing, and nothing to merge at login.
- **No OAuth/social login and no SMS codes** — email + password, with emailed codes, is the only credential.
- **Cross-site storefronts are not supported in staging or production.** The refresh and device cookies are `SameSite=Lax` and host-only, so the storefront and the API must share a registrable domain.
- **Non-browser production clients** (native apps) have no refresh or trusted-device transport: staging and production use cookies only.
- **The admin gate is `is_staff`, not per-key permissions.** Every administrator reaches every `/admin/…` endpoint; permission keys are descriptive for the registry, not enforced per key. Per-key enforcement is an authorization change (`CLAUDE.md` §28 item 5) that needs its own approved session.
- **No admin view of one customer's reviews list apart from the moderation queue's `?customer=` filter.**
- **The storefront URL the emailed links open is server configuration** (the deployment's storefront base URL); the three link routes must exist on exactly that origin.
- **Trusted devices** carry no "this device" flag (compare `device_id` with the one this browser stores) and have no count limit.
- **Back-in-stock alerts are not capped per customer** and are checked every 30 minutes, not at the moment of restock.
- **Deletion is anonymization, not erasure.** Orders keep their shipping snapshot (recipient, phone, address) for the store's books, and reviews stay under "Former customer".
- **Accounts registered before 2026-09-26 start unverified**, so their owners must verify (a link, a login code or a reset) before their next checkout.
- **`meta.rating.count` vs `meta.count`:** both count published reviews for the product; they coincide on page requests but only `rating.count` is the aggregate.
- **Anyone who knows an address can lock its sign-in for 15 minutes** by failing 5 times, and keep it locked by repeating that (bounded only by the 20/minute per-IP login throttle). This was already true of real accounts; since 2026-09-27 it applies to every address alike, the accepted price of the lockout not revealing whether an account exists. A password reset clears the lock, but a determined attacker can set it again; a signed-in shopper is not affected (sessions are untouched).
- **Moderation `note` on approval** is stored but only surfaces to the customer on rejection; nothing exposes approval notes.
- **A "this wasn't me" link lapses once the change is settled** (owner decision 2026-09-27): after the new address is verified and the password is then changed, the previous address can no longer undo the change, even within the 7 days. Someone who knew the password, changed the email to an inbox they control, verified it and changed the password leaves the owner no self-service way back; recovery then goes through the store.
