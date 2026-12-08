# Session 20260926_2204 — authenticate, company, core, customers, inventory, orders

Branch: `fix/storefront_contract_fixes_20260926_2204`
Scope: Phase 1 of the storefront-requests track (ROADMAP.md §18): the contract fixes the storefront reported (0.1, 0.2, 0.4, 0.5, 0.6, 0.7, 5.8). Public reads ignore a sent token; hidden brands and categories leave the storefront, wishlist and recently viewed; search is typo-tolerant; the empty company profile and empty cart have their full shapes; the customer's order timeline no longer names staff users.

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none

## Company

## 1. Module

- Name: Company
- Base path: `/api/v1/company/`
- Auth: public endpoints ignore a sent Bearer token (a shopper's or an expired one); admin endpoints unchanged.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: the public profile and media never return 401, whatever token is sent.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

**CompanyPublic** — unchanged shape
- Before the profile is first saved, every field is present: `name` is `"Microworld"`, other text `""`, `latitude`/`longitude` and every `media` path `null`, `hours` `[]`, `is_open_now` `null`.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Store profile (public) — `/api/v1/company/public/profile/`

**Use it when:** every storefront page shell (header, footer) and the about/contact page.
**Methods:**
- `GET /api/v1/company/public/profile/`
**Send (create/update):** none
**Returns:** CompanyPublic
**Notes:**
- A sent token is ignored, never refused.
- The full shape is returned before the first save.
**Errors:**
- none

### Media files — `/api/v1/company/media/<field>/`

**Use it when:** rendering the logos and hero the profile's `media` map references.
**Methods:**
- `GET /api/v1/company/media/<field>/`
**Send (create/update):** none
**Returns:** raw image bytes
**Notes:**
- A sent token is ignored, never refused.
**Errors:**
- `NOT_FOUND` (404) — unknown field, or no image set.

## 7. Flows

**Render the page shell**
1. `GET /api/v1/company/public/profile/` with or without the shopper's token → CompanyPublic, full shape from the first request.

## 8. Gaps

- none

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: project-wide rule stated: a public endpoint ignores whatever token it is sent.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: no public endpoint returns 401 or 403.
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

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
- Auth: the public review list ignores a sent token; self-service and admin unchanged.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: the public review list never returns 401, whatever token is sent.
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

### Public product reviews — `/api/v1/customers/public/reviews/`

**Use it when:** the review list on a product page.
**Methods:**
- `GET /api/v1/customers/public/reviews/?product=<uuid>`
**Send (create/update):** none
**Returns:** list[ReviewPublic]
**Notes:**
- A sent token is ignored, never refused.
**Errors:**
- `VALIDATION_ERROR` (400) — `product` is not a UUID.

### Wishlist — `/api/v1/customers/me/wishlist/`

**Use it when:** the wishlist grid.
**Methods:**
- `GET /api/v1/customers/me/wishlist/`
**Send (create/update):** none
**Returns:** list[WishlistItem]
**Notes:**
- Lists only products still on the storefront (published, active brand, active category).
- A hidden item is kept and reappears if its product returns.
**Errors:**
- none

### Recently viewed — `/api/v1/customers/me/recently-viewed/`

**Use it when:** the recently-viewed strip.
**Methods:**
- `GET /api/v1/customers/me/recently-viewed/`
**Send (create/update):** none
**Returns:** list[RecentlyViewed]
**Notes:**
- Lists only products still on the storefront (published, active brand, active category).
**Errors:**
- none

## 7. Flows

**Wishlist grid**
1. `GET /api/v1/customers/me/wishlist/` → only products still on sale; every card links to a live product page.

## 8. Gaps

- none

## Inventory

## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
- Auth: public storefront endpoints ignore a sent Bearer token; the image and logo streams still recognise a staff session for previews.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: the public endpoints never return 401 or 403, whatever token is sent.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: `q` on the public listing matches substrings first and, when nothing matches, product or brand names by typo-tolerant similarity. `ordering` absent means `newest`, except that typo-tolerant results come best match first.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Storefront product listing — `/api/v1/inventory/public/products/`

**Use it when:** category listings and search results.
**Methods:**
- `GET /api/v1/inventory/public/products/`
**Send (create/update):** none
**Returns:** list[ProductCard]
**Notes:**
- Only products under an active brand and an active category are listed, and brand facets follow.
- `q` falls back to a typo-tolerant match when no substring matches (`thinkpda` → ThinkPad).
- A sent token is ignored.
**Errors:**
- `VALIDATION_ERROR` (400) — unchanged causes.

### Storefront product detail and view beacon — `/api/v1/inventory/public/products/<slug>/`

**Use it when:** the product page and its view count.
**Methods:**
- `GET /api/v1/inventory/public/products/<slug>/`
- `POST /api/v1/inventory/public/products/<slug>/view/`
**Send (create/update):** none
**Returns:** ProductDetailPublic
**Notes:**
- A product under an inactive brand or category is 404; `related` follows the same rule.
- A sent token is ignored.
**Errors:**
- `NOT_FOUND` (404) — no such product on the storefront.

### Search autocomplete — `/api/v1/inventory/public/search/autocomplete/`

**Use it when:** the search box suggestions.
**Methods:**
- `GET /api/v1/inventory/public/search/autocomplete/?q=<term>`
**Send (create/update):** none
**Returns:** list of name strings
**Notes:**
- With no substring match, the closest names by typo-tolerant match, best first.
- A sent token is ignored.
**Errors:**
- none

### Navigation, brands and media — `/api/v1/inventory/public/navigation/`, `/api/v1/inventory/public/brands/`, `/api/v1/inventory/images/<id>/file/`, `/api/v1/inventory/brands/<id>/logo/`

**Use it when:** the header, the brand strip and every image.
**Methods:**
- `GET /api/v1/inventory/public/navigation/`
- `GET /api/v1/inventory/public/brands/`
- `GET /api/v1/inventory/images/<id>/file/`
- `GET /api/v1/inventory/brands/<id>/logo/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- A sent token is ignored; on the two media routes a valid staff session still previews unpublished images.
**Errors:**
- `NOT_FOUND` (404) — media routes only, unchanged causes.

## 7. Flows

**Search with a typo**
1. `GET /api/v1/inventory/public/search/autocomplete/?q=thinkpda` → `["ThinkPad X1 Carbon"]`.
2. `GET /api/v1/inventory/public/products/?q=thinkpda` → the ThinkPad card, best match first.
   - An unrelated word → an empty page.

## 8. Gaps

- The typo-tolerant fallback runs on PostgreSQL only; there is no substring-free fuzzy match on SQLite.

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

**Cart** — unchanged shape
- An empty cart's `total` is `"0.00"`.

**TimelineEntry** — unchanged shape
- On the customer's order detail a `staff` row's `actor_label` is `"Store"`; the staff order detail keeps the username.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### My order detail — `/api/v1/orders/mine/<id>/`

**Use it when:** the order detail screen and its timeline.
**Methods:**
- `GET /api/v1/orders/mine/<id>/`
**Send (create/update):** none
**Returns:** OrderDetail
**Notes:**
- A staff timeline row reads `"Store"`.
**Errors:**
- `NOT_FOUND` (404) — unchanged.

### Cart — `/api/v1/orders/cart/`

**Use it when:** the cart screen.
**Methods:**
- `GET /api/v1/orders/cart/`
**Send (create/update):** none
**Returns:** Cart
**Notes:**
- An empty cart's `total` is `"0.00"`.
**Errors:**
- none

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none
