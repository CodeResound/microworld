# Session 20260818_1445 — core, customers, inventory

Branch `build_customers_app_20260818_1408` (from the `rebuild_on_template_20260818_1300` chain tip — `main` is behind the unmerged remake chain, §34 exception). The `customers` app built new, contract-first; `core` gained its throttle scopes and settings knob; `inventory` had documentation-only changes.

## Core

## 1. Module
- Name: core — no endpoint changes this session
- Base path: `/api/v1/`
- Auth: per app

## 2. Conventions
- New throttle scopes: `customer_register` 10/hour/IP, `customer_login_ip` 20/minute/IP, `customer_refresh` 60/minute/IP (public account endpoints), `customer_activity` 120/minute (logged-in activity tracker). Scoped throttles replace the global anon/user defaults on the endpoints that declare them.
- New setting: `CUSTOMER_MAX_ACTIVE_DEVICES` (default 5) — customer sessions reuse the `AUTH_SESSION_*` lifetimes.

## 3. Models
- No core-owned resource changes.

## 4. Enums
- No changes.

## 5. Dependency order
- Unchanged.

## 6. Endpoints
- No core endpoint changes. Registry artifacts regenerated (82 → 110 registered endpoints after customers).

## 7. Flows
- No core flow changes.

## 8. Gaps
- Unchanged from 1.3.0's project-level `INTEGRATION.md` §10.

## Customers

## 1. Module
- Name: customers (new this session)
- Base path: `/api/v1/customers/`
- Auth: three surfaces — PUBLIC account endpoints (`register`, `login`, `refresh`, plus `public/reviews/`); customer self-service under `me/` (customer Bearer JWT, ownership-scoped); staff admin oversight under `admin/` (Bearer + `is_staff`)

## 2. Conventions
- Response/error/pagination: project standard (core §2 of the 20260818_1354 log)
- Customer JWTs carry `token_kind`/`customer_id`/`csid` claims, disjoint from staff claims — each surface rejects the other's tokens; another customer's record is a 404, never a 403
- Paginated: public reviews, admin customer list, admin activity, moderation queue; every other list is a bare array
- Public reviews response carries `meta.rating = { average, count }` derived from published reviews
- Domain error statuses: `AuthError` codes → 401, except `CUSTOMERS_ACCOUNT_LOCKED` → 429 and `CUSTOMERS_PASSWORD_WEAK`/`CUSTOMERS_PASSWORD_INCORRECT` → 400; rule codes → 400

## 3. Models
- **Profile** — `{ id, email, name, phone, gender [enum], date_of_birth?, newsletter_opt_in, marketing_opt_in, preferred_channel [enum], created_at }`
- **Address** — `{ id, label, recipient_name, phone, street, city, district, landmark, is_default_shipping, is_default_billing, created_at, updated_at }`
- **WishlistItem** — `{ id, product:ProductCard, created_at }` (embeds inventory's card shape)
- **ReviewOwn** — `{ id, product, product_name, product_slug, rating, title, body, status [enum], is_edited, moderation_note, created_at, updated_at }`
- **ReviewPublic** — `{ id, reviewer, rating, title, body, is_edited, created_at }` (reviewer is the display name; no moderation internals)
- **ReviewModeration** — ReviewOwn shape plus `customer_email`, `customer_name`, `product_name` (staff queue rows)
- **RecentlyViewed** — `{ product:ProductCard, created_at }`
- **ActivityEventAdmin** — `{ id, event_type [enum], product?, product_name?, search_query, metadata:json, created_at }`
- **CustomerAdminRow** — `{ id, email, name, phone, is_active, last_login_at, created_at }`
  - detail adds: `gender, date_of_birth, newsletter_opt_in, marketing_opt_in, preferred_channel, blocked_reason, addresses:[Address]`
- Login response `data`: `{ access, refresh, customer:Profile }`; refresh response: `{ access, refresh }`

## 4. Enums
- `Customer.gender: male | female | other | unspecified`
- `Customer.preferred_channel: email | sms | phone`
- `Review.status: pending | published | rejected`
- `ActivityEvent.event_type: product_viewed | product_searched | wishlist_added | wishlist_removed | review_submitted | consent_changed | login | order_placed`
- Trackable via the endpoint: `product_viewed | product_searched` only

## 5. Dependency order
- `Customer` needs nothing (self-signup) → session (`login`) → everything under `me/`
- `WishlistItem`/`Review` need a published inventory product
- **Start here:** `POST /api/v1/customers/register/`

## 6. Endpoints
All 28 endpoints are new; full contract in `customers/docs/INTEGRATION.md` §7. Summary blocks:

### Account — `/api/v1/customers/{register,login,refresh,logout}/`
**Use it when:** storefront auth screens.
**Methods:**
- `POST register/` (PUBLIC, 10/hour/IP)
- `POST login/` (PUBLIC, 20/minute/IP; body: email, password, device_id, device_name?)
- `POST refresh/` (PUBLIC, 60/minute/IP; body: refresh)
- `POST logout/` (customer token; revokes the current session)
**Send (create/update):** per method above
**Returns:** Profile (register) | the login/refresh shapes (§3)
**Notes:**
- lockout after 5 failures for 15 minutes; refresh rotates, reuse revokes the whole session family; at most 5 active devices, oldest evicted
**Errors:**
- `CUSTOMERS_EMAIL_TAKEN` (400)
- `CUSTOMERS_PASSWORD_WEAK` (400)
- `CUSTOMERS_CREDENTIALS_INVALID` (401)
- `CUSTOMERS_ACCOUNT_LOCKED` (429)
- `CUSTOMERS_ACCOUNT_BLOCKED` (401)
- `CUSTOMERS_REFRESH_INVALID` / `CUSTOMERS_REFRESH_REUSED` (401)

### Profile — `/api/v1/customers/me/` (+ `me/password/`)
**Use it when:** the account screen.
**Methods:**
- `GET` + `PATCH me/`
- `POST me/password/` (current + new; revokes every session)
**Send (create/update):** profile + consent fields; email immutable
**Returns:** Profile
**Notes:**
- every consent change is logged to the activity log (provable opt-in)
**Errors:**
- `CUSTOMERS_PASSWORD_INCORRECT` (400)
- `CUSTOMERS_PASSWORD_WEAK` (400)

### Addresses — `/api/v1/customers/me/addresses/`
**Use it when:** the address book (and checkout's address picker, next session).
**Methods:**
- `GET` + `POST` on the collection
- `PATCH` + `DELETE` on `/<id>/`
**Send (create/update):** the Address fields; default flags move atomically
**Returns:** Address | list[Address]
**Notes:**
- max 10; the first address becomes both defaults
**Errors:**
- `CUSTOMERS_ADDRESS_LIMIT_REACHED` (400)

### Wishlist — `/api/v1/customers/me/wishlist/`
**Use it when:** the wishlist screen and product-card hearts.
**Methods:**
- `GET` + `POST` (body: product id) on the collection
- `DELETE /<item_id>/`
**Send (create/update):** `product` (published product id)
**Returns:** WishlistItem | list[WishlistItem]
**Errors:**
- `CUSTOMERS_WISHLIST_DUPLICATE` (400)
- `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE` (400)

### Reviews (customer) — `/api/v1/customers/me/reviews/`
**Use it when:** "write a review" on the product page; "my reviews" in the account.
**Methods:**
- `GET` + `POST` (body: product, rating 1–5, title?, body) on the collection
- `PATCH` + `DELETE` on `/<id>/`
**Returns:** ReviewOwn | list[ReviewOwn]
**Notes:**
- one review per product; submissions enter `pending`; editing resets to `pending`
**Errors:**
- `CUSTOMERS_REVIEW_DUPLICATE` (400)
- `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE` (400)

### Activity — `/api/v1/customers/me/{activity,recently-viewed}/`
**Use it when:** page-view tracking; the "recently viewed" strip.
**Methods:**
- `POST activity/` (event_type + product/search_query; 120/minute)
- `GET recently-viewed/` (max 20 distinct products)
**Returns:** message (track) | list[RecentlyViewed]
**Errors:** none beyond `VALIDATION_ERROR`

### Public reviews — `/api/v1/customers/public/reviews/?product=<id>`
**Use it when:** the reviews section of the product page.
**Methods:**
- `GET` (PUBLIC, `storefront_read` scope, paginated)
**Returns:** list[ReviewPublic]; `meta.rating` aggregate
**Errors:** none beyond `VALIDATION_ERROR`

### Admin oversight — `/api/v1/customers/admin/…`
**Use it when:** the admin customer directory and review moderation queue.
**Methods:**
- `GET admin/` (paginated; `?q=` name/email/phone, `?status=active|blocked`)
- `GET admin/<id>/`, `GET admin/<id>/activity/` (paginated)
- `POST admin/<id>/block/` (reason required) and `POST admin/<id>/restore/`
- `GET admin/reviews/` (paginated; `?status=`, default pending) and `POST admin/reviews/<id>/moderate/` (approve + note?)
**Returns:** CustomerAdminRow/Detail | ActivityEventAdmin | ReviewModeration
**Notes:**
- block revokes every customer session; block/restore/moderation are audited
**Errors:**
- `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED` / `CUSTOMERS_CUSTOMER_NOT_BLOCKED` (400)
- `CUSTOMERS_REVIEW_STATUS_INVALID` (400)

## 7. Flows
- **Register & sign in:** register → login (tokens + profile) → shop; failures: weak password, duplicate email, lockout, blocked.
- **Manage identity:** profile PATCH (consents logged) → address book with defaults → password change (all sessions revoked; log in again).
- **Wishlist:** product card → `POST me/wishlist/` → wishlist screen → remove or jump to product.
- **Review:** product page → submit (pending) → staff moderates → published appears on `public/reviews/`; edit resets to pending.
- **Admin oversight:** search directory → detail (profile, addresses, activity) → block/restore with reason.

## 8. Gaps
- No email verification or password reset — no outbound email channel exists yet; accounts are live immediately (concept open question).
- No OAuth/social login; no anonymous (pre-login) activity tracking.
- Production refresh-cookie transport not configured — development returns the refresh token in the body.
- The `staff` authority tier is locked out of admin oversight (interim `is_staff` gate — project-wide known limitation).
- Public review list has no sort/filter params beyond `product`.

## Inventory

## 1. Module
- Name: inventory — no endpoint changes this session
- Base path: `/api/v1/inventory/`
- Auth: unchanged

## 2. Conventions
- Unchanged.

## 3. Models
- No model changes. `DATA_CONTRACT.md` 1.2.0 records the customers app's inbound FKs to `Product` (WishlistItem CASCADE, Review PROTECT, ActivityEvent SET_NULL).

## 4. Enums
- No changes.

## 5. Dependency order
- Unchanged.

## 6. Endpoints
- No endpoints added, changed, or retired this session.

## 7. Flows
- Product-page flows now plug in the customers app's public reviews endpoint and review box (cross-app: customers).

## 8. Gaps
- A product with reviews can no longer be hard-deleted (PROTECT) — consistent with the existing "drafts only" delete rule, now also DB-enforced from the reviews side.
