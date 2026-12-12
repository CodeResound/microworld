# Data Contract — Customers

**Owner app:** `customers`
**Version:** 2.7.0
**Status:** Active
**Created:** 2026-08-18
**Purpose:** Owns the shopper: the public-portal identity (`Customer`, `CustomerSession` — deliberately separate from the staff `authenticate.User`), the address book (`Address`), wishlist (`WishlistItem`), product reviews with moderation (`Review`), and the append-only behaviour/preference log (`ActivityEvent`). It does NOT own products (`inventory`), orders (`orders`, future — orders will reference `Customer` and snapshot `Address` rows into its own tables), or staff identity (`authenticate`).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial contract for the customers rebuild (concepts/customers.txt) |
| 2.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 3, migration `0003_customer_email_security`: Customer `email_verified_at`, `pending_email`, `always_require_otp`, `otp_failures`, `otp_failures_since`, `deleted_at` (and anonymizing deletion, §1 Soft Delete); CustomerSession `auth_time` and revocation reasons `email_change_reverted`, `account_deleted`; new `CustomerToken` (§7), `EmailChallenge` (§8), `TrustedDevice` (§9); `consent_changed` metadata carries `ip_address` and `wording_version`; ActivityEvent gains a second sanctioned delete path (account deletion) |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | `Review.edited_at` (migration `0002_review_edited_at`, partially backfilled) |
| 2.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §5 Review: the published-review summary is now also copied onto `inventory.Product` (`rating_average`, `rating_count`) by `services.refresh_rating_copy` after every edit, deletion and moderation; migration `0004_backfill_product_rating_copy` fills it for existing reviews. ROADMAP.md §18 Phase 2 |
| 2.2.0 | 2026-09-27 | AI (Claude Opus 5.5) | §4 WishlistItem gains a nullable `variant` FK; the single unique pair becomes two partial unique constraints (migration `0005_wishlist_variant`). ROADMAP.md §18 Phase 5 |
| 2.3.0 | 2026-09-27 | AI (Claude Opus 5.5) | New §10 StockAlert (migration `0006_stock_alert`): back-in-stock alerts, sent by the `send_stock_alerts` job. ROADMAP.md §18 Phase 6 |
| 2.3.1 | 2026-09-27 | AI (Claude Opus 5.5) | §2 CustomerSession `expires_at`: fixed at sign-in and carried through rotation (fix — it was restarted on every refresh). No schema change |
| 2.4.0 | 2026-09-27 | AI (Claude Opus 5.5) | New §11 cache counters (no table, no migration): the login lockout for an email with no account, and the login-code resend caps. §1 and §8 validation rules point to them. Auth hardening, 2026-09-27 audit |
| 2.5.0 | 2026-09-27 | AI (Claude Opus 5.5) | Remaining-audit batch, migration `0007_session_expired_reason_purge_indexes` (additive, reversible): §2 `revoked_reason` gains `expired`, sessions are purged 90 days after their absolute expiry (Soft Delete rewritten), indexes `idx_csession_family`, `idx_csession_expires`; §7 `idx_ctoken_expires`, and the revert token's lapse rule (owner decision D-a); §6 `idx_activity_time`; §1 the `lock_customer_for_update` row lock (a documented coupling point for orders' checkout) and the purge's guard-based keep rule; §5 moderation compares the review's `updated_at` under a row lock |
| 2.5.2 | 2026-12-08 | AI (Claude Opus 5.5) | §1 Customer Cross-App Dependencies: inbound `promotions.CouponRedemption.customer` (PROTECT), the coupon-use ledger (ROADMAP.md §20 Phase 2). No schema change here |
| 2.5.1 | 2026-09-27 | AI (Claude Opus 5.5) | §1 Customer Cross-App Dependencies: the newsletter audience provider this app registers with notifications (replaces notifications importing the customers selectors and consent service). No schema change |
| 2.6.0 | 2026-12-08 | AI (Claude Opus 5.5) | Migration `0008_customer_contact_search_indexes`: trigram GIN indexes on `Customer.email` and `Customer.phone` (ROADMAP.md §3.12) |
| 2.7.0 | 2026-12-11 | AI (Claude Opus 5.5) | Migration `0009_tidy_fk_indexes` (index-only, reversible): drops the single-column index on 7 foreign keys that already lead a composite or unique index (§Foreign-Key Indexes). Adds `idx_challenge_expires` (`expires_at`). No field, payload or API change. |

---

## Deliberate Deviations

Deviations from the legacy `customers` models (`LEGACY_ANALYSIS.md` §6), all deliberate:

- Customer identity is its own model with its own session table and token surface — never a variant of the staff user. Self-signup vs provisioned accounts are different lifecycles; a staff token can never act as a customer nor vice versa (enforced by disjoint JWT claims).
- The legacy OAuth subject (`sub`), OTP fields, and `profile_pic` (required!) are dropped — social login is out of scope and an avatar is not required to shop. Emailed codes returned on 2026-09-26 in a new design (`EmailChallenge`, §8): the code is created at send time and stored only as an HMAC.
- Replies/likes/dislikes on reviews are out of V1; `Review` gains a moderation lifecycle instead (the legacy `Comment` had a bare status bool and no moderation path).
- The legacy broken `on_delete=models.ForeignKey` bug class is structurally impossible here (reviewed FKs; `LEGACY_ANALYSIS.md` §2.3).
- Addresses become a real address book with default flags; orders will snapshot them (legacy copied free-text strings).

---

## 1. Customer

**Purpose:** The public-portal identity and consent record.
**Table:** `customers_customer`
**`gender` choices:** `male`, `female`, `other`, `unspecified`
**`preferred_channel` choices:** `email`, `sms`, `phone`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| email | EmailField(254), unique | Yes | No | No | Login identifier; normalized lowercase on write |
| password | CharField(255) | Yes | No | No | Argon2 hash (Django hashers); **never serialized** |
| name | CharField(150) | Yes | No | No | Display name, English (§39.1), normalized (§39.2) |
| phone | CharField(20), blank | No | No | No | |
| gender | CharField(12), choices, default `unspecified` | No | No | No | **Choices above.** |
| date_of_birth | DateField | No | Yes | No | |
| is_active | BooleanField, default True | No | No | No | False = blocked; live sessions revoked on block |
| blocked_reason | CharField(255), blank | No | No | No | Staff-entered on block |
| newsletter_opt_in | BooleanField, default False | No | No | No | Consent fact; every change logged as an `ActivityEvent` |
| marketing_opt_in | BooleanField, default False | No | No | No | Consent fact; every change logged |
| preferred_channel | CharField(10), choices, default `email` | No | No | No | **Choices above.** |
| failed_login_count | PositiveSmallIntegerField, default 0 | No | No | Auto | Lockout counter; reset on success |
| lockout_until | DateTimeField | No | Yes | Auto | Account soft-lock horizon after repeated failures |
| password_changed_at | DateTimeField | No | Yes | Auto | Sessions created before this are invalid |
| last_login_at | DateTimeField | No | Yes | Auto | Set only when a session is issued (after the code, on an untrusted device) |
| email_verified_at | DateTimeField | No | Yes | Auto | When `email` was proven (link, code or reset); null = unverified; checkout requires it |
| pending_email | EmailField(254), blank | No | No | No | Requested new address until its link is opened; not unique |
| always_require_otp | BooleanField, default False | No | No | No | Ask for a code at every login, even on trusted devices; changed only with a code |
| otp_failures | PositiveSmallIntegerField, default 0 | No | No | Auto | Wrong codes in the current 1-hour window; 10 set `lockout_until` |
| otp_failures_since | DateTimeField | No | Yes | Auto | Start of that window |
| deleted_at | DateTimeField | No | Yes | Auto | Set when the customer deleted the account (row anonymized) |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Email lowercased + unique; password through Django's validators (min length 12 etc.) with Argon2 hashing; name normalized.
- Lockout: 5 consecutive failures → `lockout_until = now + 15 min`; counter resets only when a session is issued. (Same numbers as the staff surface; enforced in `services.login_customer`.) Ten wrong emailed codes in an hour set the same lockout (`services._record_code_failure`, under `select_for_update`). An email with **no** account locks after the same 5 failures for the same 15 minutes, counted in the cache instead of on a row (§11).
- `email_verified_at`, `pending_email`, `always_require_otp`, `deleted_at` and the lock fields change only through services (read-only in the Django admin).

**Indexes:** `email` (unique), trigram GIN on `name` (§39.6 — admin customer search), trigram GIN on `email` and on `phone` (`idx_customer_email_trgm`, `idx_customer_phone_trgm`, migration `0008`) — the same search and the admin order search match them with `icontains` (ROADMAP.md §3.12).

**Soft Delete:** Two deactivations. `is_active=False` alone is a staff block (sessions revoked). **Account deletion** (the customer's own, `services.confirm_account_deletion`) anonymizes the row instead of removing it — orders reference it (PROTECT): `email` → `deleted-<hex>@invalid`, `name` → `Former customer`, phone, birth date and consents cleared, password unusable, `is_active=False`, `deleted_at` set; addresses, wishlist items, activity events, tokens, challenges and trusted devices are deleted. The only hard delete is `purge_expired_tokens`, which removes accounts never verified, never signed in to and older than 7 days (squatted addresses) — skipping any account a registered deletion guard names an open obligation for, and any account another module still references through a protected foreign key (an order: the delete is refused and the row kept). The purge never names orders (it filtered on `orders__isnull` until 2026-09-27, which failed without the orders app).

**Row lock:** `selectors.lock_customer_for_update(customer_id)` (`SELECT … FOR UPDATE` on this row, inside the caller's transaction) serializes the writes whose checks must still hold at commit: account deletion re-runs the open-obligation guards under it; address create/update check the 10-address limit and the default flags under it; orders' checkout is to take it before creating an order (`INTEGRATION.md` §2), so a deletion and a checkout at the same moment cannot both succeed. Lock order: this row first, then any order, stock or session row.

**Example:**
```json
{ "id": "…", "email": "sita@example.com", "name": "Sita Sharma", "phone": "98XXXXXXXX", "gender": "female", "newsletter_opt_in": true, "marketing_opt_in": false, "preferred_channel": "email", "is_active": true }
```

**Security Notes:** `password`, `failed_login_count`, `lockout_until`, `otp_failures` never serialized; admin reads exclude the hash structurally (explicit fields). Serialized derived field: `email_verified` (Profile, admin rows).

**Cross-App Dependencies:** Inbound: `orders.Order.customer` (PROTECT — a customer with orders can never be hard-deleted, so deletion anonymizes), `orders.Cart.customer` (OneToOne, CASCADE) and `promotions.CouponRedemption.customer` (PROTECT — the coupon-use ledger names who used each code; anonymizing deletion leaves the row in place, so the ledger keeps the anonymized account); the orders app also writes `order_placed` `ActivityEvent` rows through `services.log_activity`, reads `email_verified_at` at checkout, and registers a deletion guard (`services.register_deletion_guard`) (see `orders/docs/DATA_CONTRACT.md`); orders' checkout is to take `selectors.lock_customer_for_update` (above). Outbound: `notifications` (service call — security mail, `account_type="customer"`, account id as a string; no model coupling). This app also registers the newsletter audience with notifications at start-up (`email_handlers.CustomerNewsletterAudience`): announcements read the audience (`is_active`, `deleted_at`, `email_verified_at`, `newsletter_opt_in`) and the one-click unsubscribe clears `newsletter_opt_in` only through it; notifications never imports this app.

---

## 2. CustomerSession

**Purpose:** Server-side revocable refresh session for the customer portal — same design as `authenticate.AuthSession` (opaque rotated refresh token, reuse detection, device binding), separate table and token claims so the two surfaces cannot cross.
**Table:** `customers_customersession`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key (the JWT `csid` claim) |
| customer | FK → Customer, CASCADE | Yes | No | No | |
| device_id | CharField(100) | Yes | No | No | Client-chosen stable device identifier |
| device_name | CharField(150), blank | No | No | No | |
| refresh_token_hash | CharField(128), unique | Yes | No | Auto | SHA-256 of the opaque refresh token; raw token never stored |
| family_id | UUID | Yes | No | Auto | Rotation family; reuse detection revokes the whole family |
| is_active | BooleanField, default True | No | No | Auto | |
| expires_at | DateTimeField | Yes | No | Auto | Absolute lifetime (reuses `AUTH_SESSION_ABSOLUTE_LIFETIME`), fixed at sign-in and copied unchanged to each rotated session |
| idle_expires_at | DateTimeField | Yes | No | Auto | Idle lifetime (reuses `AUTH_SESSION_IDLE_LIFETIME`); pushed forward on refresh |
| last_used_at | DateTimeField | Yes | No | Auto | |
| auth_time | DateTimeField | No | Yes | Auto | When the login behind the session happened; copied through rotation; a session whose `auth_time` (or `created_at` on older rows) precedes `password_changed_at` is refused |
| ip_address | GenericIPAddressField | No | Yes | Auto | |
| user_agent | CharField(255), blank | No | No | Auto | |
| revoked_at / revoked_reason | DateTimeField / CharField(30) | No | Yes/blank | Auto | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**`revoked_reason` choices:** `logout`, `password_change`, `replaced_same_device`, `rotated`, `rotated_reuse`, `device_limit`, `blocked`, `expired`, `email_change_reverted`, `account_deleted`

`expired` (migration `0007`): the session was past its idle or absolute lifetime when its refresh token was presented. Until 2026-09-27 such sessions were recorded as `rotated`; older rows keep that value. Only a `rotated` row counts as refresh-token reuse when its token is presented again.

**Validation Rules:**
- One active session per `(customer, device_id)` (partial unique); at most `CUSTOMER_MAX_ACTIVE_DEVICES` (default 5) active devices — the oldest is revoked, not refused (shoppers, unlike staff, should never be locked out of a new phone). An insert that collides with a session committed meanwhile on the same device (a concurrent sign-in) replaces it and retries once in a savepoint; a second collision is `CUSTOMERS_SESSION_CONFLICT`.
- Access tokens carry claims `token_kind="customer"`, `customer_id`, `csid` — and none of the staff claims — so each surface's authenticator rejects the other's tokens.

**Indexes:** `refresh_token_hash` (unique), `(customer, is_active)`; `idx_csession_family` (`family_id`) — reuse detection revokes every active session of one family (`selectors.get_active_family_sessions`); `idx_csession_expires` (`expires_at`) — the purge's `expires_at < now − 90 days` delete (migration `0007`).

**Soft Delete:** N/A — sessions are revoked (`is_active=False` + reason), not soft-deleted; they are the login audit trail. Hard-deleted by `purge_expired_tokens` `SESSION_RETENTION_AFTER_EXPIRY` (90 days, owner-approved 2026-09-27) after their absolute `expires_at`, active or not: no refresh token of theirs can work by then. Until 2026-09-27 they were never purged, and every refresh adds a row.

**Example:**
```json
{ "id": "…", "device_id": "web-chrome", "device_name": "Chrome on Mac", "is_active": true, "last_used_at": "2026-08-18T09:00:00Z" }
```

---

## 3. Address

**Purpose:** Address book entry; orders snapshot the chosen address at placement — editing the book never rewrites an order.
**Table:** `customers_address`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| customer | FK → Customer, CASCADE | Yes | No | No | |
| label | CharField(50) | Yes | No | No | "Home", "Office" |
| recipient_name | CharField(150) | Yes | No | No | Normalized |
| phone | CharField(20) | Yes | No | No | |
| street | CharField(255) | Yes | No | No | |
| city | CharField(100) | Yes | No | No | |
| district | CharField(100) | Yes | No | No | |
| landmark | CharField(255), blank | No | No | No | |
| is_default_shipping | BooleanField, default False | No | No | No | Exactly ≤1 per customer (partial unique); setting it moves the flag |
| is_default_billing | BooleanField, default False | No | No | No | Same rule |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** ≤ 10 addresses per customer (service check); first address auto-becomes both defaults; text normalized.

**Indexes:** partial unique `(customer)` where `is_default_shipping=True`; partial unique `(customer)` where `is_default_billing=True`.

**Soft Delete:** N/A — hard delete allowed (orders keep snapshots, not references). Deleting a default promotes nothing automatically; the customer picks a new default.

**Example:**
```json
{ "id": "…", "label": "Home", "recipient_name": "Sita Sharma", "phone": "98XXXXXXXX", "street": "Baluwatar-4", "city": "Kathmandu", "district": "Kathmandu", "is_default_shipping": true, "is_default_billing": true }
```

---

## 4. WishlistItem

**Purpose:** Customer × product bookmark, optionally naming one variant.
**Table:** `customers_wishlistitem`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| customer | FK → Customer, CASCADE | Yes | No | No | |
| product | FK → inventory.Product, CASCADE | Yes | No | No | Archived products stay wishlisted but are hidden from the customer's list |
| variant | FK → inventory.ProductVariant, CASCADE | No | Yes | No | The saved variant, so it can go straight to the cart; null = the product in general. Added by migration `0005_wishlist_variant` |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** the storefront must show the product at add time (`inventory.selectors.is_product_publicly_visible`: published, active brand, category and department — `status` alone until 2026-09-27); `variant`, when set, must be an active variant of `product` (`CUSTOMERS_WISHLIST_VARIANT_INVALID`). One product-level row per `(customer, product)` and one row per `(customer, product, variant)` — enforced by two partial unique constraints, `uniq_wishlist_product` (`variant IS NULL`) and `uniq_wishlist_variant` (`variant IS NOT NULL`), because NULLs never collide in a plain unique constraint. They replace `uniq_wishlist_pair`.

**Soft Delete:** N/A — removing from the wishlist deletes the row.

**Example:**
```json
{ "id": "…", "product": "…", "variant": null, "created_at": "2026-08-18T09:10:00Z" }
```

**Cross-App Dependencies:** `inventory.Product` and `inventory.ProductVariant` (FK, CASCADE — a wishlist row is disposable; recorded in inventory's contract too). The customer's list reads apply inventory's `publicly_visible_q`.

---

## 5. Review

**Purpose:** One customer's review of one product, with a moderation lifecycle. The storefront shows `published` reviews only; a product's rating aggregate is **derived from published reviews** (avg + count in the public list response's `meta`). Since 2026-09-26 this app also keeps a copy of it on the product itself (`inventory.Product.rating_average`/`rating_count`) so product cards need no review query: it is written only by `services.refresh_rating_copy` (through `inventory.services.refresh_product_rating`, under the product row lock) after every edit, deletion and moderation, and never hand-edited. Migration `customers.0004` backfilled it.
**Table:** `customers_review`
**`status` choices:** `pending`, `published`, `rejected`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| customer | FK → Customer, CASCADE | Yes | No | No | |
| product | FK → inventory.Product, PROTECT | Yes | No | No | Review history outlives catalogue edits |
| rating | PositiveSmallIntegerField | Yes | No | No | 1–5 (validators, both layers) |
| title | CharField(100), blank | No | No | No | |
| body | CharField(2000) | Yes | No | No | Plain text, normalized |
| status | CharField(10), choices, default `pending` | No | No | Auto | **Choices above.** Editing a published review resets it to `pending` |
| is_edited | BooleanField, default False | No | No | Auto | |
| edited_at | DateTimeField | No | Yes | Auto | Set by `edit_review` on every customer edit. Moderation never changes it (unlike `updated_at`). Null if never edited |
| moderated_by | FK → authenticate.User, SET_NULL | No | Yes | Auto | Staff moderator |
| moderated_at | DateTimeField | No | Yes | Auto | |
| moderation_note | CharField(255), blank | No | No | No | Staff note (returned to the customer on rejection) |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(customer, product)` — a second review is rejected, edit the first; rating 1–5; the storefront must show the product at submission (`inventory.selectors.is_product_publicly_visible`). `updated_at` is the review's version for moderation: `moderate_review` locks the row (`selectors.lock_review_for_update`) and refuses (`CUSTOMERS_REVIEW_CHANGED`) when it differs from the `expected_updated_at` the moderator sent.

**Indexes:** `(product, status)` — the public list path; `(status, created_at)` — the moderation queue.

**Migration & rollback (0002):** adds `edited_at` as nullable. It is backfilled from `updated_at` only for reviews that are edited, still `pending` and not moderated since, where `updated_at` is exactly the edit time. Edited reviews moderated afterwards keep null, because their edit time was overwritten. Reversing drops the column.

**Soft Delete:** N/A — the customer may hard-delete their own review; moderation rejection keeps the row (status `rejected`) so the one-review-per-product rule still binds.

**Example:**
```json
{ "id": "…", "product": "…", "rating": 5, "title": "Great battery", "body": "Two days per charge.", "status": "published", "created_at": "2026-08-18T09:20:00Z" }
```

**Cross-App Dependencies:** `inventory.Product` (FK, PROTECT), `authenticate.User` (`moderated_by`, SET_NULL). Writes inventory's `Product.rating_average`/`rating_count` through `inventory.services.refresh_product_rating` (service call; this app's `selectors.get_rating_summary` is passed in, so inventory never imports customers).

---

## 6. ActivityEvent

**Purpose:** Append-only "the customer did X" — the raw material for the preferences requirement and any future recommendations (§38 governs that day). Behavioural data about shoppers, distinct from the staff audit log: written by customer actions, readable by Admin and (recently-viewed only) by the customer.
**Table:** `customers_activityevent`
**`event_type` choices:** `product_viewed`, `product_searched`, `wishlist_added`, `wishlist_removed`, `review_submitted`, `consent_changed`, `login`, `order_placed`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| customer | FK → Customer, CASCADE | Yes | No | No | Logged-in activity only (no anonymous tracking in V1) |
| event_type | CharField(20), choices | Yes | No | No | **Choices above.** |
| product | FK → inventory.Product, SET_NULL | No | Yes | No | For product-scoped events |
| search_query | CharField(200), blank | No | No | No | For `product_searched` |
| metadata | JSONField, default dict | No | No | No | e.g. consent `{field: {from, to}, ip_address, wording_version, via?}` — `via: "unsubscribe_link"` when a notifications one-click unsubscribe made the change |
| created_at / updated_at | DateTimeField | — | No | Yes | `created_at` is the event time |

**Validation Rules:** append-only — no update/delete endpoint; rows older than 12 months are pruned by `python manage.py prune_activity_events` (the documented retention policy), and a customer's own account deletion deletes their rows. `consent_changed` rows record the request IP and `wording_version` (`CONSENT_WORDING_VERSION`).

**Indexes:** `(customer, created_at)`, `(event_type)`, `(customer, event_type, created_at)` — the recently-viewed path; `idx_activity_time` (`created_at`) — `prune_activity_events`' `created_at < cutoff` delete across every customer, which the customer-led composite cannot serve (migration `0007`).

**Soft Delete:** N/A — append-only; the two sanctioned delete paths are time-based pruning (management command) and the customer's account deletion.

**Example:**
```json
{ "id": "…", "event_type": "product_viewed", "product": "…", "created_at": "2026-08-18T09:05:00Z" }
```

**Cross-App Dependencies:** `inventory.Product` (FK, SET_NULL — history survives catalogue deletion of drafts).

---

## 7. CustomerToken

**Purpose:** A one-time emailed link — verify an email, reset the password, or revert an email change. Minted by the notifications worker at send time (`email_handlers.py`); only its hash is stored.
**Table:** `customers_customertoken`
**`purpose` choices:** `verify_email`, `password_reset`, `email_revert`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key |
| customer | FK → Customer, CASCADE | Yes | No | No | `related_name="tokens"` |
| purpose | CharField(20), choices | Yes | No | No | **Choices above.** |
| token_hash | CharField(64), unique | Yes | No | Auto | SHA-256 of the 32-byte URL-safe token |
| target_email | EmailField(254) | Yes | No | No | verify: the address proven; reset: the current `email`; revert: the address to restore |
| credential_epoch | DateTimeField | No | Yes | Auto | `password_changed_at` at mint time (verify, reset); null for revert |
| expires_at | DateTimeField | Yes | No | Auto | +24 h (verify), +30 min (reset), +7 days (revert) |
| used_at | DateTimeField | No | Yes | No | Set on consumption |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Live only while unused, unexpired, the account not deleted; verify and reset also need the account active, `credential_epoch == password_changed_at`, and `target_email` equal to `pending_email`/unverified `email` (verify) or `email` (reset).
- Consumed by `UPDATE … WHERE used_at IS NULL`, read under `select_for_update(of=("self",))`.
- A new verify or reset token deletes the unused one of the same purpose. Credential events delete every verify and reset token; revert tokens survive them and are deleted only by a revert or deletion.
- A revert token lapses (refused as `CUSTOMERS_TOKEN_INVALID`, row left for the purge) once the change it guards is settled: the account's `email` is no longer its `target_email` (the new address was verified) **and** `password_changed_at` is later than the token's `created_at` (the password was changed after the email change) — `services.email_change_settled`, owner decision 2026-09-27. The notice renderer mints no token when the change is already settled at send time (compared with the queued email's `created_at`).

**Indexes:** `token_hash` (unique); `idx_ctoken_customer_purpose` (`customer`, `purpose`) — the replace-on-mint and wipe deletes; `idx_ctoken_expires` (`expires_at`) — the purge's `expires_at < now` delete across every customer (migration `0007`).

**Soft Delete:** N/A — deleted when superseded, wiped, or expired (`purge_expired_tokens`).

**Example:**
```json
{ "purpose": "password_reset", "target_email": "sita@example.com", "expires_at": "2026-09-26T11:30:00Z", "used_at": null }
```

---

## 8. EmailChallenge

**Purpose:** An emailed 6-digit code confirming one action: a login from an untrusted device, changing the always-ask setting, or deleting the account. The `id` is the `challenge_id` the client returns with the code.
**Table:** `customers_emailchallenge`
**`purpose` choices:** `login`, `otp_setting`, `delete_account`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | The public `challenge_id` |
| customer | FK → Customer, CASCADE | Yes | No | No | `related_name="challenges"` |
| purpose | CharField(20), choices | Yes | No | No | **Choices above.** |
| device_id / device_name | CharField(100) / CharField(150), blank | No | No | No | The device a login challenge is bound to |
| payload | JSONField, default dict | No | No | No | The confirmed action's parameters, e.g. `{"enabled": true}`; never a secret |
| code_hmac | CharField(64), blank | No | No | Auto | HMAC-SHA256 (`salted_hmac`, key derived from `SECRET_KEY`) of `"<id>:<code>"`; blank until sent; replaced by a resend |
| sent_to | EmailField(254), blank | No | No | Auto | Where the current code went (a correct login code verifies it) |
| attempts | PositiveSmallIntegerField, default 0 | No | No | Auto | Wrong tries; 5 kill the challenge |
| expires_at | DateTimeField | Yes | No | Auto | Creation + 10 minutes |
| consumed_at | DateTimeField | No | Yes | Auto | Set by the correct code |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** at most 5 codes sent per customer per rolling hour, challenges created here plus resends (§11) (`CUSTOMERS_OTP_RATE_LIMITED`); a challenge is resent at most 3 times (§11, same code); the code is compared in constant time under a row lock; a wrong code increments `attempts` (F-expression) and the customer's `otp_failures`.

**Indexes:** `idx_challenge_customer_time` (`customer`, `created_at`) — the per-hour cap count; `idx_challenge_expires` (`expires_at`) — `services.purge_expired_security_records`' `expires_at < now` delete across every customer (migration `0009`).

**Soft Delete:** N/A — unconsumed challenges are deleted by credential events; expired ones by `purge_expired_tokens` a day after expiry.

**Example:**
```json
{ "id": "5d0c9e7a-2b41-4f5e-9a3c-8e1f6d2b7c40", "purpose": "login", "device_id": "web-chrome", "attempts": 0, "expires_at": "2026-09-26T10:10:00Z" }
```

---

## 9. TrustedDevice

**Purpose:** A device that may skip the login code for 90 days. Trust requires the secret from the device's cookie (`microworld_customer_device`); `device_id` alone is only a client-chosen label.
**Table:** `customers_trusteddevice`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key (used to forget the device) |
| customer | FK → Customer, CASCADE | Yes | No | No | `related_name="trusted_devices"` |
| device_id | CharField(100) | Yes | No | No | Client label |
| device_name | CharField(150), blank | No | No | No | |
| secret_hash | CharField(64), unique | Yes | No | Auto | SHA-256 of the 32-byte secret; never serialized or shown in the admin |
| last_seen_at | DateTimeField | Yes | No | Auto | Bumped on each trusted login |
| trusted_until | DateTimeField | Yes | No | Auto | Trusting time + 90 days |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(customer, device_id)` (`uniq_trusted_device_per_customer`) — re-trusting replaces the secret. Ignored when `always_require_otp` is on. Deleted by credential events (password change or reset, verified email change, block, revert, deletion).

**Indexes:** `secret_hash` (unique); the `(customer, device_id)` unique constraint.

**Soft Delete:** N/A — forgotten devices are deleted; expired ones by `purge_expired_tokens`.

**Example:**
```json
{ "id": "…", "device_id": "web-chrome", "device_name": "Chrome on Mac", "last_seen_at": "2026-09-26T09:00:00Z", "trusted_until": "2026-12-25T09:00:00Z" }
```

---

## 10. StockAlert

**Purpose:** "Tell me when this is back in stock": one customer asks to be emailed once when one out-of-stock variant is on sale and in stock again (storefront request 6.7, ROADMAP.md §18 Phase 6).
**Table:** `customers_stockalert`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key (used to remove the alert) |
| customer | FK → Customer, CASCADE | Yes | No | No | `related_name="stock_alerts"` |
| variant | FK → inventory.ProductVariant, CASCADE | Yes | No | No | The variant the customer is waiting for |
| notified_at | DateTimeField | No | Yes | Auto | Set by `send_stock_alerts` when the email is queued; null = pending |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** created only for a customer with a verified email (`CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED`), on an active variant of a product the storefront shows (`CUSTOMERS_STOCK_ALERT_VARIANT_UNAVAILABLE`) that is out of stock (`stock_cached <= 0`, else `CUSTOMERS_STOCK_ALERT_IN_STOCK`). One **pending** alert per `(customer, variant)` (partial unique constraint `uniq_pending_stock_alert`, `CUSTOMERS_STOCK_ALERT_DUPLICATE`); a notified alert does not block asking again after the next sell-out. `send_stock_alerts` sends an alert once the variant is active, in stock and visible and the account is active, not deleted and verified; it locks the row, queues the email (idempotency key `stock_alert:<id>`) and stamps `notified_at` in one transaction.

**Indexes:** partial index `idx_stock_alert_pending` on `variant` where `notified_at IS NULL` (the job's scan); the partial unique constraint.

**Soft Delete:** N/A — the customer removes alerts (pending or notified), and account deletion deletes them.

**Example:**
```json
{ "id": "…", "variant": "…", "product_name": "Zephyrus G14", "product_slug": "zephyrus-g14", "variant_suffix": "32GB", "notified_at": null, "created_at": "2026-09-27T03:10:00Z" }
```

**Cross-App Dependencies:** `inventory.ProductVariant` (FK, CASCADE; reads `stock_cached`, `is_active` and the product's storefront visibility through `inventory.selectors.publicly_visible_q`); `notifications` (service call — the `customer_back_in_stock` email, category `transactional`). Migration `0006_stock_alert`.

---

## 11. Cache counters (no table)

**Purpose:** Short-lived security counters kept in the Django cache (`CACHES["default"]`; the database cache in production, `deploy/env.production.example`) rather than on a row: the login lockout for an email that has no account, and the login-code resend caps. Added 2026-09-27 (auth hardening); no migration.
**Store:** the `default` cache. Each counter is a set of numbered slot keys (`<prefix>:0` … `<prefix>:<limit-1>`), each claimed with `cache.add` (atomic on every backend: the database cache's unique key, Redis `SET NX`) and expiring on its own, so the count is the number of live slots — a sliding window that parallel requests cannot undercount (`services._claim_slot`).

| Key | Value | Required | Nullable | Generated | Description |
|-----|-------|----------|----------|-----------|-------------|
| `customers:unknown_login:<hmac>:fail:<n>` | `1` | — | No | Yes | One failed login for an email with no account; `<hmac>` = `salted_hmac("customers.unknown_login", email.strip().lower())` hex, never the address. `n` < 5; each expires after 24 hours (`UNKNOWN_LOGIN_FAILURE_TTL`); all deleted when the 5th locks |
| `customers:unknown_login:<hmac>:lock` | tz-aware datetime | — | No | Yes | The lock's end (`now + 15 min`), returned as `locked_until`; expires 1 second after it |
| `customers:challenge_resends:<challenge_id>:<n>` | `1` | — | No | Yes | One resend of that challenge; `n` < 3 (`MAX_RESENDS_PER_CHALLENGE`); expires after `CODE_TTL` (10 minutes) |
| `customers:code_resends:<customer_id>:<n>` | `1` | — | No | Yes | One resend by that customer this hour; `n` < 5 (`CHALLENGES_PER_HOUR`); expires after 1 hour; counted with the hour's new challenges |

**Validation Rules:** the unknown-email lock is checked before the password, and a locked address answers `CUSTOMERS_ACCOUNT_LOCKED` exactly as a real account does (§1). A resend is refused with `CUSTOMERS_OTP_RATE_LIMITED` when its challenge already has 3 slots, or when the hour's challenges plus live resend slots reach 5; a refused resend releases the per-challenge slot it claimed.

**Soft Delete:** N/A — cache entries expire on their own; the cache is a derived, rebuildable store (`CLAUDE.md` §37), and losing it only resets these counters early (as under cache eviction past `CACHE_MAX_ENTRIES`).

**Example:**
```json
{ "customers:unknown_login:3f1c…9a:lock": "2026-09-27T05:30:00.123456+00:00", "customers:challenge_resends:5d0c9e7a-2b41-4f5e-9a3c-8e1f6d2b7c40:0": 1 }
```

## Foreign-Key Indexes

These foreign keys have no single-column index of their own (`db_index=False`). Each is the leading column of a full B-tree index on the same table, and that index serves every lookup, join and `ON DELETE` check on the column. Migration `0009_tidy_fk_indexes` dropped the redundant single-column indexes. `core/tests/test_schema_indexes.py` fails if any of these foreign keys stops leading an index.

| Foreign key | Covering index | Main query served |
|---|---|---|
| `CustomerSession.customer` | `idx_csession_customer_active` (`customer`, `is_active`) | the customer's active sessions |
| `CustomerToken.customer` | `idx_ctoken_customer_purpose` (`customer`, `purpose`) | replace-on-mint and wipe deletes |
| `EmailChallenge.customer` | `idx_challenge_customer_time` (`customer`, `created_at`) | the per-hour cap count |
| `TrustedDevice.customer` | `uniq_trusted_device_per_customer` (`customer`, `device_id`) | the device lookup |
| `Review.customer` | `uniq_review_per_customer_product` (`customer`, `product`) | a customer's reviews |
| `Review.product` | `idx_review_product_status` (`product`, `status`) | the public review list |
| `ActivityEvent.customer` | `idx_activity_customer_time` (`customer`, `created_at`) | the activity feed |

**Migration & rollback (0009):** index-only. Each `AlterField` changes Django's state only; the database drops exactly one index per row (`DROP INDEX IF EXISTS`), so no foreign-key constraint is re-validated and no other index is touched. No data change. Reversing recreates each single-column index.
