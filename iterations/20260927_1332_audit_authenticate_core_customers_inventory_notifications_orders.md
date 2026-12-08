# Session 20260927_1332 — audit, authenticate, core, customers, inventory, notifications, orders

Branch: `fix/security_hardening_20260927_1332`
Scope: Batch A of the 2026-09-27 code audit — security and correctness fixes with no response-shape change. Input that used to crash with a 500 now answers the documented 400; hidden products follow the storefront visibility rule everywhere; shopper sessions honour their 7-day absolute limit; security email is sent before marketing email.

## Audit

## 1. Module

- Name: Audit
- Base path: `/api/v1/audit/`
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

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Authenticate

## 1. Module

- Name: Authenticate
- Base path: `/api/v1/auth/`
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

### Sign in — `/api/v1/auth/login/`

**Use it when:** the staff login form.
**Methods:**
- `POST /api/v1/auth/login/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Only live sessions count toward the device limit; an expired session no longer blocks a new device.
- A body that is not a JSON object, or a non-text `username`, is refused with `VALIDATION_ERROR` instead of a 500.
**Errors:**
- `VALIDATION_ERROR` (400) — malformed body (previously a 500).

### Refresh — `/api/v1/auth/refresh/`

**Use it when:** renewing the access token.
**Methods:**
- `POST /api/v1/auth/refresh/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- A refused refresh (session expired, user blocked, password changed) now leaves the session revoked.
**Errors:**
- none new

### Session lists — `/api/v1/auth/sessions/`, `/api/v1/auth/users/<user_id>/sessions/`

**Use it when:** "Your devices" and the superadmin's view of an account's devices.
**Methods:**
- `GET /api/v1/auth/sessions/`
- `GET /api/v1/auth/users/<user_id>/sessions/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- Only live sessions are listed; expired ones are left out.
**Errors:**
- none new

### Create account — `/api/v1/auth/users/`

**Use it when:** the superadmin adds an admin.
**Methods:**
- `POST /api/v1/auth/users/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — `username` breaks the format rule (previously a 500).

### Password reset request — `/api/v1/auth/password/reset/`

**Use it when:** "Forgot password" on the staff portal.
**Methods:**
- `POST /api/v1/auth/password/reset/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — body is not a JSON object (previously a 500).

## 7. Flows

No flows changed this session.

## 8. Gaps

- The forced password change and superadmin MFA are still reported to the client, not enforced by the API (deferred to Batch B, needs approval).

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: an unrouted URL, or an error raised outside a DRF view, now answers the standard error envelope (`NOT_FOUND` 404, `INTERNAL_SERVER_ERROR` 500) instead of an HTML page.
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

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- A 400 or 403 raised outside DRF (for example a disallowed Host header) is still Django's HTML page.

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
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

### Refresh — `/api/v1/customers/refresh/`

**Use it when:** renewing the shopper's access token.
**Methods:**
- `POST /api/v1/customers/refresh/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- The 7-day absolute limit counts from sign-in; refreshing no longer extends it. After 7 days the shopper signs in again.
**Errors:**
- `CUSTOMERS_REFRESH_INVALID` (401) — now also returned once 7 days have passed since sign-in.

### Wishlist and recently viewed — `/api/v1/customers/me/wishlist/`, `/api/v1/customers/me/recently-viewed/`

**Use it when:** the wishlist page and the "recently viewed" strip.
**Methods:**
- `GET /api/v1/customers/me/wishlist/`
- `POST /api/v1/customers/me/wishlist/`
- `GET /api/v1/customers/me/recently-viewed/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Products under an inactive department are hidden, like the storefront.
**Errors:**
- `CUSTOMERS_WISHLIST_DUPLICATE` (400) — now also for two identical saves at the same moment (previously a 500).

### Submit review — `/api/v1/customers/me/reviews/`

**Use it when:** the review form.
**Methods:**
- `POST /api/v1/customers/me/reviews/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `CUSTOMERS_REVIEW_DUPLICATE` (400) — now also for two identical submissions at the same moment (previously a 500).

### Password reset request — `/api/v1/customers/password/reset/`

**Use it when:** "Forgot password" on the storefront.
**Methods:**
- `POST /api/v1/customers/password/reset/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — body is not a JSON object (previously a 500).

## 7. Flows

No flows changed this session.

## 8. Gaps

- Some signed-in shopper endpoints (wishlist add, review submit, stock alerts, staff restore) still answer a JSON array body with a 500.

## Inventory

## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params:
  - `values` accepts at most 50 ids.
  - `q` accepts at most 200 characters.
  - Text parameters must not contain NUL characters.
  - Price and attribute bounds must be finite and within the stored field's range.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Storefront catalogue — `/api/v1/inventory/public/`

**Use it when:** product listing, search box suggestions, product page, view beacon.
**Methods:**
- `GET /api/v1/inventory/public/products/`
- `GET /api/v1/inventory/public/search/autocomplete/`
- `GET /api/v1/inventory/public/products/<slug>/`
- `POST /api/v1/inventory/public/products/<slug>/view/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- A product under an inactive department is hidden from every storefront read and answers 404 on detail and view.
- Input bounds as listed under Conventions.
**Errors:**
- `VALIDATION_ERROR` (400) — `values` over 50 ids, `q` over 200 characters, a NUL character, or a non-finite or out-of-range price/attribute bound (previously 500 for the last two).

### Product image file — `/api/v1/inventory/images/<pk>/file/`

**Use it when:** rendering product images.
**Methods:**
- `GET /api/v1/inventory/images/<pk>/file/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- Anonymous callers get 404 unless the storefront shows the product; staff preview unchanged.
**Errors:**
- none new

### Image uploads — products, brands, categories

**Use it when:** uploading a product image, brand logo or category image.
**Methods:**
- `POST /api/v1/inventory/products/<pk>/images/`
- `POST /api/v1/inventory/brands/`
- `PATCH /api/v1/inventory/brands/<pk>/`
- `POST /api/v1/inventory/categories/`
- `PATCH /api/v1/inventory/categories/<pk>/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — image over 40 megapixels.

### Variants — `/api/v1/inventory/products/<pk>/variants/`, `/api/v1/inventory/variants/<pk>/`

**Use it when:** adding or editing a variant.
**Methods:**
- `POST /api/v1/inventory/products/<pk>/variants/`
- `PATCH /api/v1/inventory/variants/<pk>/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- `sku` is uppercased before its uniqueness check.
- A variant with coordinates can now be added beside one without.
**Errors:**
- `VALIDATION_ERROR` (400) — `sku` matches an existing one ignoring case (previously a 500).
- `INVENTORY_VARIANT_COORDINATES_TAKEN` (400) — a second variant without coordinates (previously a 500).

### Staff list filters and attribute links

**Use it when:** the admin product list, the attribute pages, setting a product's attributes.
**Methods:**
- `GET /api/v1/inventory/products/`
- `GET /api/v1/inventory/attributes/`
- `GET /api/v1/inventory/attribute-values/`
- `PUT /api/v1/inventory/products/<pk>/attributes/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — a filter id or `attribute_value_ids` element that is not a UUID (previously a 500).

## 7. Flows

No flows changed this session.

## 8. Gaps

- A category under an inactive parent category stays public; the data contract does not say otherwise.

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

### Announcements — `/api/v1/notifications/admin/announcements/`

**Use it when:** sending a newsletter and watching its progress.
**Methods:**
- `GET /api/v1/notifications/admin/announcements/`
- `POST /api/v1/notifications/admin/announcements/`
- `GET /api/v1/notifications/admin/announcements/<pk>/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Sending is paced: account and order email always goes first, and the audience is queued in steps as the worker catches up.
- A recipient whose stored address is undeliverable is skipped, so `queued_count` can end below `audience_size`.
- An email cancelled while being sent stays counted as cancelled.
**Errors:**
- none new

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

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

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.
