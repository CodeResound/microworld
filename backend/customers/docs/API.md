# API Documentation — Customers

**Owner app:** `customers`
**Version:** 3.0.3
**Status:** Active
**Created:** 2026-08-18
**Base prefix:** `/api/v1/customers/`
**Auth:** Three surfaces. (1) **Public account endpoints** (register, login, `login/verify`, `login/resend`, refresh, and the emailed-link endpoints in §10): no auth, scoped per-IP throttles. (2) **Customer self-service** (`/me/…` + logout): Bearer customer access token via `CustomerJWTAuthentication` — every query is ownership-scoped, so another customer's record is a 404, never a 403. (3) **Staff admin oversight** (`/admin/…`): Bearer staff access token AND `is_staff` — interim access pattern (`CLAUDE.md` §9). See `SECURITY.md` §1 for why the two token surfaces are disjoint.
**Throttle:** `customer_register` 10/hour/IP (register), `customer_login_ip` 20/minute/IP (login), `customer_refresh` 60/minute/IP (refresh), `customer_activity` 120/minute per customer (activity tracking), `customer_code` 20/minute/IP (§1.5–§1.6, §11 confirms), `customer_token_confirm` 20/minute/IP (§10.1, §10.3, §10.4), `customer_password_reset_ip` 20/hour/IP + `customer_password_reset_email` 5/hour per submitted email (§10.2), `customer_email_resend` 5/hour per customer (§11.1), `customer_password_check` 10/hour per customer shared by every endpoint that re-checks the password after login (§2.3, §11.2, §11.5 request), `customer_email_change` 5/hour per customer (§11.2, on top of `customer_password_check`), `storefront_read` 120/minute/IP (public product reviews — inventory's storefront scope, reused deliberately: the review list renders inside inventory's product page). All other endpoints use the project defaults (`AnonRateThrottle` 100/hour / `UserRateThrottle` 1000/hour). Scoped throttles replace the defaults on their views; a trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
**Access level:** Mixed — public account + public review-read surface, customer-owned self-service surface, staff-only oversight surface.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial API docs for the customers rebuild — 28 endpoints: account/session, profile + consents, addresses, wishlist, reviews with moderation, activity log, admin oversight |
| 2.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 7: §7.1 a successful public review list carries `Cache-Control: public, max-age=60` |
| 2.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 3, migration `0003_customer_email_security`. **Contract changes:** §1.1 register always 202 (no `CUSTOMERS_EMAIL_TAKEN`); §1.2 login on an untrusted device → 401 `CUSTOMERS_OTP_REQUIRED`; refresh and trust secret in cookies in staging/production, `Origin` checked on §1.3/§1.4. New §1.5–§1.6 (codes), §10 (links and recovery), §11 (email change, devices, the always-ask setting, deletion), §8.6 (staff wishlist read). §6.2/§7.1 hide unpublished products; §8.1 `?status=` validated; consent provenance; `error.details.reason` on 401s |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §9.1 moderation queue: `?customer=<uuid>` and `?status=all`; rows carry `edited_at` (migration `0002_review_edited_at`) |
| 2.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1 (storefront 0.1, 0.4): §7.1 public reviews run no authentication, so a customer token is ignored instead of refused with 401; §4.1 the wishlist and §6.2 recently viewed list only products the storefront still shows (published, active brand, active category) — hidden items are kept; the staff read (§8.6) still lists every item |
| 2.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 2: §5.3, §5.4 and §9.2 also rewrite inventory's rating copy on the product; §7.1 `meta.rating.average` rounds halves up (the card's rule, so the two never disagree); embedded ProductCards gain `default_variant`, `price_min`, `price_max`, `rating_average`, `rating_count` |
| 2.4.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 5: §1.2/§1.5 `CUSTOMERS_ACCOUNT_LOCKED` carries `details.locked_until`; new §11.6 signed-in sessions (list, sign out one, sign out others); §7.1 `?ordering=`, `?rating=`, `is_verified_purchase`, `meta.rating.breakdown`; §5.1 and §4.1 `?product=`; §4.2 optional `variant` (new `CUSTOMERS_WISHLIST_VARIANT_INVALID`) |
| 2.5.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 6: new §12 back-in-stock alerts (list, create, delete) and four `CUSTOMERS_STOCK_ALERT_*` codes; §11.5 deletion also deletes stock alerts |
| 2.5.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fixes, no shape change (`DEBUG_HISTORY.md` 2026-09-27): refresh keeps the sign-in's 7-day absolute expiry (each rotation restarted it); a concurrent duplicate wishlist save or review answers `CUSTOMERS_WISHLIST_DUPLICATE` / `CUSTOMERS_REVIEW_DUPLICATE` (was a 500); `password/reset/` answers a non-object body with `VALIDATION_ERROR` (was a 500); §4.1 and §6.2 also hide products under an inactive department (inventory's visibility rule) |
| 2.6.0 | 2026-09-27 | AI (Claude Opus 5.5) | Auth hardening (`DEBUG_HISTORY.md` 2026-09-27, owner-approved): §1.2 an email with no account locks exactly like a real one (5 failures → 429 `CUSTOMERS_ACCOUNT_LOCKED` with `details.locked_until`) and costs the same single hash check; §1.6 a code is resent at most 3 times and each resend spends one of the 5 codes an hour (new 429 `CUSTOMERS_OTP_RATE_LIMITED` on resend); §2.3, §11.2, §11.5 throttled per customer (`customer_password_check`, and `customer_email_change` on §11.2). No shape change and no new error code |
| 3.0.0 | 2026-09-27 | AI (Claude Opus 5.5) | Remaining-audit batch (`DEBUG_HISTORY.md` 2026-09-27, owner-approved; migration `0007_session_expired_reason_purge_indexes`). **Breaking:** §9.2 requires `expected_updated_at` (the review's `updated_at` from §9.1) and refuses a review edited since with new 409 `CUSTOMERS_REVIEW_CHANGED`; §1.2/§1.5 accept JSON bodies only (`UNSUPPORTED_MEDIA_TYPE` 415) and, with cookie transport, an allow-listed `Origin` (`CUSTOMERS_ORIGIN_NOT_ALLOWED` 403). **Additive:** §9.1 rows carry `updated_at`; new 409 `CUSTOMERS_SESSION_CONFLICT` (§1.2, §1.3, §1.5); §8.4 `reason` validated (≤ 255, normalized). **Fixes:** §10.4 a revert link stops working once the new address is verified and the password changed after the email change (owner decision); §1.3 only a rotated token counts as reuse (a signed-out, evicted or expired one is `CUSTOMERS_REFRESH_INVALID`), expired sessions are recorded as `expired`; §4.2, §5.2 and §6.1 use the storefront's visibility rule, not `status` alone; §4.2, §5.2, §8.4, §12.1 answer a non-object body with `VALIDATION_ERROR` (was a 500); §8.1 `?status=blocked` leaves deleted accounts out; §2.2 writes only the changed fields; §3.2/§3.3 and §11.5 run under the customer row lock |
| 3.0.1 | 2026-09-27 | AI (Claude Opus 5.5) | §1.2 business rules: the trusted-device secret is hashed by the shared `core.security.hash_opaque_token` (was this app's `services.sha256_hex`; same SHA-256 hex digest). No behaviour change |
| 3.0.2 | 2026-12-08 | AI (Claude Opus 5.5) | Customer search's email and phone legs gain trigram indexes (ROADMAP.md §3.12). No contract change |
| 3.0.3 | 2026-12-11 | AI (Claude Opus 5.5) | No HTTP contract change. Public review list query access pattern: `meta.rating` comes from one grouped query instead of three |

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

The refresh credential is an **opaque** 48-byte token (never a JWT); only its SHA-256 lands in `CustomerSession.refresh_token_hash`. Development returns it in the body; staging and production (`AUTH_REFRESH_COOKIE_ENABLED`) set it as the `microworld_customer_refresh` cookie (`Secure; HttpOnly; SameSite=Lax; Path=/api/v1/customers/`) and never put it in a body; the same applies to the trusted-device secret (`microworld_customer_device`, 90 days; body field `trust_token` in development). Each session carries `auth_time` (the login behind it), copied through rotation; a session whose `auth_time` precedes `password_changed_at` is refused by the authenticator (`session_stale`) and by refresh. Refresh rotates the token: the old session row is revoked (`rotated`) and a new row is created in the same `family_id`. Presenting a retired (already-rotated) refresh token revokes **every active session in the family** (`rotated_reuse`) — the stolen-token containment rule. Only a `rotated` row counts: a token whose session was signed out, evicted, expired or ended by a password change is simply `CUSTOMERS_REFRESH_INVALID` (since 2026-09-27, as on the staff surface). Session rows are deleted 90 days after their absolute expiry (`SESSION_RETENTION_AFTER_EXPIRY`, `purge_expired_tokens`). Sessions reuse the staff lifetimes (`AUTH_SESSION_IDLE_LIFETIME` 12h idle, renewed by each refresh; `AUTH_SESSION_ABSOLUTE_LIFETIME` 7d absolute, counted from sign-in and carried unchanged through every rotation); at most `CUSTOMER_MAX_ACTIVE_DEVICES` (5) active devices per customer — logging in on a sixth device evicts the least-recently-used session (`device_limit`) rather than refusing the login, and re-login on a known `device_id` replaces that device's session (`replaced_same_device`). Full field contract: `DATA_CONTRACT.md §2`; design rationale: `SECURITY.md` §3.

---

## 1. Account (public)

### 1.1 Register — `POST /api/v1/customers/register/`

**Policy key(s):** `customers.customer.register` (risk: medium)
**Access:** **public** (no auth). Throttle scope `customer_register` — 10/hour/IP.
**Request:** `{ "email": "sita@example.com", "password": "…", "name": "Sita Sharma", "phone": "98XXXXXXXX", "gender": "female", "date_of_birth": "1998-04-14", "newsletter_opt_in": true, "marketing_opt_in": false, "preferred_channel": "email" }` — `email`, `password`, `name` required; the rest optional.
**Response:** **202**, empty `data`, message "Check your email to finish creating your account." — identical whether or not the address already has an account.
**Validation rules:** email lowercased (the serializer declares `email` explicitly so the model's uniqueness check cannot answer "already exists"); password through Django's validators (min length 12, common/numeric/similarity checks — same set as staff) and hashed with Argon2; `name`/`phone` normalized (§39.2).
**Error codes:** `CUSTOMERS_PASSWORD_WEAK` (400 — checked first, before any lookup); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** `services.register_customer` hashes the password on every path so a new and a taken address cost the same. A new address → `create_customer_account` (unverified) + a `customer.verify_email` security email; a concurrent registration that wins the unique constraint falls through to the taken path. A taken address → a `customer.account_exists` email to that account, nothing else. Registration logs a `consent_changed` activity event with the initial flags, the IP and `wording_version` (provable opt-in baseline). An account left unverified and never signed in to for 7 days is purged by `purge_expired_tokens`, unless a registered deletion guard names an open obligation or another module still references it (an order).

### 1.2 Login — `POST /api/v1/customers/login/`

**Policy key(s):** `customers.session.login` (risk: high)
**Access:** **public** (no auth). Throttle scope `customer_login_ip` — 20/minute/IP. **JSON body only** (`Content-Type: application/json`), and in staging/production (cookie transport) an allow-listed `Origin` header: this endpoint sets the refresh and device cookies, so a cross-site form must not be able to call it (login CSRF, 2026-09-27).
**Request:** `{ "email": "…", "password": "…", "device_id": "web-chrome", "device_name": "Chrome on Mac", "trust_token": "…" }` — `device_id` is a client-chosen stable device identifier (required); `device_name` optional; `trust_token` development only (staging/production read the `microworld_customer_device` cookie).
**Response:** on a trusted device of an account not set to always ask: `{ "access": "<jwt>", "refresh": "<opaque, development only>", "customer": { …Profile (§2.1)… } }`, message "Logged in." Otherwise 401 `CUSTOMERS_OTP_REQUIRED` with `error.details = { challenge_id, expires_at }`.
**Validation rules:** email lowercased; all credential failures return the same generic message (no enumeration).
**Error codes:** `CUSTOMERS_CREDENTIALS_INVALID` (401 — unknown email or wrong password, indistinguishable); `CUSTOMERS_OTP_REQUIRED` (401); `CUSTOMERS_OTP_RATE_LIMITED` (429 — 5 codes already sent this hour, new ones and resends together); `CUSTOMERS_ACCOUNT_LOCKED` (429 — lockout window active, for an address with or without an account; `error.details.locked_until` is when it ends, ISO 8601 UTC); `CUSTOMERS_ACCOUNT_BLOCKED` (401 — staff-blocked account, correct password); `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403 — staging/production, `Origin` missing or not allowed; checked first); `CUSTOMERS_SESSION_CONFLICT` (409 — another sign-in on the same device collided twice; retry); `UNSUPPORTED_MEDIA_TYPE` (415 — not a JSON body); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:**
- **Lockout:** 5 consecutive password failures → 15-minute lockout (`lockout_until`); 10 wrong codes in an hour (§1.5) set the same lockout. During the window even the correct password returns `CUSTOMERS_ACCOUNT_LOCKED` with `details: { "locked_until": "2026-09-27T05:30:00Z" }` (`exceptions.AccountLockedError`; the same on §1.5). The lock is checked before the password. There is no `Retry-After` header — it is a lock, not a rate limit.
- **An email with no account is refused exactly like a real one** (`services._fail_unknown_login`, since 2026-09-27): one `check_password` against a hash computed once per process (`_dummy_password_hash`), then the failure is counted in the cache under a keyed hash of the normalized address (`salted_hmac`, never the address itself; each failure remembered 24 hours, `UNKNOWN_LOGIN_FAILURE_TTL`), and the 5th in a row locks it for the same 15 minutes with the same `CUSTOMERS_ACCOUNT_LOCKED` body. Status, body and order of checks are the same for both, so a lockout does not prove the account exists (`SECURITY.md` §2). A deleted account's email is scrambled, so its old address reads as unknown.
- The block check runs after the password check and **before** any code is sent.
- Trust = a `TrustedDevice` row matching the customer, the `device_id` **and** the SHA-256 of the presented secret, unexpired (`selectors.get_trusted_device_by_secret_hash`, the hash made by `core.security.hash_opaque_token`). The id alone never counts.
- Untrusted → `services.open_challenge` (commits in its own transaction; the raise follows) creates an `EmailChallenge` bound to the `device_id` and queues `customer.code`. The failure counter and `last_login_at` are **not** reset here.
- Trusted → `_complete_login`: resets the counters, stamps `last_login_at`, issues a session (same-device replacement, LRU eviction), logs `login`, and bumps the device's `last_seen_at`. A session committed meanwhile on the same device (a concurrent sign-in) makes the insert collide with the per-device constraint; `issue_customer_session` replaces it and inserts once more in a savepoint, and a second collision is `CUSTOMERS_SESSION_CONFLICT` (a 500 until 2026-09-27).

### 1.3 Refresh — `POST /api/v1/customers/refresh/`

**Policy key(s):** `customers.session.refresh` (risk: high)
**Access:** **public** (no auth — the refresh token is the credential). Throttle scope `customer_refresh` — 60/minute/IP.
**Request:** `{ "refresh": "<opaque token>" }` in development; an empty body plus the cookie in staging/production, where an allow-listed `Origin` header is also required.
**Response:** `{ "access": "<new jwt>", "refresh": "<new opaque token, development only>" }` — the old refresh token is dead the moment this returns. A rejected refresh clears the cookie.
**Error codes:** `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403 — staging/production, `Origin` missing or not allowed); `CUSTOMERS_REFRESH_INVALID` (401 — no token, unknown token, the session passed its idle/absolute expiry, its `auth_time` precedes a password change, or it already ended other than by rotation: signed out, evicted, expired); `CUSTOMERS_REFRESH_REUSED` (401 — a token retired by rotation was presented again; the whole session family is now revoked); `CUSTOMERS_SESSION_CONFLICT` (409 — as §1.2, rare); `CUSTOMERS_ACCOUNT_BLOCKED` (401 — account blocked since the session was issued; session revoked); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** rotation + family revocation per the token model above. The new session inherits `device_id`, `device_name`, and `family_id` from the old one.
**Query access pattern:** `selectors.get_active_session_by_refresh_hash_for_update` — row-locked (`select_for_update(of=("self",))`) inside the transaction so concurrent refreshes with one token serialize instead of violating the per-device active-session constraint.
**AI debugging notes:** reuse detection consults `get_session_by_refresh_hash` (active **or** revoked) after the active lookup misses — a hit revoked with reason `rotated` means rotation reuse (the family is revoked via `selectors.get_active_family_sessions`, riding `idx_csession_family`); any other hit, or a miss, is simply invalid. An expired session is revoked with reason `expired` (it was `rotated` until 2026-09-27, which made a second presentation look like reuse).

### 1.4 Logout — `POST /api/v1/customers/logout/`

**Policy key(s):** `customers.session.logout` (risk: low)
**Access:** customer (Bearer customer token).
**Request:** no body.
**Response:** `{ "success": true, "message": "Logged out." }`
**Error codes:** none beyond the global auth failures — logout of an already-gone session still returns success (idempotent).
**Business rules:** revokes the **calling** session server-side (the `csid` claim), reason `logout`. Other devices' sessions are untouched. The paired refresh token dies with the session and the cookie is cleared. In staging/production an allow-listed `Origin` is required (`CUSTOMERS_ORIGIN_NOT_ALLOWED`, 403).

### 1.5 Confirm login code — `POST /api/v1/customers/login/verify/`

**Policy key(s):** `customers.session.verify_code` (risk: high)
**Access:** **public**. Throttle scope `customer_code` — 20/minute/IP. JSON body only and, with cookie transport, an allow-listed `Origin` — as §1.2, since it sets the same cookies.
**Request:** `{ "challenge_id": "<uuid>", "code": "123456", "device_id": "web-chrome", "trust_device": true }`
**Response:** as §1.2 success, plus `trust_token` (development) or the device cookie (staging/production) when `trust_device` is true.
**Error codes:** `CUSTOMERS_OTP_INVALID` (400); `CUSTOMERS_CHALLENGE_INVALID` (400 — unknown, expired, used, 5 wrong tries, another device's, or account blocked/deleted); `CUSTOMERS_ACCOUNT_LOCKED` (429); `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403); `CUSTOMERS_SESSION_CONFLICT` (409); `UNSUPPORTED_MEDIA_TYPE` (415); `VALIDATION_ERROR` (400).
**Business rules:** `services._check_code` locks the challenge (`select_for_update(of=("self",))`), compares the HMAC-SHA256 (`salted_hmac`, keyed from `SECRET_KEY`) in constant time, and consumes it. A miss increments `attempts` and the customer's `otp_failures` window (committed before the raise); 10 in an hour set `lockout_until`. Success marks the email verified when the code went to it, then `_complete_login`; `trust_device` upserts a `TrustedDevice` (secret hashed, 90 days).

### 1.6 Resend login code — `POST /api/v1/customers/login/resend/`

**Policy key(s):** `customers.session.resend_code` (risk: low)
**Access:** **public**. Throttle scope `customer_code`.
**Request:** `{ "challenge_id": "<uuid>", "device_id": "web-chrome" }`
**Response:** 202, message-only.
**Error codes:** `CUSTOMERS_CHALLENGE_INVALID` (400); `CUSTOMERS_OTP_RATE_LIMITED` (429 — this code was already resent 3 times, or 5 codes were already sent this hour); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** queues another `customer.code` for the same challenge; the worker mints a new code (the old one stops matching). `attempts` and `expires_at` are unchanged. A challenge is resent at most `MAX_RESENDS_PER_CHALLENGE` (3) times, and each resend spends one of the account's `CHALLENGES_PER_HOUR` (5) codes, the same budget §1.2, §11.4 and §11.5 draw on (since 2026-09-27; before, resends were capped only by the per-IP throttle). Counted in the cache with atomic `add` slots (per challenge for the challenge's lifetime; per customer for an hour). The challenge is checked first, so a dead one still answers `CUSTOMERS_CHALLENGE_INVALID`. The notifications per-recipient cap (5 security emails an hour) also applies.

---

## 2. Profile & Consents (customer)

### 2.1 My profile — `GET /api/v1/customers/me/`

**Policy key(s):** `customers.customer.me` (risk: low)
**Access:** customer.
**Response:** `data` = Profile: `id`, `email`, `email_verified` (derived: `email_verified_at` set), `pending_email`, `always_require_otp`, `name`, `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel`, `created_at` — `DATA_CONTRACT.md §1` (the hash, lockout internals, and block fields never serialize on this surface).
**Error codes:** none beyond the global auth failures.

### 2.2 Update my profile — `PATCH /api/v1/customers/me/`

**Policy key(s):** `customers.customer.update_me` (risk: medium)
**Request:** partial — any of `name`, `phone`, `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel`. `email` is read-only (no change flow without a verification channel).
**Response:** the updated Profile (§2.1).
**Validation rules:** `name`/`phone` normalized; `gender`/`preferred_channel` must be valid choices.
**Error codes:** `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** **every consent change is logged** — if `newsletter_opt_in`, `marketing_opt_in`, or `preferred_channel` actually changes value, one `consent_changed` activity event records `{field: {from, to}}` for each changed field (provable opt-in, `SECURITY.md` §5). Unchanged submissions log nothing. Only the submitted fields are written (`save(update_fields=…)`): a block, reset or email change landing while the request is in flight is never overwritten with the request's stale copy (it was, until 2026-09-27).

### 2.3 Change my password — `POST /api/v1/customers/me/password/`

**Policy key(s):** `customers.customer.change_password` (risk: high)
**Access:** customer. Throttle scope `customer_password_check` — 10/hour per customer, shared with §11.2 and the §11.5 request (every request counts, right password or wrong): a stolen access token is not an unlimited password-guessing oracle.
**Request:** `{ "current_password": "…", "new_password": "…" }`
**Response:** `{ "success": true, "message": "Password changed. Please log in again." }`
**Validation rules:** `new_password` through the same Django validators as registration.
**Error codes:** `CUSTOMERS_PASSWORD_INCORRECT` (400 — `current_password` wrong); `CUSTOMERS_PASSWORD_WEAK` (400); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429); global auth failures.
**Business rules:** on success, **every session is revoked** (reason `password_change`), including the calling one — the message means it. `password_changed_at` is stamped; the authenticator additionally rejects any session created before it (belt-and-braces, `SECURITY.md` §3). The client must log in again on every device. Trusted devices are forgotten, links and codes die (`_after_credential_event`), a `password_changed` notice goes to a verified address, and the refresh cookie is cleared.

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
**Business rules:** the customer's **first** address becomes both defaults regardless of the flags sent. On later creates, sending `is_default_shipping: true` (or billing) atomically clears the flag from the previous holder — at most one of each per customer (partial unique constraints). The limit and first-address checks run under the customer's row lock (`selectors.lock_customer_for_update`), so two creates at once cannot both pass the limit or both claim the defaults (the second was a 500 until 2026-09-27).

### 3.3 Update — `PATCH /api/v1/customers/me/addresses/<pk>/`

**Policy key(s):** `customers.address.update` (risk: low)
**Request:** partial — any §3.2 field.
**Response:** the updated Address row.
**Error codes:** `NOT_FOUND` (404 — unknown id **or another customer's address**); `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** setting a default flag `true` moves it from the previous holder atomically, under the customer's row lock (as §3.2). Setting a flag `false` on the current default simply clears it — nothing is auto-promoted; the customer picks a new default (`DATA_CONTRACT.md §3`).

### 3.4 Delete — `DELETE /api/v1/customers/me/addresses/<pk>/`

**Policy key(s):** `customers.address.delete` (risk: medium)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:** `NOT_FOUND` (404); global auth failures.
**Business rules:** hard delete — safe because orders snapshot the chosen address at placement and never hold a reference (`DATA_CONTRACT.md §3`). Deleting a default promotes nothing automatically.

---

## 4. Wishlist (customer)

### 4.1 List — `GET /api/v1/customers/me/wishlist/`

**Policy key(s):** `customers.wishlist_item.list` (risk: low)
**Request:** optional `?product=<uuid>` — only the entries for that product (the product page's heart).
**Response:** unpaginated `data` = WishlistItem rows, newest first: `{ "id", "product": { …inventory ProductCard… }, "variant", "created_at" }` — `variant` is the saved variant's id, or null for a product-level entry (then the card's `default_variant` is the one to add to the cart) — the embedded `product` is inventory's public **ProductCard** shape (`inventory/docs/INTEGRATION.md` §4): `id`, `name`, `slug`, `brand_name`, `category_slug`, `short_description`, `is_featured`, `price`, `compare_at_price`, `availability`, `primary_image`.
**Error codes:** `VALIDATION_ERROR` (400 — `product` is not a UUID); global auth failures.
**Business rules:** only items whose product the storefront still shows are listed — published, under an active brand, an active category and an active department (`inventory.selectors.publicly_visible_q`). Other items are hidden, not deleted, and reappear if the product returns.
**Query access pattern:** `selectors.get_wishlist` — filtered by `inventory.selectors.publicly_visible_q("product__")`, `select_related` product/brand/category, `prefetch_related` images + variants so the card serializes without N+1.

### 4.2 Add — `POST /api/v1/customers/me/wishlist/`

**Policy key(s):** `customers.wishlist_item.create` (risk: low)
**Request:** `{ "product": "<product uuid>", "variant": "<variant uuid>" }` — `variant` optional: save one variant of the product so it can go straight to the cart.
**Response:** 201, the created WishlistItem row (§4.1 shape).
**Error codes:** `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE` (400 — the product exists but the storefront does not show it: not published, or under an inactive brand, category or department); `CUSTOMERS_WISHLIST_VARIANT_INVALID` (400 — the variant is not an active variant of that product); `CUSTOMERS_WISHLIST_DUPLICATE` (400 — that product, or that variant, is already on the wishlist, including when two identical saves arrive at once: the unique constraint settles the race and the loser gets this code, not a 500); `VALIDATION_ERROR` (400 — `product` missing, `product` or `variant` not a UUID, or a body that is not a JSON object); `NOT_FOUND` (404 — no such product or variant); global auth failures.
**Business rules:** one entry per product and one per saved variant — the product-level entry and each variant entry are separate (partial unique constraints `uniq_wishlist_product` / `uniq_wishlist_variant`). Only products the storefront shows can be added (`inventory.selectors.is_product_publicly_visible` — `status` alone until 2026-09-27); a product archived later (or whose brand or category is deactivated) stays on the wishlist but drops out of §4.1 until it is back on the storefront. Logs a `wishlist_added` activity event.

### 4.3 Remove — `DELETE /api/v1/customers/me/wishlist/<pk>/`

**Policy key(s):** `customers.wishlist_item.delete` (risk: low)
**Response:** `{ "success": true, "message": "Removed." }` — `<pk>` is the **wishlist item** id, not the product id.
**Error codes:** `NOT_FOUND` (404); global auth failures.
**Business rules:** hard delete; logs a `wishlist_removed` activity event.

---

## 5. My Reviews (customer)

### 5.1 List my reviews — `GET /api/v1/customers/me/reviews/`

**Policy key(s):** `customers.review.list_own` (risk: low)
**Request:** optional `?product=<uuid>` — only the caller's review of that product (the product page's "your review" box).
**Response:** unpaginated `data` = ReviewOwn rows, newest first: `id`, `product`, `product_name`, `product_slug`, `rating`, `title`, `body`, `status`, `is_edited`, `moderation_note`, `created_at`, `updated_at` — `DATA_CONTRACT.md §5`. Unlike the public shape (§7.1), the owner **does** see `status` and `moderation_note` (how a rejection's reason reaches the customer); moderator identity and timestamps stay internal.
**Error codes:** `VALIDATION_ERROR` (400 — `product` is not a UUID); global auth failures.

### 5.2 Submit — `POST /api/v1/customers/me/reviews/`

**Policy key(s):** `customers.review.create` (risk: medium)
**Request:** `{ "product": "<product uuid>", "rating": 5, "title": "Great battery", "body": "Two days per charge." }` — `title` optional, `body` required.
**Response:** 201, the created ReviewOwn row (§5.1) with `status: "pending"`.
**Validation rules:** `product` a UUID (required); `rating` 1–5 (serializer validators + DB check constraint); `title` ≤ 100, `body` ≤ 2000, both normalized; plain text only. The whole body is validated before the product is looked up (`ReviewSubmitSerializer`), so a body that is not a JSON object is a `VALIDATION_ERROR` (a 500 until 2026-09-27).
**Error codes:** `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE` (400 — the storefront does not show the product: not published, or under an inactive brand, category or department); `CUSTOMERS_REVIEW_DUPLICATE` (400 — this customer already reviewed this product, including a second identical submission racing the first; edit that review instead); `VALIDATION_ERROR` (400); `NOT_FOUND` (404 — no such product); global auth failures.
**Business rules:** one review per `(customer, product)` — a `rejected` review still occupies the slot (delete it to re-review). Every submission enters the moderation queue as `pending`; nothing is public until a moderator approves (§9.2). Logs a `review_submitted` activity event.

### 5.3 Edit — `PATCH /api/v1/customers/me/reviews/<pk>/`

**Policy key(s):** `customers.review.update` (risk: low)
**Request:** partial — `rating`, `title`, `body`.
**Response:** the updated ReviewOwn row (§5.1).
**Error codes:** `NOT_FOUND` (404); `VALIDATION_ERROR` (400); global auth failures.
**Business rules:** **editing resets moderation** — the review returns to `pending` (leaving the storefront if it was `published`), `is_edited` becomes true, `edited_at` is stamped, and the prior moderation verdict (`moderated_by`, `moderated_at`, `moderation_note`) is cleared. The changed text must be re-approved. This applies to any edit, including a rejected review being reworked. `services.refresh_rating_copy` then rewrites inventory's rating copy on the product (`Product.rating_average`/`rating_count`, the figures product cards show) in the same transaction.

### 5.4 Delete — `DELETE /api/v1/customers/me/reviews/<pk>/`

**Policy key(s):** `customers.review.delete` (risk: low)
**Response:** `{ "success": true, "message": "Deleted." }`
**Error codes:** `NOT_FOUND` (404); global auth failures.
**Business rules:** hard delete — frees the one-review-per-product slot and removes the review from the storefront and its rating aggregate immediately. `services.refresh_rating_copy` then rewrites inventory's rating copy on the product (`Product.rating_average`/`rating_count`, the figures product cards show) in the same transaction.

---

## 6. Activity (customer)

### 6.1 Track — `POST /api/v1/customers/me/activity/`

**Policy key(s):** `customers.activity_event.track` (risk: low)
**Access:** customer. Throttle scope `customer_activity` — 120/minute per customer (page views are bursty).
**Request:** `{ "event_type": "product_viewed", "product": "<uuid>" }` or `{ "event_type": "product_searched", "search_query": "gaming laptop" }`.
**Response:** 201, `{ "success": true, "message": "Recorded." }` — no body payload; fire-and-forget from the client's perspective.
**Validation rules:** `event_type` restricted to the two **client-reportable** events (`product_viewed`, `product_searched`) — every other `ActivityEventType` value is written server-side by the action that causes it and is rejected here. `product` required for `product_viewed`; `search_query` (≤ 200, normalized) required for `product_searched`.
**Error codes:** `VALIDATION_ERROR` (400 — wrong/missing fields for the event type); `NOT_FOUND` (404 — `product` given but no such product, or one the storefront does not show: `selectors.get_storefront_product`); `RATE_LIMIT_EXCEEDED` (429); global auth failures.
**Business rules:** append-only — no update or delete endpoint exists; retention is enforced by `python manage.py prune_activity_events` (12-month default, `DATA_CONTRACT.md §6`). Logged-in activity only; there is no anonymous tracking.

### 6.2 Recently viewed — `GET /api/v1/customers/me/recently-viewed/`

**Policy key(s):** `customers.activity_event.recently_viewed` (risk: low)
**Response:** unpaginated `data` = up to 20 rows, newest first: `{ "product": { …inventory ProductCard… }, "created_at" }` — `created_at` is the **most recent** view of that product; each product appears once.
**Error codes:** none beyond the global auth failures.
**Business rules:** the one slice of the activity log the customer themself can read (the concept's "recently viewed" answer) — the full timeline is admin-only (§8.5). Only products the storefront still shows are listed: published, under an active brand, an active category and an active department (`inventory.selectors.publicly_visible_q`). A product archived or hidden after the view drops out.
**Query access pattern:** `selectors.get_recently_viewed` — reads the customer's `product_viewed` events off the `idx_activity_recent_viewed` index (over-fetching 3× the limit, deduplicating by product in Python, stopping at 20).

---

## 7. Product Reviews (public)

### 7.1 List published reviews — `GET /api/v1/customers/public/reviews/?product=<uuid>`

**Policy key(s):** `customers.review.list_public` (risk: low)
**Access:** **public** (no auth; the view declares no authentication class, so a sent Bearer token is ignored, never refused). Throttle scope `storefront_read` — 120/minute/IP (shared with inventory's storefront: this list renders inside the product detail page). A 200 carries `Cache-Control: public, max-age=60` (`core.responses.PublicCacheMixin`); a newly published review can take up to a minute to show through a cache.
**Request:** `?product=<uuid>` **required**; optional `?ordering=` (`newest` default, `highest`, `lowest` — rating first, newest breaking ties) and `?rating=` (1–5, one star rating only); standard `?page=`/`?page_size=`.
**Response:** **paginated** `data` = ReviewPublic rows: `{ "id", "reviewer", "rating", "title", "body", "is_edited", "is_verified_purchase", "created_at" }` — `is_verified_purchase` is true when the reviewer holds an order in status `delivered` containing the product (asked of the orders module through the checker it registers, `services.register_purchase_checker`; one query per page) — `reviewer` is the customer's display **name only**; no customer id, email, or moderation internals ever appear (`SECURITY.md` §5). `meta` additionally carries the derived rating aggregate:
```json
"meta": { "count": 12, "page": 1, "page_size": 20, "next": null, "previous": null, "rating": { "average": 4.6, "count": 12, "breakdown": { "5": 9, "4": 2, "3": 1, "2": 0, "1": 0 } } }
```
`rating.average` is rounded to 1 decimal with halves rounding up (`inventory.serializers.display_rating`, the same rule as the product card's `rating_average`), `null` when there are no published reviews; `rating.count` counts **published** reviews (equals `meta.count` without `?rating=` — both cover published only); `rating.breakdown` counts them per star rating, every key present. The `meta.rating` summary never narrows with `?rating=`.
**Error codes:** `VALIDATION_ERROR` (400 — `product` missing or not a UUID, an unknown `ordering`, or `rating` outside 1–5); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** `published` reviews of a product whose own status is `published` — pending and rejected reviews, and every review of a product no longer published, are invisible here (the aggregate follows the same filter). An unknown product UUID returns an empty page with `rating: { "average": null, "count": 0 }`, not a 404 (no product-existence probing through this app). The aggregate is **derived at read time** from the reviews (`selectors.get_rating_aggregate`); the copy on the product that cards show is kept equal to it (`DATA_CONTRACT.md §5`).
**Query access pattern:** `selectors.get_published_reviews_for_product` — `(product, status)` filter riding `idx_review_product_status`, customer `select_related` for the reviewer name; `selectors.get_rating_meta` — one `GROUP BY rating` (the breakdown), from which the count and the exact average (rounded half up to two places, as the stored copy is) are computed; `services.verified_buyer_ids` — one query into orders for the page's reviewers (`orders.selectors.customers_with_delivered_product`).

---

## 8. Admin Oversight (staff)

All §8 endpoints require a **staff** Bearer token (`is_staff` — interim §9 gate). A customer token is rejected here (`Customer.is_staff` is hardwired `False`); a staff token is rejected on §2–§6 (wrong `token_kind`). Auth failures: `AUTHENTICATION_REQUIRED` (401), `PERMISSION_DENIED` (403).

### 8.1 List customers — `GET /api/v1/customers/admin/`

**Policy key(s):** `customers.customer.list` (risk: medium)
**Access:** staff. **Paginated.**
**Request:** `?q=<term>` — case-insensitive substring over `name` (trigram-backed), `email`, or `phone`; `?status=active` (only unblocked) | `?status=blocked` (only accounts staff blocked — a deleted account is inactive too but is not listed here, since 2026-09-27) — omitted means all; any other value is `VALIDATION_ERROR` with `details.status`.
**Response:** paginated `data` = CustomerAdminList rows: `id`, `email`, `email_verified`, `name`, `phone`, `is_active`, `deleted_at`, `last_login_at`, `created_at`. A deleted account appears anonymized (`Former customer`, `deleted-<hex>@invalid`).
**Error codes:** `VALIDATION_ERROR` (400 — bad `?status=`); auth codes.
**Query access pattern:** `selectors.search_customers(q, status=)` — `icontains` OR across name/email/phone, and the status filter; each leg rides its trigram GIN index (`idx_customer_name_trgm`, `idx_customer_email_trgm`, `idx_customer_phone_trgm`; §39.6).

### 8.2 View customer — `GET /api/v1/customers/admin/<pk>/`

**Policy key(s):** `customers.customer.read` (risk: medium)
**Response:** `data` = CustomerAdminDetail: every §8.1 field plus `gender`, `date_of_birth`, `newsletter_opt_in`, `marketing_opt_in`, `preferred_channel`, `blocked_reason`, and the full `addresses` array (§3.1 shape, read-only). Never the password hash or lockout internals.
**Error codes:** `NOT_FOUND` (404); auth codes.

### 8.3 Block — `POST /api/v1/customers/admin/<pk>/block/`

**Policy key(s):** `customers.customer.block` (risk: high)
**Request:** `{ "reason": "Chargeback fraud" }` — `reason` required, ≤ 255, normalized.
**Response:** the CustomerAdminDetail (§8.2) with `is_active: false` and the `blocked_reason`.
**Error codes:** `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED` (400); `CUSTOMERS_CUSTOMER_DELETED` (409); `VALIDATION_ERROR` (400 — missing reason); `NOT_FOUND` (404); auth codes.
**Business rules:** sets `is_active=false`, stores the reason, and **revokes every active session** (reason `blocked`) — in-flight access tokens die within the request-time session check. Login and refresh thereafter return `CUSTOMERS_ACCOUNT_BLOCKED`. Links, codes and trusted devices are wiped (`_after_credential_event`). Emits a `customer_blocked` central audit event with the reason.

### 8.4 Restore — `POST /api/v1/customers/admin/<pk>/restore/`

**Policy key(s):** `customers.customer.restore` (risk: high)
**Request:** `{ "reason": "Dispute resolved" }` — optional; ≤ 255, normalized (the block reason's rules, `RestoreSerializer`).
**Response:** the CustomerAdminDetail (§8.2) with `is_active: true`.
**Error codes:** `CUSTOMERS_CUSTOMER_NOT_BLOCKED` (400); `CUSTOMERS_CUSTOMER_DELETED` (409); `VALIDATION_ERROR` (400 — reason too long, or a body that is not a JSON object; a 500 until 2026-09-27); `NOT_FOUND` (404); auth codes.
**Business rules:** reverses the block, clears `blocked_reason` **and the lockout state** (`failed_login_count`, `lockout_until`) so the customer can log in immediately. Sessions are not resurrected — the customer logs in fresh. Emits a `customer_restored` audit event.

### 8.5 Activity timeline — `GET /api/v1/customers/admin/<pk>/activity/`

**Policy key(s):** `customers.activity_event.list` (risk: medium)
**Access:** staff. **Paginated.**
**Response:** paginated `data` = ActivityEventAdmin rows, newest first: `id`, `event_type`, `product`, `product_name` (null when the event has no product or the product was deleted), `search_query`, `metadata`, `created_at` — `DATA_CONTRACT.md §6`.
**Error codes:** `NOT_FOUND` (404 — unknown customer); auth codes.
**Business rules:** the full behavioural timeline (views, searches, wishlist, reviews, consent changes, logins) — admin-only; the customer sees only their recently-viewed slice (§6.2). This is behavioural data, not the staff audit log (`SECURITY.md` §5).
**Query access pattern:** `selectors.get_activity_for_customer` — the customer's rows off `idx_activity_customer_time`, product `select_related`.

### 8.6 Wishlist — `GET /api/v1/customers/admin/<pk>/wishlist/`

**Policy key(s):** `customers.wishlist_item.list_admin` (risk: low). **Access:** staff.
**Response:** unpaginated list of WishlistItem (§4.1 shape). **Error codes:** `NOT_FOUND` (404); auth codes.
**Query access pattern:** `selectors.get_wishlist(include_hidden=True)` — the same prefetch as the customer's own list (no N+1), but staff see every item, including products no longer on the storefront.

---

## 9. Review Moderation (staff)

### 9.1 Moderation queue — `GET /api/v1/customers/admin/reviews/`

**Policy key(s):** `customers.review.moderation_queue` (risk: low)
**Access:** staff. **Paginated.**
**Request:**
- `?status=pending|published|rejected|all`, default `pending`. `all` means every status, which a customer record's review list needs.
- `?customer=<uuid>` narrows to one customer's reviews.
- Invalid values are rejected.
**Response:** paginated `data` = ReviewModeration rows, **oldest first** (a queue): `id`, `customer_email`, `customer_name`, `product`, `product_name`, `rating`, `title`, `body`, `status`, `is_edited`, `edited_at`, `moderation_note`, `created_at`, `updated_at`.
- `updated_at` is the review's version: send it back unchanged as §9.2's `expected_updated_at`.
- `edited_at` is when the customer last edited the review. Null if never edited, and for edits made before 2026-09-26 that were moderated since.
- Queue order stays `created_at`, so an edited review keeps its original place. Use `edited_at` to flag it.
**Error codes:** `VALIDATION_ERROR` (400 — bad `status` or `customer`); auth codes.
**Query access pattern:** `selectors.get_moderation_queue(status, customer_id=)` — the status filter rides `idx_review_status_time`, and the customer filter the `customer` FK index; customer + product `select_related`.

### 9.2 Moderate — `POST /api/v1/customers/admin/reviews/<pk>/moderate/`

**Policy key(s):** `customers.review.moderate` (risk: medium)
**Request:** `{ "approve": true, "note": "", "expected_updated_at": "2026-09-27T10:15:02.123456Z" }` — `approve` required; `note` optional (≤ 255, normalized), returned to the customer via §5.1 on rejection; `expected_updated_at` **required** (since 2026-09-27) — the row's `updated_at` exactly as §9.1 returned it, i.e. the version the moderator read.
**Response:** the ReviewModeration row (§9.1) with the new `status`.
**Error codes:** `CUSTOMERS_REVIEW_STATUS_INVALID` (400 — only a `pending` review can be moderated); `CUSTOMERS_REVIEW_CHANGED` (409 — the review changed after it was read, typically the customer edited it: reload it from §9.1 and decide again); `VALIDATION_ERROR` (400 — including a missing `expected_updated_at`); `NOT_FOUND` (404); auth codes.
**Business rules:** `approve: true` → `published` (appears on the storefront list and in the rating aggregate immediately); `approve: false` → `rejected` (invisible publicly; still occupies the customer's one-review-per-product slot). Stamps `moderated_by`/`moderated_at`. The review row is locked (`selectors.lock_review_for_update`) and its status and `updated_at` compared under the lock, so a customer's edit (§5.3 puts the review back to `pending` with new text) can never be approved by a moderator who read the old text — it was, until 2026-09-27. A published or rejected review re-enters the queue only if the customer edits it (§5.3). Emits a `review_moderated` audit event carrying the decision. `services.refresh_rating_copy` then rewrites inventory's rating copy on the product (`Product.rating_average`/`rating_count`, the figures product cards show) in the same transaction.

---

## 10. Emailed links and recovery (public)

All links are minted by `email_handlers.py` at send time; only SHA-256 hashes live in `CustomerToken`. Links point at `STOREFRONT_BASE_URL` (`/verify-email#token=`, `/reset-password#token=`, `/revert-email#token=`). Tokens are read under `select_for_update(of=("self",))` and consumed by `UPDATE … WHERE used_at IS NULL`.

### 10.1 Verify email — `POST /api/v1/customers/verify-email/`

**Policy key(s):** `customers.customer.verify_email` (risk: medium). **Access:** public; throttle `customer_token_confirm`.
**Request:** `{ "token": "…" }`. **Response:** 200 message-only.
**Error codes:** `CUSTOMERS_TOKEN_INVALID` (400); `CUSTOMERS_EMAIL_TAKEN` (409 — the pending address was taken meanwhile; the token is not consumed).
**Business rules:** valid while unused, within 24 h, its epoch equals `password_changed_at`, and its `target_email` is the `pending_email` (or the still-unverified `email`). A pending address replaces `email`; that is a credential event (`_after_credential_event`: other links and codes, trusted devices) and a `email_changed` notice goes to the new address.

### 10.2 Request a reset — `POST /api/v1/customers/password/reset/`

**Policy key(s):** `customers.customer.reset_password_request` (risk: medium). **Access:** public; throttles `customer_password_reset_ip` 20/hour/IP and `customer_password_reset_email` 5/hour per submitted email (applied before any lookup; a body that is not a JSON object, or an `email` that is not text, is not keyed and gets the serializer's `VALIDATION_ERROR`).
**Request:** `{ "email": "…" }`. **Response:** always **202**, message-only.
**Error codes:** `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** only `notifications.services.record_recovery_request(kind="customer.password_reset")`; the worker's resolver (`resolve_password_reset_request`) queues `customer.password_reset` for an active, undeleted account with that current email — never a `pending_email`.

### 10.3 Confirm a reset — `POST /api/v1/customers/password/reset/confirm/`

**Policy key(s):** `customers.customer.reset_password_confirm` (risk: high). **Access:** public; throttle `customer_token_confirm`.
**Request:** `{ "token": "…", "new_password": "…" }`. **Response:** 200 message-only; clears the refresh cookie.
**Error codes:** `CUSTOMERS_TOKEN_INVALID` (400); `CUSTOMERS_PASSWORD_WEAK` (400 — raised before the token is consumed).
**Business rules:** one transaction: password, `password_changed_at`, counters and lockout cleared, `email_verified_at` set if empty, `pending_email` cleared; if the email was unverified until now, addresses are deleted and consents set false (logged as `consent_changed`); every session revoked; `_after_credential_event`; `password_changed` notice.

### 10.4 Revert an email change — `POST /api/v1/customers/email/revert/`

**Policy key(s):** `customers.customer.revert_email` (risk: high). **Access:** public; throttle `customer_token_confirm`.
**Request:** `{ "token": "…" }`. **Response:** 200 message-only.
**Error codes:** `CUSTOMERS_TOKEN_INVALID` (400).
**Business rules:** a 7-day `EMAIL_REVERT` token (not epoch-bound, not replaced by newer ones). It survives every credential event **until the change is settled** — the new address has been verified **and** the password was changed after the email change (after the link was created); from then on it answers `CUSTOMERS_TOKEN_INVALID` (owner decision 2026-09-27, `services.email_change_settled`, `SECURITY.md` §7). A notice the worker would send only after that point carries no link and is not sent. Restores `email` (verified) unless another account now holds it, clears `pending_email`, sets an unusable password and stamps `password_changed_at`, clears the lockout, revokes every session (`email_change_reverted`), deletes every token, challenge and trusted device, and writes an `email_change_reverted` audit event. The owner recovers with §10.2.

## 11. Email, devices and account security (customer)

### 11.1 Resend verification — `POST /api/v1/customers/me/verify-email/resend/`

**Policy key(s):** `customers.customer.resend_verification` (risk: low). Throttle `customer_email_resend` 5/hour per customer.
**Response:** 202, `data = { email }`. **Error codes:** `CUSTOMERS_EMAIL_NOTHING_TO_VERIFY` (400).
**Business rules:** target is `pending_email`, else an unverified `email`.

### 11.2 Change email — `POST /api/v1/customers/me/email/`

**Policy key(s):** `customers.customer.change_email` (risk: high). Throttles `customer_password_check` 10/hour per customer (shared, §2.3) and `customer_email_change` 5/hour per customer (each request mails the new and the old address).
**Request:** `{ "new_email": "…", "current_password": "…" }`. **Response:** 202, Profile (§2.1).
**Error codes:** `CUSTOMERS_PASSWORD_INCORRECT` (400, `details.current_password`); `VALIDATION_ERROR` (400); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** never reveals whether the address is taken: `pending_email` is set either way, and at send time `render_verify_email` sends a `customer_email_in_use` notice (no link) instead of a link when another account holds it. Old unused verify tokens and queued verify mail are cancelled first. A verified current address gets `customer.email_change_notice` (revert link, §10.4 — valid 7 days or until the change is settled). The current address again clears `pending_email`.

### 11.3 Trusted devices — `GET /api/v1/customers/me/devices/`, `DELETE …/me/devices/<pk>/`

**Policy key(s):** `customers.trusted_device.list` (low), `customers.trusted_device.delete` (low).
**Response:** list of `{ id, device_id, device_name, last_seen_at, trusted_until, created_at }` (unexpired only) | 200 message-only.
**Error codes:** `NOT_FOUND` (404 — not the caller's).

### 11.6 Signed-in sessions — `GET /api/v1/customers/me/sessions/`, `DELETE …/me/sessions/<pk>/`, `POST …/me/sessions/revoke-others/`

**Policy key(s):** `customers.session.list` (low), `customers.session.sign_out` (medium), `customers.session.sign_out_others` (medium).
**Response:** list of `{ id, device_name, signed_in_at, last_used_at, is_current }` — the caller's live sessions (active and inside both lifetimes), most recently used first; `signed_in_at` is the login behind the session (`auth_time`, else the row's creation), `is_current` marks the session making the request (the token's `csid`) | 200 `"Signed out."` | 200 `{ "revoked": <n> }`, `"Signed out everywhere else."`.
**Error codes:** `NOT_FOUND` (404 — no live session with that id belongs to the caller).
**Business rules:** a session row is replaced on every refresh (same family), so `id` changes over time — re-read the list rather than caching ids. Signing out revokes the row with reason `logout`; that device's next call gets 401 `session_revoked`. Signing out the current session also clears the refresh cookie. Sign-out-others keeps only the caller's session. At most 5 sessions exist (`CUSTOMER_MAX_ACTIVE_DEVICES`). Trusted devices (§11.3) are separate: signing a session out does not forget the device.

### 11.4 Always ask for a code — `POST /api/v1/customers/me/security/otp/`, `…/confirm/`

**Policy key(s):** `customers.customer.request_otp_setting` (medium), `customers.customer.confirm_otp_setting` (medium; throttle `customer_code`).
**Request:** `{ "enabled": true }`; then `{ "challenge_id", "code" }`.
**Response:** 202 `{ challenge_id, expires_at }` (or 200 Profile "Nothing to change." when already set); confirm → Profile.
**Error codes:** `CUSTOMERS_OTP_RATE_LIMITED` (429); `CUSTOMERS_OTP_INVALID`, `CUSTOMERS_CHALLENGE_INVALID` (400); `CUSTOMERS_ACCOUNT_LOCKED` (429).
**Business rules:** the target value rides in `EmailChallenge.payload`; confirm applies it, verifies the email the code went to, and sends an `otp_setting_changed` notice.

### 11.5 Delete my account — `POST /api/v1/customers/me/delete/`, `…/confirm/`

**Policy key(s):** `customers.customer.request_deletion` (critical; throttle `customer_password_check` 10/hour per customer, shared with §2.3), `customers.customer.confirm_deletion` (critical; throttle `customer_code`).
**Request:** `{ "password": "…" }`; then `{ "challenge_id", "code" }`.
**Response:** 202 `{ challenge_id, expires_at }`; confirm → 200 message-only (refresh cookie cleared).
**Error codes:** `CUSTOMERS_PASSWORD_INCORRECT` (400); `CUSTOMERS_DELETION_BLOCKED` (409, `details.order_numbers`); `RATE_LIMIT_EXCEEDED` (429 — request); code errors as §11.4.
**Business rules:** blockers come from guards registered with `services.register_deletion_guard` — the orders module registers `orders.selectors.open_order_numbers_for_customer` (non-terminal orders; delivered with a non-zero balance; cancelled/returned still holding money). Checked at request and again at confirm, where the guards run after `selectors.lock_customer_for_update` has locked the customer row, inside the anonymizing transaction: a checkout holding the same lock (`INTEGRATION.md` §2) cannot slip an order in between (it could, until 2026-09-27). `confirm_account_deletion` anonymizes in one transaction (email `deleted-<hex>@invalid`, name "Former customer", phone/birth date/consents cleared, unusable password, `is_active=False`, `deleted_at`), deletes addresses, wishlist, stock alerts, activity events, tokens, challenges and trusted devices, revokes sessions (`account_deleted`), cancels every queued email for the account, and writes an `account_deleted` audit event (actor `system`; there is no customer actor type). Orders and reviews are kept.

---

## 12. Back-in-stock alerts (customer)

### 12.1 My alerts — `GET /api/v1/customers/me/stock-alerts/`, `POST …/me/stock-alerts/`, `DELETE …/me/stock-alerts/<pk>/`

**Policy key(s):** `customers.stock_alert.list` (low), `customers.stock_alert.create` (low), `customers.stock_alert.delete` (low).
**Request:** create `{ "variant": "<variant uuid>" }` (required).
**Response:** list (newest first) | 201 one alert | 200 `"Removed."`. An alert: `{ "id", "variant", "product_name", "product_slug", "variant_suffix", "notified_at", "created_at" }` — `notified_at` null while pending (`DATA_CONTRACT.md §10`).
**Error codes:** `CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED` (**403** — the caller's email is not verified; the alert is an email); `CUSTOMERS_STOCK_ALERT_VARIANT_UNAVAILABLE` (400 — the variant is inactive or its product is not on the storefront); `CUSTOMERS_STOCK_ALERT_IN_STOCK` (400 — it can be bought now); `CUSTOMERS_STOCK_ALERT_DUPLICATE` (400 — a pending alert already exists); `VALIDATION_ERROR` (400 — `variant` missing or not a UUID, or a body that is not a JSON object; a 500 until 2026-09-27); `NOT_FOUND` (404 — unknown variant; an alert that is not the caller's); global auth failures.
**Business rules:** one **pending** alert per customer and variant (partial unique constraint); a notified alert may stay in the list and does not block asking again after the next sell-out. The `send_stock_alerts` job (every 30 minutes, `deploy.md` §13 (Scheduled jobs)) emails each pending alert whose variant is active, in stock and on a visible product, for an account that is active, not deleted and verified, then stamps `notified_at` — once, by the outbox idempotency key `stock_alert:<id>`. It never reserves stock. Blocked or unverified accounts' alerts stay pending. Account deletion deletes the alerts.
**Query access pattern:** `selectors.get_own_stock_alerts` — the caller's rows with variant and product `select_related`. The job reads `selectors.get_stock_alerts_ready` over the partial index `idx_stock_alert_pending` and locks each row before queueing.

## Error code reference

All `CUSTOMERS_*` codes are defined in `customers/constants.py` (`ErrorCode`). Domain errors map to HTTP status in `views._domain_error`: `AuthError` → 401 and `RuleError` → 400 by default, overridden per code by `_STATUS_BY_CODE` (429: `ACCOUNT_LOCKED`, `OTP_RATE_LIMITED`; 400: `PASSWORD_WEAK`, `PASSWORD_INCORRECT`; 409: `EMAIL_TAKEN`, `DELETION_BLOCKED`, `CUSTOMER_DELETED`, `REVIEW_CHANGED`, `SESSION_CONFLICT`; 403: `STOCK_ALERT_EMAIL_UNVERIFIED`). Generic codes come from `core/constants.py` via serializer validation and the global exception handler. See `SECURITY.md` §2 for the enumeration rationale behind the deliberately generic credential failures.

| Code | HTTP | Notes |
|---|---|---|
| `CUSTOMERS_EMAIL_TAKEN` | 409 | Verifying a pending address another account took meanwhile (§10.1). No longer returned by registration (since 2.0.0) |
| `CUSTOMERS_OTP_REQUIRED` | 401 | Login needs the emailed code; `details.challenge_id` |
| `CUSTOMERS_OTP_INVALID` | 400 | Wrong code |
| `CUSTOMERS_OTP_RATE_LIMITED` | 429 | 5 codes already sent this hour (new challenges and resends together), or this code already resent 3 times |
| `CUSTOMERS_CHALLENGE_INVALID` | 400 | Challenge unknown, expired, used, out of tries, or another device's |
| `CUSTOMERS_TOKEN_INVALID` | 400 | Emailed link unknown, used, expired or stale |
| `CUSTOMERS_EMAIL_NOTHING_TO_VERIFY` | 400 | Resend with nothing unverified |
| `CUSTOMERS_DELETION_BLOCKED` | 409 | Open orders or money owed; `details.order_numbers` |
| `CUSTOMERS_CUSTOMER_DELETED` | 409 | Block/restore on a deleted account |
| `CUSTOMERS_ORIGIN_NOT_ALLOWED` | 403 | Login, login/verify, refresh or logout from a missing or disallowed origin (staging/production) |
| `CUSTOMERS_CREDENTIALS_INVALID` | 401 | Unknown email or wrong password — deliberately indistinguishable |
| `CUSTOMERS_ACCOUNT_LOCKED` | 429 | Login during the 15-minute lockout window (5 failures) — for an address with no account too, identically |
| `CUSTOMERS_ACCOUNT_BLOCKED` | 401 | Login/refresh on a staff-blocked account |
| `CUSTOMERS_REFRESH_INVALID` | 401 | Unknown refresh token, session past idle/absolute expiry, or a session that ended other than by rotation (signed out, evicted, expired, password change) |
| `CUSTOMERS_REFRESH_REUSED` | 401 | A token retired by rotation presented again — the session family is revoked |
| `CUSTOMERS_SESSION_CONFLICT` | 409 | Two sign-ins on one device collided twice while the session was being issued; retry |
| `CUSTOMERS_PASSWORD_INCORRECT` | 400 | `current_password` wrong on password change |
| `CUSTOMERS_PASSWORD_WEAK` | 400 | New password fails Django's validators (register + change) |
| `CUSTOMERS_ADDRESS_LIMIT_REACHED` | 400 | Address book already holds 10 |
| `CUSTOMERS_WISHLIST_DUPLICATE` | 400 | Product already on the wishlist |
| `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE` | 400 | Product exists but the storefront does not show it |
| `CUSTOMERS_WISHLIST_VARIANT_INVALID` | 400 | The variant sent is not an active variant of the product |
| `CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED` | 403 | A stock alert needs a verified email |
| `CUSTOMERS_STOCK_ALERT_VARIANT_UNAVAILABLE` | 400 | The variant is inactive or its product is off the storefront |
| `CUSTOMERS_STOCK_ALERT_IN_STOCK` | 400 | The variant is in stock; no alert is needed |
| `CUSTOMERS_STOCK_ALERT_DUPLICATE` | 400 | A pending alert for that variant already exists |
| `CUSTOMERS_REVIEW_DUPLICATE` | 400 | Second review for the same product (edit the first) |
| `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE` | 400 | Reviewed product is not on the storefront |
| `CUSTOMERS_REVIEW_STATUS_INVALID` | 400 | Moderating a review that is not pending |
| `CUSTOMERS_REVIEW_CHANGED` | 409 | Moderating a review that changed since the moderator read it (`expected_updated_at` no longer matches) |
| `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED` | 400 | Block on an already-blocked customer |
| `CUSTOMERS_CUSTOMER_NOT_BLOCKED` | 400 | Restore on an active customer |
| `VALIDATION_ERROR` | 400 | Serializer/param validation failure; per-field messages in `error.details` |
| `AUTHENTICATION_REQUIRED` | 401 | No token on an authenticated endpoint |
| `AUTHENTICATION_FAILED` | 401 | Bad/expired token, revoked/expired session, wrong token kind, blocked account, stale session; `details.reason` names which |
| `PERMISSION_DENIED` | 403 | Authenticated but not `is_staff` on an admin endpoint |
| `UNSUPPORTED_MEDIA_TYPE` | 415 | Login or login/verify with a body that is not JSON |
| `NOT_FOUND` | 404 | Unknown record — including records owned by a different customer |
| `RATE_LIMIT_EXCEEDED` | 429 | Throttle tripped (scopes above); carries `Retry-After` |
