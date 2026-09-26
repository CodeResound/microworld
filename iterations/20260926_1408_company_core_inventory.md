# Session 20260926_1408 — company, core, inventory

Branch: `feature/company_admin_media_20260926_1408`
Scope: Phase 8 of the admin-portal request plan (items 5.2, 5.3).
- The company admin profile carries the weekly hours.
- Image URLs are versioned so a replaced image is never served stale from the one-day cache.

## Company

## 1. Module

- Name: `company`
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
- Media paths now end in `?v=<version>`. Use them exactly as given.

## 3. Models

- **CompanyAdmin** — adds `{ hours:[BusinessHour] }`. The list is empty until hours are first set.
- **MediaMap** — each path is versioned, e.g. `/api/v1/company/media/logo_light/?v=1787045400000000`.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Store profile (admin) — /api/v1/company/admin/profile/

**Use it when:** the store-settings screen loads the profile and the hours grid in one read.

**Methods:**
- `GET /api/v1/company/admin/profile/` (`company.profile.read`)
- `PATCH /api/v1/company/admin/profile/` (`company.profile.update`)

**Send (create/update):** unchanged this session.

**Returns:** CompanyAdmin (now with `hours`)

**Notes:**
- Hours are still written through `PUT /api/v1/company/admin/hours/`.

**Errors:** unchanged this session.

## 7. Flows

**Open store settings**
1. `GET /api/v1/company/admin/profile/` → profile, versioned `media` and `hours`.
2. Edit hours → `PUT /api/v1/company/admin/hours/` (seven rows).
   - `COMPANY_HOURS_INVALID` → highlight the weekday named in the message.

## 8. Gaps

- None introduced this session.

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
- Media URLs:
  - They are relative and carry `?v=`.
  - `v` changes whenever the owning record is saved.
  - Keep the query string when requesting.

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

- None introduced this session.

## Inventory

## 1. Module

- Name: `inventory`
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
- Brand `logo_url` values are versioned (`?v=`).

## 3. Models

- **Brand (admin)** — adds `{ logo_url? }`, the versioned streaming path. Render it instead of the stored `logo` path.
- **BrandPublic** — `logo_url` is now versioned.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added or retired. The brand endpoints return the versioned `logo_url` described in §3.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None introduced this session.
