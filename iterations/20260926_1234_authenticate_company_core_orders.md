# Session 20260926_1234 — authenticate, company, core, orders

Branch: `chore/docs_admin_requests_20260926_1234`
Scope: Phase 1 of the admin-portal request plan. Documentation only: the contracts now match code that already shipped. No endpoint, model, serializer, or behavior changed.

## Authenticate

## 1. Module

- Name: `authenticate`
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
- Refresh credential, now documented as it actually behaves:
  - Development: sent in the body as `data.refresh`.
  - Staging and production: cookie `microworld_refresh`, `Secure; HttpOnly; SameSite=Lax; Path=/api/v1/auth/`, host-only.
  - Browser clients call `POST /api/v1/auth/refresh/` with credentials included and an empty body. No CSRF token is needed.
  - The frontend must be same-site with the API, and its origin must be in `CORS_ALLOWED_ORIGINS`.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged — no client-visible surface changed.

## 6. Endpoints

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- Cross-site browser frontends are not supported in staging or production. The cookie is `SameSite=Lax` and host-only, and no `SameSite=None` setting exists.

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

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged — no client-visible surface changed.

## 6. Endpoints

No endpoints were added, changed, or retired this session.

## 7. Flows

- **Set business hours:** the "known defect, treat the grid as save-once" note is retired. `PUT /api/v1/company/admin/hours/` (`company.business_hour.set`) can be called repeatedly; each call replaces the whole week. This has been the behavior since 2026-08-18.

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
- The project-level refresh-credential note now states the cookie attributes and the same-site requirement.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged — no client-visible surface changed.

## 6. Endpoints

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None introduced this session.

## Orders

## 1. Module

- Name: `orders`
- Base path: `/api/v1/orders/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times:
  - `closed_at_bs` is now listed among the BS twins. Both it and `closed_at` have been served since 1.0.0.
- List/search/filter/order params: unchanged this session.

## 3. Models

- **OrderDetail** (and therefore **OrderAdminDetail**): the documented shape now includes the existing fields `closed_at?` and `closed_at_bs?:json`. They are set when the order enters `cancelled` or `returned`, and null otherwise.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged — no client-visible surface changed.

## 6. Endpoints

No endpoints were added, changed, or retired this session. The staff-only `return_requested → delivered` transition (a return request rejected, `delivered_at` unchanged) is now listed in `API.md` and `DATA_CONTRACT.md`. It has always been allowed and was already in `INTEGRATION.md`.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None introduced this session.
