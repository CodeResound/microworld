# Session 20260926_1927 — audit, authenticate, company, core, customers, inventory, orders

Branch: `fix/documented_gaps_batch_20260926_1927`
Scope: Phase 7 of the email and recovery track (ROADMAP.md §17). Documented gaps closed: company images can be cleared and old files are deleted, public storefront JSON is briefly cacheable, numeric attribute ranges on the listing, audit `source` on every event, dead error codes and stale notes retired; the gaps that stay say why.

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

**AuditEvent** — unchanged shape
- `source` is now set on every new event: the dotted path of the function that emitted it, e.g. `inventory.services.publish_product`. Older events mostly carry `""`.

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

- `source` is empty on events from before this session.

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

No endpoints were added, changed, or retired this session. Three error codes that were declared but never returned or documented were removed: `AUTH_PASSWORD_CHANGE_REQUIRED`, `AUTH_SESSION_REVOKED`, `AUTH_FORBIDDEN_HIERARCHY`.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.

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
- The public profile carries `Cache-Control: public, max-age=60` on success.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Store profile (admin) — `/api/v1/company/admin/profile/`

**Use it when:** the store-settings screen's image slots.
**Methods:**
- `PATCH /api/v1/company/admin/profile/`
**Send (create/update):**
- `logo_light`, `logo_dark` or `hero_image` as `null` in a JSON body clears that image
**Returns:** CompanyAdmin (unchanged)
**Notes:**
- A cleared or replaced image file is deleted from storage.
**Errors:**
- none new.

### Store profile (public) — `/api/v1/company/public/profile/`

**Use it when:** as before.
**Methods:**
- `GET /api/v1/company/public/profile/`
**Send (create/update):** none
**Returns:** CompanyPublic (unchanged)
**Notes:**
- Successful responses may be cached for 60 seconds.
**Errors:**
- none new.

## 7. Flows

**Remove the hero image**
1. `PATCH /api/v1/company/admin/profile/` `{ "hero_image": null }` → CompanyAdmin with `media.hero_image: null`.
   - `VALIDATION_ERROR` → fix the field named in `error.details`.

## 8. Gaps

- None new.

## Core

## 1. Module

- Name: `core`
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
- Successful public storefront reads carry `Cache-Control: public, max-age=60`; errors, 429s and authenticated responses carry none.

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
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.
- The public review list carries `Cache-Control: public, max-age=60` on success.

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
- Successful public JSON reads (navigation, brands, listing, detail, autocomplete) carry `Cache-Control: public, max-age=60`.
- The public listing gains `attr.<code>_min` / `attr.<code>_max`.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Storefront product listing — `/api/v1/inventory/public/products/`

**Use it when:** numeric sliders on the facet panel (RAM, screen size, weight).
**Methods:**
- `GET /api/v1/inventory/public/products/`
**Send (create/update):** none
**Returns:** list[ProductCard] (unchanged)
**Notes:**
- `?attr.<code>_min=` / `?attr.<code>_max=`: inclusive bounds on an integer or decimal attribute, e.g. `?attr.ram_min=16`.
- Met by one product-level value or one active variant's value; several codes AND; at most 10.
- A type-bound `category` narrows the code to that product type.
- Parameters not shaped `attr.<lowercase code>_min|_max` are ignored.
**Errors:**
- `VALIDATION_ERROR` (400) — `attr.<code>_min`/`_max` not a number, or min above max (reported on `_min`).
- `VALIDATION_ERROR` (400) — `attr.<code>`: no numeric, filterable attribute has that code.
- `VALIDATION_ERROR` (400) — `attr`: more than 10 codes.

## 7. Flows

**Filter laptops by RAM and price**
1. `GET /api/v1/inventory/public/products/?category=laptops&attr.ram_min=16&price_max=150000&in_stock=true` → list[ProductCard].
   - `VALIDATION_ERROR` → fix the parameter named in `error.details`.

## 8. Gaps

- Numeric attributes get no min/max facet summary; derive slider ends from the facet values.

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

- Remaining gaps now state why each stays open (declined by the owner, its own track, or an authorization change).
