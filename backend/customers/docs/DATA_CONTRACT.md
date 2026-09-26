# Data Contract — Customers

**Owner app:** `customers`
**Version:** 1.1.0
**Status:** Active
**Created:** 2026-08-18
**Purpose:** Owns the shopper: the public-portal identity (`Customer`, `CustomerSession` — deliberately separate from the staff `authenticate.User`), the address book (`Address`), wishlist (`WishlistItem`), product reviews with moderation (`Review`), and the append-only behaviour/preference log (`ActivityEvent`). It does NOT own products (`inventory`), orders (`orders`, future — orders will reference `Customer` and snapshot `Address` rows into its own tables), or staff identity (`authenticate`).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial contract for the customers rebuild (concepts/customers.txt) |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | `Review.edited_at` (migration `0002_review_edited_at`, partially backfilled) |

---

## Deliberate Deviations

Deviations from the legacy `customers` models (`LEGACY_ANALYSIS.md` §6), all deliberate:

- Customer identity is its own model with its own session table and token surface — never a variant of the staff user. Self-signup vs provisioned accounts are different lifecycles; a staff token can never act as a customer nor vice versa (enforced by disjoint JWT claims).
- The legacy OAuth subject (`sub`), OTP fields, and `profile_pic` (required!) are dropped from V1 — social login and OTP flows return only when an email/SMS channel exists (concept open question); an avatar is not required to shop.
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
| last_login_at | DateTimeField | No | Yes | Auto | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- Email lowercased + unique; password through Django's validators (min length 12 etc.) with Argon2 hashing; name normalized.
- Lockout: 5 consecutive failures → `lockout_until = now + 15 min`; counter resets on success. (Same numbers as the staff surface; enforced in `services.login_customer`.)

**Indexes:** `email` (unique), trigram GIN on `name` (§39.6 — admin customer search).

**Soft Delete:** `is_active=False` (block) is the only deactivation; customers are never hard-deleted (orders/reviews reference them). Blocked customers cannot log in and their sessions are revoked.

**Example:**
```json
{ "id": "…", "email": "sita@example.com", "name": "Sita Sharma", "phone": "98XXXXXXXX", "gender": "female", "newsletter_opt_in": true, "marketing_opt_in": false, "preferred_channel": "email", "is_active": true }
```

**Security Notes:** `password`, `failed_login_count`, `lockout_until` never serialized; admin reads exclude the hash structurally (explicit fields).

**Cross-App Dependencies:** Inbound: `orders.Order.customer` (PROTECT — a customer with orders can never be hard-deleted) and `orders.Cart.customer` (OneToOne, CASCADE); the orders app also writes `order_placed` `ActivityEvent` rows through `services.log_activity` (see `orders/docs/DATA_CONTRACT.md`).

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
| expires_at | DateTimeField | Yes | No | Auto | Absolute lifetime (reuses `AUTH_SESSION_ABSOLUTE_LIFETIME`) |
| idle_expires_at | DateTimeField | Yes | No | Auto | Idle lifetime (reuses `AUTH_SESSION_IDLE_LIFETIME`); pushed forward on refresh |
| last_used_at | DateTimeField | Yes | No | Auto | |
| ip_address | GenericIPAddressField | No | Yes | Auto | |
| user_agent | CharField(255), blank | No | No | Auto | |
| revoked_at / revoked_reason | DateTimeField / CharField(30) | No | Yes/blank | Auto | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:**
- One active session per `(customer, device_id)` (partial unique); at most `CUSTOMER_MAX_ACTIVE_DEVICES` (default 5) active devices — the oldest is revoked, not refused (shoppers, unlike staff, should never be locked out of a new phone).
- Access tokens carry claims `token_kind="customer"`, `customer_id`, `csid` — and none of the staff claims — so each surface's authenticator rejects the other's tokens.

**Indexes:** `refresh_token_hash` (unique), `(customer, is_active)`.

**Soft Delete:** N/A — sessions are revoked (`is_active=False` + reason), never deleted; they are the login audit trail.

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

**Purpose:** Customer × product bookmark.
**Table:** `customers_wishlistitem`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| customer | FK → Customer, CASCADE | Yes | No | No | |
| product | FK → inventory.Product, CASCADE | Yes | No | No | Archived products stay wishlisted but render unavailable |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** unique `(customer, product)`; product must be published at add time.

**Soft Delete:** N/A — removing from the wishlist deletes the row.

**Example:**
```json
{ "id": "…", "product": "…", "created_at": "2026-08-18T09:10:00Z" }
```

**Cross-App Dependencies:** `inventory.Product` (FK, CASCADE — a wishlist row is disposable; recorded in inventory's contract too).

---

## 5. Review

**Purpose:** One customer's review of one product, with a moderation lifecycle. The storefront shows `published` reviews only; a product's rating aggregate is **derived from published reviews at read time** (avg + count in the public list response's `meta`) — never stored on the product.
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

**Validation Rules:** unique `(customer, product)` — a second review is rejected, edit the first; rating 1–5; product must be published at submission.

**Indexes:** `(product, status)` — the public list path; `(status, created_at)` — the moderation queue.

**Migration & rollback (0002):** adds `edited_at` as nullable. It is backfilled from `updated_at` only for reviews that are edited, still `pending` and not moderated since, where `updated_at` is exactly the edit time. Edited reviews moderated afterwards keep null, because their edit time was overwritten. Reversing drops the column.

**Soft Delete:** N/A — the customer may hard-delete their own review; moderation rejection keeps the row (status `rejected`) so the one-review-per-product rule still binds.

**Example:**
```json
{ "id": "…", "product": "…", "rating": 5, "title": "Great battery", "body": "Two days per charge.", "status": "published", "created_at": "2026-08-18T09:20:00Z" }
```

**Cross-App Dependencies:** `inventory.Product` (FK, PROTECT), `authenticate.User` (`moderated_by`, SET_NULL).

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
| metadata | JSONField, default dict | No | No | No | e.g. consent `{field, from, to}` |
| created_at / updated_at | DateTimeField | — | No | Yes | `created_at` is the event time |

**Validation Rules:** append-only — no update/delete endpoint; rows older than 12 months are pruned by `python manage.py prune_activity_events` (the documented retention policy).

**Indexes:** `(customer, created_at)`, `(event_type)`, `(customer, event_type, created_at)` — the recently-viewed path.

**Soft Delete:** N/A — append-only with time-based pruning (the one sanctioned delete path, via the management command only).

**Example:**
```json
{ "id": "…", "event_type": "product_viewed", "product": "…", "created_at": "2026-08-18T09:05:00Z" }
```

**Cross-App Dependencies:** `inventory.Product` (FK, SET_NULL — history survives catalogue deletion of drafts).
