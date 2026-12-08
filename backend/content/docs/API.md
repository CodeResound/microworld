# API Documentation — Content

**Owner app:** `content`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-08
**Base prefix:** `/api/v1/content/`
**Auth:** Two surfaces. (1) **Public storefront** (`public/…`): no auth — no authentication class runs, so a sent Bearer token is ignored, never refused; explicitly public (§9). (2) **Staff** (`admin/…`): Bearer staff access token AND `is_staff` — the interim pattern (`CLAUDE.md` §9.3).
**Throttle:** Public endpoints use the scoped per-IP `storefront_read` throttle (120/minute, shared with the other storefront reads; replaces the anonymous default). Staff endpoints use the project default (`UserRateThrottle` 1000/hour).
**Access level:** Mixed — public read surface, staff-only management.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial API (ROADMAP.md §20 Phase 3, CON-2): staff pages and the public page list and read |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "", "data": { }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "ERROR_CODE", "message": "...", "details": {} }, "meta": {} }
```

The staff page list (§1.1) uses `core.pagination.StandardPagination`: `data` is a bare array and `meta` is `{ count, page, page_size, next, previous }`.

**AI debugging notes (app-wide):**
- Business rules live in `services.py` and raise `ContentError` (code, message, details, http_status); views map it with `_domain_error`. Serializer failures are the generic `VALIDATION_ERROR`.
- A body refused as unsafe: `details.body` names the reason. The check is `validators.body_safety_problems`; a false positive is most likely `<` directly followed by a letter in prose (write `< b` or `&lt;b`).

---

## 1. Pages (staff)

### 1.1 List and create — `GET` / `POST /api/v1/content/admin/pages/`

**Policy key(s):** `content.page.list` (low), `content.page.create` (medium)
**Access:** staff.
**Request (GET):** `?q=` (case-insensitive substring of title or slug, ≤ 100 characters), `?page=`, `?page_size=`.
**Request (POST):**
```json
{ "slug": "return-policy", "title": "Return policy", "body": "# Returns\n\nReturn an item within **7 days** of delivery.", "seo_title": "Returns and refunds", "seo_description": "How to return an item.", "is_published": false }
```
**Response:** PageAdmin (`INTEGRATION.md` §4): the `DATA_CONTRACT.md` §1 fields plus `last_updated_at_bs`. POST answers 201. The list returns PageAdminRow (PageAdmin without `body`), ordered by title, then slug.
**Validation Rules:** `DATA_CONTRACT.md` §1.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_PAGE_BODY_UNSAFE` (400), `CONTENT_PAGE_SLUG_TAKEN` (409).
**Business rules:** a page may be created published; it is then public at once. Audited (`page_created`).
**Query access pattern:** `selectors.list_pages_admin` — one query, `icontains` on title or slug, `body` deferred.

### 1.2 Read, update, delete — `GET` / `PATCH` / `DELETE /api/v1/content/admin/pages/<pk>/`

**Policy key(s):** `content.page.read` (low), `content.page.update` (medium), `content.page.delete` (medium)
**Access:** staff.
**Request (PATCH):** any subset of the §1.1 POST fields.
**Response:** PageAdmin; DELETE answers `data: {}`, `message: "Deleted."`.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_PAGE_BODY_UNSAFE` (400), `CONTENT_PAGE_SLUG_TAKEN` (409), `NOT_FOUND` (404 — unknown or malformed id).
**Business rules:** the update runs on the locked row and saves only changed fields. `last_updated_at` moves only when `title` or `body` changes. Unpublishing or deleting removes the page from the storefront at once (cached public responses may show it for up to 60 seconds). Audited (`page_updated`, `page_deleted`).

---

## 2. Public storefront

### 2.1 Published pages — `GET /api/v1/content/public/pages/`

**Policy key(s):** `content.storefront.pages` (low)
**Access:** public. A 200 carries `Cache-Control: public, max-age=60`.
**Response:** a bare array of PageLink `{ slug, title }` (`INTEGRATION.md` §4), by title, unpaginated.
**Error codes:** `RATE_LIMIT_EXCEEDED` (429) only.
**Query access pattern:** `selectors.list_published_pages` — one query on `idx_page_published_title`, body deferred.

### 2.2 Published page — `GET /api/v1/content/public/pages/<slug>/`

**Policy key(s):** `content.storefront.page` (low)
**Access:** public, cacheable for 60 seconds.
**Response:** PagePublic (`INTEGRATION.md` §4).
**Error codes:** `NOT_FOUND` (404 — unknown slug or unpublished page), `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** the slug is matched lower-cased.
**Query access pattern:** `selectors.get_published_page` — one query on the unique slug index.

---

## 3. Error codes

All `CONTENT_*` codes are defined in `content/constants.py` (`ErrorCode`).

| Code | HTTP | Meaning |
|------|------|---------|
| `CONTENT_PAGE_SLUG_TAKEN` | 409 | Another page has this slug; `details.slug` |
| `CONTENT_PAGE_BODY_UNSAFE` | 400 | The body has an HTML tag or comment, or a link target with a scheme other than http, https, mailto or tel; `details.body` lists the reasons |
