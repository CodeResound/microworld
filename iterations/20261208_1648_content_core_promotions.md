# Session 20261208_1648 — content, core, promotions

Branch: `feature/content_pages_20261208_1648`
Scope: Phase 3 of promotions and content (ROADMAP.md §20): policy pages (storefront request CON-2). A new content module holds Markdown pages that staff write and the storefront reads: one call for the footer's list, one for a page by slug.

## Content

## 1. Module

- Name: Content
- Base path: `/api/v1/content/`
- Auth: `admin/…` needs a staff token (`is_staff`); `public/…` is anonymous (a sent token is ignored).

## 2. Conventions

- Response: `{ success, message, data, meta }`; a delete answers `data: {}` with a `message`.
- Error: `{ success: false, error: { code, message, details }, meta }`; `details` maps a field to a list of strings (`details.body` lists why a body was refused).
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401, `error.details.reason`), `PERMISSION_DENIED` (403).
- Pagination: staff page list — `?page=`, `?page_size=` (default 20, max 100); `data` is a bare array; `meta` has `count`, `page`, `page_size`, `next`, `previous`. `public/pages/` is an unpaginated array.
- IDs: UUID strings on the staff surface; the public surface uses the page `slug` (lowercase ASCII letters and digits in hyphen-separated groups, at most 80 characters, unique, matched lower-case).
- Times: ISO 8601 UTC; `last_updated_at_bs` is `{ year, month, day, month_name, display }`.
- List/search/filter/order params: staff page list — `?q=` (title or slug, at most 100 characters). Both lists by title, then slug.

## 3. Models

- **PageAdmin** — `{ id, slug, title, body, seo_title, seo_description, is_published, last_updated_at, last_updated_at_bs:json, created_at, updated_at }`
  - `body` is Markdown with no HTML tags and only http, https, mailto, tel or relative link targets.
  - `last_updated_at` moves only when `title` or `body` changes.
- **PageAdminRow** — PageAdmin without `body` (the staff list's rows).
- **PageLink** — `{ slug, title }`
- **PagePublic** — `{ slug, title, body, seo_title, seo_description, last_updated_at, last_updated_at_bs:json }`

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- A public page read needs a published `Page`.

**Start here:** `POST /api/v1/content/admin/pages/`

## 6. Endpoints

### Pages — `/api/v1/content/admin/pages/`

**Use it when:** the admin pages list, editor, preview and publish toggle.
**Methods:**
- `GET /api/v1/content/admin/pages/`
- `POST /api/v1/content/admin/pages/`
- `GET /api/v1/content/admin/pages/<id>/`
- `PATCH /api/v1/content/admin/pages/<id>/`
- `DELETE /api/v1/content/admin/pages/<id>/`
**Send (create/update):**
- create: `slug`, `title`, `body` (required); `seo_title`, `seo_description`, `is_published` (default `false`)
- update: any subset of the same fields
**Returns:** PageAdmin | list[PageAdminRow]
**Notes:**
- Published, a page is public at once; unpublishing or deleting removes it at once (cached copies up to a minute).
- A slug change moves the public address; the old slug is `NOT_FOUND`.
**Errors:**
- `CONTENT_PAGE_BODY_UNSAFE` (400) — an HTML tag or comment, or an unsafe link target; `error.details.body` says which.
- `CONTENT_PAGE_SLUG_TAKEN` (409) — another page has this slug.
- `VALIDATION_ERROR` (400) — missing, blank, malformed or too-long fields.
- `NOT_FOUND` (404) — no such page.

### Published pages — `/api/v1/content/public/pages/`

**Use it when:** the storefront footer's policy links.
**Methods:**
- `GET /api/v1/content/public/pages/`
**Send (create/update):** none
**Returns:** list[PageLink]
**Notes:**
- Cacheable for 60 seconds; by title.
**Errors:**
- none

### Published page — `/api/v1/content/public/pages/<slug>/`

**Use it when:** the storefront policy page with its "Last updated" date.
**Methods:**
- `GET /api/v1/content/public/pages/<slug>/`
**Send (create/update):** none
**Returns:** PagePublic
**Notes:**
- Render `body` as Markdown with raw HTML off. Cacheable for 60 seconds.
**Errors:**
- `NOT_FOUND` (404) — unknown slug or unpublished page.

## 7. Flows

**Publish a policy page**
1. `POST /api/v1/content/admin/pages/` `{ slug, title, body }` → PageAdmin `id`, unpublished.
   - `CONTENT_PAGE_BODY_UNSAFE` → remove what `error.details.body` names.
   - `CONTENT_PAGE_SLUG_TAKEN` → edit the existing page or choose another slug.
2. `GET /api/v1/content/admin/pages/<id>/` → preview the body.
3. `PATCH /api/v1/content/admin/pages/<id>/` `{ is_published: true }` → live at its slug.

**Read a policy before buying**
1. `GET /api/v1/content/public/pages/` → footer links by `slug`.
2. `GET /api/v1/content/public/pages/<slug>/` → title, body, last-updated date.
   - `NOT_FOUND` → unpublished or renamed; reload the footer list.

## 8. Gaps

- No collections yet (ROADMAP.md §20 Phase 4).
- No page order beyond title, no edit history, no scheduled publishing, no redirect after a slug change.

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

Unchanged this session. The app inventory gains the content module, mounted at `/api/v1/content/`; its two public reads share the `storefront_read` budget and the 60-second public cache.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Promotions

## 1. Module

- Name: Promotions
- Base path: `/api/v1/promotions/`
- Auth: unchanged this session.

## 2. Conventions

- Response: a delete answers `data: {}` (the docs said `data: null`; the served shape is unchanged).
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
