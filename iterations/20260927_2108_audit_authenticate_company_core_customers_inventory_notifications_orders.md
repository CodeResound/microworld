# Session 20260927_2108 — audit, authenticate, company, core, customers, inventory, notifications, orders

Branch: `fix/audit_remaining_20260927_2108`
Scope: the remaining findings of the 2026-09-27 code audit (Batch C indexes and purges, the open bug list, per-app redundancy) and four owner decisions: a 7-day return window, `expected_total` required at checkout, refunds capped at the net paid, and the email-revert link lapsing once the change is settled.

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
- List/search/filter/order params: `fiscal_year` must name consecutive years, e.g. `2082/83`; otherwise `VALIDATION_ERROR` (400).

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Audit log — `/api/v1/audit/events/`

**Use it when:** the audit log screen with a fiscal-year filter.
**Methods:**
- `GET /api/v1/audit/events/`
**Send (create/update):** none
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — `fiscal_year` whose second part is not the next year.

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
- A login refused for the device limit no longer spends the backup code it carried.
- Concurrent logins respect the device limit and the MFA lock.
**Errors:** none

### Create account — `/api/v1/auth/users/`

**Use it when:** the superadmin adds an admin with a chosen password.
**Methods:**
- `POST /api/v1/auth/users/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `AUTH_PASSWORD_WEAK` (400) — the supplied password fails the strength rules (`details.password`).

### Revoke own sessions — `/api/v1/auth/sessions/revoke/`

**Use it when:** "Sign out other devices" and "Sign out this device".
**Methods:**
- `POST /api/v1/auth/sessions/revoke/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- The refresh cookie is cleared only when the calling session itself was revoked.
**Errors:** none

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Company

## 1. Module

- Name: Company
- Base path: `/api/v1/company/`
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

### Store settings — `/api/v1/company/admin/profile/`, `/api/v1/company/admin/hours/`

**Use it when:** the store-settings form and the opening-hours editor.
**Methods:**
- `PATCH /api/v1/company/admin/profile/`
- `PUT /api/v1/company/admin/hours/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Only the fields sent are written; two saves at once no longer overwrite each other or fail.
**Errors:** none

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error:
  - A body that cannot be parsed answers `MALFORMED_REQUEST` (400), an unsupported content type `UNSUPPORTED_MEDIA_TYPE` (415), an unacceptable `Accept` `NOT_ACCEPTABLE` (406), each with a fixed message (was the code `ERROR` with the parser's text).
  - A 400 or 403 raised outside DRF answers the JSON envelope (`BAD_REQUEST`, `PERMISSION_DENIED`).
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: `fiscal_year` must name consecutive years, e.g. `2082/83`; otherwise `VALIDATION_ERROR` (400).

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

### Sign in and verify code — `/api/v1/customers/login/`, `/api/v1/customers/login/verify/`

**Use it when:** the storefront login form and the code-entry step.
**Methods:**
- `POST /api/v1/customers/login/`
- `POST /api/v1/customers/login/verify/`
**Send (create/update):** unchanged (JSON bodies only)
**Returns:** unchanged
**Notes:**
- Only `application/json` bodies are accepted.
- In staging and production the request's `Origin` must be an allowed storefront origin.
**Errors:**
- `UNSUPPORTED_MEDIA_TYPE` (415) — a form-encoded body.
- `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403) — missing or unknown `Origin` (staging/production).
- `CUSTOMERS_SESSION_CONFLICT` (409) — another sign-in on the same device raced this one twice; retry.

### Refresh — `/api/v1/customers/refresh/`

**Use it when:** renewing the shopper's access token.
**Methods:**
- `POST /api/v1/customers/refresh/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Only a token already rotated counts as reuse; a logged-out, evicted or expired one is simply invalid.
**Errors:**
- `CUSTOMERS_REFRESH_INVALID` (401) — now also for logged-out, evicted or expired tokens (was `CUSTOMERS_REFRESH_REUSED`).

### Wishlist, reviews, stock alerts, activity — `/api/v1/customers/me/…`

**Use it when:** saving a product, reviewing, "notify me", and page-view tracking.
**Methods:**
- `POST /api/v1/customers/me/wishlist/`
- `POST /api/v1/customers/me/reviews/`
- `POST /api/v1/customers/me/stock-alerts/`
- `POST /api/v1/customers/me/activity/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Only products the storefront shows (published, active brand, category and department) are accepted.
**Errors:**
- `VALIDATION_ERROR` (400) — a body that is not a JSON object (was a 500).

### Profile and addresses — `/api/v1/customers/me/`, `/api/v1/customers/me/addresses/`

**Use it when:** the account page and the address book.
**Methods:**
- `PATCH /api/v1/customers/me/`
- `POST /api/v1/customers/me/addresses/`
- `PATCH /api/v1/customers/me/addresses/<pk>/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Two address writes at once keep the limit and a single default.
**Errors:** none

### Revert email change — `/api/v1/customers/email/revert/`

**Use it when:** the "this wasn't me" link in the old-address email.
**Methods:**
- `POST /api/v1/customers/email/revert/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- The link stops working once the new address is verified and the password has been changed since the email change.
**Errors:**
- `CUSTOMERS_TOKEN_INVALID` (400) — now also once the change is settled.

### Confirm account deletion — `/api/v1/customers/me/delete/confirm/`

**Use it when:** the final step of deleting the account.
**Methods:**
- `POST /api/v1/customers/me/delete/confirm/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Open orders are re-checked under the same lock checkout takes, so an order placed at the same moment blocks the deletion.
**Errors:** none

### Review moderation — `/api/v1/customers/admin/reviews/`

**Use it when:** the review moderation queue.
**Methods:**
- `GET /api/v1/customers/admin/reviews/`
- `POST /api/v1/customers/admin/reviews/<pk>/moderate/`
**Send (create/update):**
- moderate: `expected_updated_at` (required, new) — the review's `updated_at` as the queue showed it
**Returns:** queue rows gain `updated_at`
**Errors:**
- `CUSTOMERS_REVIEW_CHANGED` (409) — the review was edited since the moderator loaded it; reload and decide again.

### Customer admin — `/api/v1/customers/admin/`

**Use it when:** the staff customer list and restoring a blocked account.
**Methods:**
- `GET /api/v1/customers/admin/`
- `POST /api/v1/customers/admin/<pk>/restore/`
**Send (create/update):**
- restore: `reason` at most 255 characters
**Returns:** unchanged
**Notes:**
- The "blocked" filter no longer includes deleted accounts.
**Errors:**
- `VALIDATION_ERROR` (400) — `reason` too long or the body not an object.

## 7. Flows

**Moderating an edited review**
1. `GET admin/reviews/` → rows with `updated_at`.
2. `POST admin/reviews/<pk>/moderate/` with the row's `updated_at` as `expected_updated_at`.
   - `CUSTOMERS_REVIEW_CHANGED` (409): reload the queue, read the new text, decide again.

## 8. Gaps

- The 90-day retention of expired customer sessions is an implementation choice awaiting owner confirmation.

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
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Storefront listing — `/api/v1/inventory/public/products/`

**Use it when:** the product listing and search results.
**Methods:**
- `GET /api/v1/inventory/public/products/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- A request carrying `q` also counts against the search limit.
- Tags match only real tag text (`q=[` matches nothing).
**Errors:**
- `VALIDATION_ERROR` (400) — a boolean flag other than `true`/`false`/`1`/`0`.

### Public media — images, brand logos, category images

**Use it when:** every product, brand and category picture.
**Methods:**
- `GET /api/v1/inventory/images/<pk>/file/`
- `GET /api/v1/inventory/brands/<pk>/logo/`
- `GET /api/v1/inventory/categories/<pk>/image/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- Own throttle bucket (600/minute per IP), separate from page reads.
- Staff previews of hidden items are sent `Cache-Control: private, no-store`.
**Errors:** none

### Uploads — product images, brand logos, category images

**Use it when:** any image upload in the admin portal.
**Methods:**
- `POST /api/v1/inventory/products/<pk>/images/`
- `POST /api/v1/inventory/brands/`
- `PATCH /api/v1/inventory/brands/<pk>/`
- `POST /api/v1/inventory/categories/`
- `PATCH /api/v1/inventory/categories/<pk>/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Stored files have their metadata (GPS, device) removed and a generated name with the detected extension.
**Errors:** none

### Categories and attributes — edits

**Use it when:** restructuring the category tree and editing attributes.
**Methods:**
- `PATCH /api/v1/inventory/categories/<pk>/`
- `PATCH /api/v1/inventory/attributes/<pk>/`
- `PATCH /api/v1/inventory/attribute-values/<pk>/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- A move counts the moved category's own depth of children.
**Errors:**
- `INVENTORY_CATEGORY_TREE_INVALID` (400) — the move exceeds three levels, or a category with children changes department.
- `INVENTORY_ATTRIBUTE_IN_USE` (409) — `product_type` or `is_variant_axis` changed while in use.
- `INVENTORY_ATTRIBUTE_VALUE_IN_USE` (409) — moving a value that is in use to another attribute.

### Products and variants — writes

**Use it when:** editing products and variants.
**Methods:**
- `PATCH /api/v1/inventory/products/<pk>/`
- `DELETE /api/v1/inventory/products/<pk>/`
- `PUT /api/v1/inventory/products/<pk>/attributes/`
- `POST /api/v1/inventory/products/<pk>/related/`
- `POST /api/v1/inventory/products/<pk>/variants/`
- `PATCH /api/v1/inventory/variants/<pk>/`
- `DELETE /api/v1/inventory/variants/<pk>/`
- `DELETE /api/v1/inventory/images/<pk>/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Changing a product's type removes its attribute links of the old type.
- Deleting a variant deletes its images with their files; the primary image moves.
**Errors:**
- `INVENTORY_PRODUCT_PUBLISH_BLOCKED` (400) — a published product would be left with no active variant or no image.
- `INVENTORY_PRODUCT_DELETE_BLOCKED` (400) — a draft still referenced elsewhere.
- `VALIDATION_ERROR` (400) — a body that is not an object, a missing or malformed `to_product` (was 404), or a SKU taken at the same moment.

### Staff lists — `/api/v1/inventory/products/`, `/api/v1/inventory/variants/`

**Use it when:** the admin product and variant lists.
**Methods:**
- `GET /api/v1/inventory/products/`
- `GET /api/v1/inventory/variants/`
**Send (create/update):** none
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — NUL characters in `q` or `status`, or an unknown `featured` value.

## 7. Flows

No flows changed this session.

## 8. Gaps

- Images uploaded before this session keep their metadata; only new uploads are stripped.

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
- List/search/filter/order params: `fiscal_year` must name consecutive years, e.g. `2082/83`; otherwise `VALIDATION_ERROR` (400).

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Delivery log — `/api/v1/notifications/admin/emails/`

**Use it when:** the email delivery log with a fiscal-year filter.
**Methods:**
- `GET /api/v1/notifications/admin/emails/`
**Send (create/update):** none
**Returns:** unchanged
**Errors:**
- `VALIDATION_ERROR` (400) — `fiscal_year` whose second part is not the next year.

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

### Checkout — `/api/v1/orders/checkout/`

**Use it when:** placing the order from the cart.
**Methods:**
- `POST /api/v1/orders/checkout/`
**Send (create/update):**
- `expected_total` (required, was optional) — the cart total shown to the shopper
**Returns:** unchanged
**Notes:**
- Only the ordered lines leave the cart; a line added in another tab meanwhile stays.
- Products off the storefront (inactive brand, category or department) cannot be ordered.
**Errors:**
- `VALIDATION_ERROR` (400) — `expected_total` missing.
- `ORDERS_PLACE_CUSTOMER_INACTIVE` (400) — the account was blocked or deleted while the request ran.

### Return request — `/api/v1/orders/mine/<pk>/return/`

**Use it when:** the "Return this order" button.
**Methods:**
- `POST /api/v1/orders/mine/<pk>/return/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Allowed only within 7 days of delivery.
**Errors:**
- `ORDERS_RETURN_WINDOW_CLOSED` (400) — more than 7 days since delivery.

### Cart — `/api/v1/orders/cart/`

**Use it when:** the cart page.
**Methods:**
- `GET /api/v1/orders/cart/`
- `POST /api/v1/orders/cart/items/`
- `PATCH /api/v1/orders/cart/items/<pk>/`
- `POST /api/v1/orders/mine/<pk>/reorder/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- `unavailable_reason` `unpublished` also covers an inactive brand, category or department.
**Errors:**
- `ORDERS_CART_ITEM_UNAVAILABLE` (400) — now always carries `details.sku`.
- `NOT_FOUND` (404) — the line was removed by a checkout that just ran (was a 500).

### Staff orders — `/api/v1/orders/admin/`

**Use it when:** phone and walk-in orders, the order queue, and recording payments.
**Methods:**
- `GET /api/v1/orders/admin/`
- `POST /api/v1/orders/admin/`
- `POST /api/v1/orders/admin/<pk>/payments/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Errors:**
- `ORDERS_PLACE_CUSTOMER_INACTIVE` (400) — ordering for a blocked or deleted customer.
- `ORDERS_PAYMENT_AMOUNT_INVALID` (400) — an unlinked refund above the net paid, or a positive amount on a cancelled or returned order.

### Reports and my orders — query validation

**Use it when:** the report screens and the shopper's order history.
**Methods:**
- `GET /api/v1/orders/mine/`
- `GET /api/v1/orders/admin/reports/trading/`
- `GET /api/v1/orders/admin/reports/top-sellers/`
- `GET /api/v1/orders/admin/reports/summary/`
- `GET /api/v1/orders/admin/reports/products/`
- `GET /api/v1/orders/admin/reports/brands/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- The validation message text changed; `details` keys are unchanged.
- `fiscal_year` must name consecutive years, e.g. `2082/83`; otherwise `VALIDATION_ERROR` (400).
**Errors:** none

## 7. Flows

**Checkout with a price check**
1. `GET cart/` → `total`.
2. `POST checkout/` with `address` and `expected_total` = that total.
   - `ORDERS_CHECKOUT_PRICE_CHANGED` (409): show `details.current_total`, ask to confirm, retry with it.
   - `VALIDATION_ERROR` (400) on `expected_total`: the client omitted it; always send it.

## 8. Gaps

- The order detail does not expose a `returnable_until`; a client computes it from the delivery date.
