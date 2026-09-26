# Session 20260926_1705 — core, customers, notifications, orders

Branch: `feature/customer_email_security_20260926_1705`
Scope: Phase 3 of the email and recovery track (ROADMAP.md §17). Customer email verification and the checkout gate, login codes and trusted devices, password reset, confirmed email change with "this wasn't me", account deletion, cookie transport for customer tokens, and customer-surface gap fixes.

## Core

## 1. Module

- Name: `core`
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: every `AUTHENTICATION_FAILED` (401) now carries `error.details.reason`.
- Auth failures: `AUTHENTICATION_FAILED` (401) with `details.reason` (for example `session_revoked`, `session_stale`, `account_blocked`, `token_not_valid`).
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
- Auth: public account and emailed-link endpoints; Bearer customer token on `/me/…`; Bearer staff token on `/admin/…`.

## 2. Conventions

- Response: `{ success, message, data, meta }`; empty `data` is `{}`.
- Error: `{ success: false, error: { code, message, details }, meta }`.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401, `details.reason`), `PERMISSION_DENIED` (403).
- Pagination: unchanged this session.
- IDs: UUID.
- Times: ISO 8601 UTC.
- List/search/filter/order params: admin list `?status=` other than `active`/`blocked` is a `VALIDATION_ERROR`.
- Staging/production keep the refresh token and the trusted-device secret in cookies (`microworld_customer_refresh`, `microworld_customer_device`); development returns `refresh` and `trust_token` in `data`.
- Emailed links open `/verify-email#token=…`, `/reset-password#token=…`, `/revert-email#token=…` on the storefront.

## 3. Models

**Profile** — `{ id, email, email_verified, pending_email, always_require_otp, name, phone, gender[enum], date_of_birth?, newsletter_opt_in, marketing_opt_in, preferred_channel[enum], created_at }`
- New this session: `email_verified`, `pending_email`, `always_require_otp`.

**LoginResult** — `{ access, refresh?, trust_token?, customer }`

**CodeChallenge** — `{ challenge_id, expires_at }`

**TrustedDevice** — `{ id, device_id, device_name, last_seen_at, trusted_until, created_at }`

**CustomerAdminList** — `{ id, email, email_verified, name, phone, is_active, deleted_at?, last_login_at?, created_at }`
- New this session: `email_verified`, `deleted_at`.

## 4. Enums

No enums a client sends were created or modified this session.

## 5. Dependency order

- Finishing a login on an untrusted device needs the emailed code.
- Checkout `(external module)` needs a verified email.
- Account deletion needs no open order and no money owed `(external module)`.

**Start here:** `POST /api/v1/customers/register/`.

## 6. Endpoints

### Register — `/api/v1/customers/register/`

**Use it when:** the storefront registration form.
**Methods:**
- `POST /api/v1/customers/register/`
**Send (create/update):**
- `email`, `password`, `name`, optional profile and consent fields
**Returns:** empty `data` with 202, the same body whether or not the address had an account
**Notes:**
- A new address gets a verification link; a taken one a "you already have an account" email.
**Errors:**
- `CUSTOMERS_PASSWORD_WEAK` (400)

### Login and codes — `/api/v1/customers/login/`

**Use it when:** the sign-in form and its "enter the code" step.
**Methods:**
- `POST /api/v1/customers/login/`
- `POST /api/v1/customers/login/verify/`
- `POST /api/v1/customers/login/resend/`
**Send (create/update):**
- login: `email`, `password`, `device_id`, optional `device_name`, `trust_token` (development)
- verify: `challenge_id`, `code`, `device_id`, optional `trust_device`
- resend: `challenge_id`, `device_id`
**Returns:** LoginResult; resend → empty `data` with 202
**Notes:**
- Login on an untrusted device answers 401 `CUSTOMERS_OTP_REQUIRED` with `details.challenge_id`.
**Errors:**
- `CUSTOMERS_OTP_REQUIRED` (401)
- `CUSTOMERS_OTP_INVALID` (400)
- `CUSTOMERS_CHALLENGE_INVALID` (400)
- `CUSTOMERS_OTP_RATE_LIMITED` (429)
- `CUSTOMERS_ACCOUNT_LOCKED` (429)

### Refresh and logout — `/api/v1/customers/refresh/`

**Use it when:** keeping a shopper signed in; signing out.
**Methods:**
- `POST /api/v1/customers/refresh/`
- `POST /api/v1/customers/logout/`
**Send (create/update):**
- refresh: `refresh` (development only)
**Returns:** `{ access, refresh? }`; logout → message
**Notes:**
- Staging/production read the refresh cookie and require an allowed `Origin`.
**Errors:**
- `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403)
- `CUSTOMERS_REFRESH_INVALID` (401)

### Emailed links — `/api/v1/customers/verify-email/`

**Use it when:** the pages emailed links open, and "Forgot password?".
**Methods:**
- `POST /api/v1/customers/verify-email/`
- `POST /api/v1/customers/password/reset/`
- `POST /api/v1/customers/password/reset/confirm/`
- `POST /api/v1/customers/email/revert/`
**Send (create/update):**
- verify, revert: `token`
- reset: `email`
- reset confirm: `token`, `new_password`
**Returns:** empty `data` (reset request: 202, always the same body)
**Notes:**
- Revert restores the old address, signs every device out and voids the password.
**Errors:**
- `CUSTOMERS_TOKEN_INVALID` (400)
- `CUSTOMERS_PASSWORD_WEAK` (400)
- `CUSTOMERS_EMAIL_TAKEN` (409)

### Account security — `/api/v1/customers/me/`

**Use it when:** the account screen's email, devices, code setting and deletion.
**Methods:**
- `POST /api/v1/customers/me/verify-email/resend/`
- `POST /api/v1/customers/me/email/`
- `GET /api/v1/customers/me/devices/`
- `DELETE /api/v1/customers/me/devices/<id>/`
- `POST /api/v1/customers/me/security/otp/`
- `POST /api/v1/customers/me/security/otp/confirm/`
- `POST /api/v1/customers/me/delete/`
- `POST /api/v1/customers/me/delete/confirm/`
**Send (create/update):**
- email: `new_email`, `current_password`
- otp setting: `enabled`
- delete: `password`
- confirms: `challenge_id`, `code`
**Returns:** resend → `{ email }`; email → Profile; devices → list[TrustedDevice]; otp setting and delete → CodeChallenge; otp confirm → Profile; delete confirm → message
**Notes:**
- Email change never reveals whether the address is taken.
- Deletion anonymizes the account; orders and reviews stay.
**Errors:**
- `CUSTOMERS_EMAIL_NOTHING_TO_VERIFY` (400)
- `CUSTOMERS_PASSWORD_INCORRECT` (400)
- `CUSTOMERS_DELETION_BLOCKED` (409)
- `CUSTOMERS_OTP_INVALID` (400)
- `CUSTOMERS_CHALLENGE_INVALID` (400)

### Staff wishlist read — `/api/v1/customers/admin/<id>/wishlist/`

**Use it when:** the admin customer profile's wishlist panel.
**Methods:**
- `GET /api/v1/customers/admin/<id>/wishlist/`
**Send (create/update):** none
**Returns:** list[WishlistItem]
**Errors:**
- `NOT_FOUND` (404)

### Changed — admin oversight, recently viewed, public reviews

**Use it when:** as before.
**Methods:**
- `GET /api/v1/customers/admin/`
- `POST /api/v1/customers/admin/<id>/block/`
- `POST /api/v1/customers/admin/<id>/restore/`
- `GET /api/v1/customers/me/recently-viewed/`
- `GET /api/v1/customers/public/reviews/`
**Send (create/update):** none
**Returns:** unchanged shapes (admin rows gain two fields)
**Notes:**
- Unpublished products drop out of recently-viewed and the public reviews.
**Errors:**
- `CUSTOMERS_CUSTOMER_DELETED` (409) — block or restore of a deleted account.
- `VALIDATION_ERROR` (400) — bad `?status=` on the admin list.

## 7. Flows

**Register, verify and sign in**
1. `POST /api/v1/customers/register/` → 202.
2. `/verify-email#token=<t>` → `POST /api/v1/customers/verify-email/`.
3. `POST /api/v1/customers/login/` → 401 `CUSTOMERS_OTP_REQUIRED` `{ challenge_id }`.
4. `POST /api/v1/customers/login/verify/` `{ challenge_id, code, device_id, trust_device }` → LoginResult.
   - `CUSTOMERS_CHALLENGE_INVALID` → back to step 3.

**Forgot password**
1. `POST /api/v1/customers/password/reset/` → 202.
2. `POST /api/v1/customers/password/reset/confirm/` `{ token, new_password }` → 200.
   - `CUSTOMERS_TOKEN_INVALID` → request a new link.

**Delete my account**
1. `POST /api/v1/customers/me/delete/` `{ password }` → `{ challenge_id }`.
   - `CUSTOMERS_DELETION_BLOCKED` → show `details.order_numbers`.
2. `POST /api/v1/customers/me/delete/confirm/` `{ challenge_id, code }` → 200.

## 8. Gaps

- Cookie transport requires the storefront and the API to share a registrable domain.
- Non-browser production clients have no refresh or trusted-device transport.
- Deletion keeps orders' shipping snapshots.

## Notifications

## 1. Module

- Name: Notifications
- Base path: `/api/v1/notifications/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added, changed, or retired this session. The delivery log now also shows the customer security mail (template keys starting `customer.`).

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.

## Orders

## 1. Module

- Name: Orders
- Base path: `/api/v1/orders/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- An order needs a customer with a verified email `(external module)`.

**Start here:** unchanged.

## 6. Endpoints

### Checkout — `/api/v1/orders/checkout/`

**Use it when:** the checkout screen's place-order action.
**Methods:**
- `POST /api/v1/orders/checkout/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Refused before the cart is read when the customer's email is not verified.
**Errors:**
- `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` (403)

## 7. Flows

**Checkout with an unverified email**
1. `POST /api/v1/orders/checkout/` → 403 `ORDERS_CHECKOUT_EMAIL_UNVERIFIED`.
2. `POST /api/v1/customers/me/verify-email/resend/` → the link → `POST /api/v1/customers/verify-email/`.
3. `POST /api/v1/orders/checkout/` again → 201.

## 8. Gaps

- None new.
