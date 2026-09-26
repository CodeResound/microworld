# Session 20260927_0110 — core, customers, inventory, orders

Branch: `feature/storefront_account_reviews_20260927_0110`
Scope: Phase 5 of the storefront-requests track (ROADMAP.md §18): signed-in sessions, the lock's end time, review sort/filter/breakdown and verified buyers, `?product=` lookups, and the wishlist per variant (storefront 1.2, 1.6, 6.1–6.6).

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none — orders now tells customers which reviewers hold a delivered order; nothing changes on the orders endpoints.

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: `CUSTOMERS_ACCOUNT_LOCKED` (429) now carries `error.details.locked_until` (ISO 8601 UTC).
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: public reviews take `ordering` (`newest` | `highest` | `lowest`) and `rating` (1–5); my reviews and my wishlist take `product`.

## 3. Models

**Session** — `{ id, device_name, signed_in_at, last_used_at, is_current }`
- New. `id` changes whenever the session refreshes.

**ReviewPublic** — gains `is_verified_purchase`.

**ReviewPublic list meta** — `rating: { average?, count, breakdown }`
- `breakdown` is new: `{ "5": n, "4": n, "3": n, "2": n, "1": n }`, every key present.

**WishlistItem** — `{ id, product:ProductCard, variant?, created_at }`
- `variant` is new: the saved variant's id, or null.

## 4. Enums

- Public review list ordering: newest | highest | lowest

## 5. Dependency order

- A `Session` needs a signed-in customer.

**Start here:** unchanged.

## 6. Endpoints

### Signed-in sessions — `/api/v1/customers/me/sessions/`

**Use it when:** the account screen's list of devices signed in, with sign-out.
**Methods:**
- `GET /api/v1/customers/me/sessions/`
- `DELETE /api/v1/customers/me/sessions/<id>/`
- `POST /api/v1/customers/me/sessions/revoke-others/`
**Send (create/update):** none
**Returns:** list[Session] | message-only | `{ revoked }`
**Notes:**
- Signing out the current session is a logout; the refresh cookie is cleared.
- Trusted devices are not forgotten.
**Errors:**
- `NOT_FOUND` (404) — no live session with that id belongs to the caller.

### Public product reviews — `/api/v1/customers/public/reviews/`

**Use it when:** the product page's review list, star summary and bars.
**Methods:**
- `GET /api/v1/customers/public/reviews/?product=<uuid>`
**Send (create/update):** none
**Returns:** list[ReviewPublic] with `meta.rating`
**Notes:**
- `ordering` sorts by rating either way; `rating` shows one star rating; the summary always covers every published review.
**Errors:**
- `VALIDATION_ERROR` (400) — an unknown `ordering` or a `rating` outside 1–5, besides a bad `product`.

### Wishlist and my reviews — `/api/v1/customers/me/wishlist/`, `/api/v1/customers/me/reviews/`

**Use it when:** setting the product page's heart and "your review" box, and saving a variant.
**Methods:**
- `GET /api/v1/customers/me/wishlist/?product=<uuid>`
- `POST /api/v1/customers/me/wishlist/`
- `GET /api/v1/customers/me/reviews/?product=<uuid>`
**Send (create/update):**
- wishlist add: `product`, optional `variant`
**Returns:** list[WishlistItem] | WishlistItem | list[ReviewOwn]
**Notes:**
- The product-level entry and each variant entry are separate.
**Errors:**
- `CUSTOMERS_WISHLIST_VARIANT_INVALID` (400) — the variant is not an active variant of the product.
- `VALIDATION_ERROR` (400) — `product` or `variant` is not a UUID.

## 7. Flows

**Sign out a lost phone**
1. `GET /api/v1/customers/me/sessions/` → the list; the phone's row has `is_current: false`.
2. `DELETE /api/v1/customers/me/sessions/<id>/` → "Signed out."; the phone's next call gets 401.
   - `NOT_FOUND` → it already ended; refresh the list.

**Read reviews**
1. `GET /api/v1/customers/public/reviews/?product=<id>` → reviews with "Verified buyer" flags; `meta.rating.breakdown` draws the bars.
2. Tap the 5-star bar → `…&rating=5`.

## 8. Gaps

- Verified buyer means a delivered order holds the product; a returned order does not count.
