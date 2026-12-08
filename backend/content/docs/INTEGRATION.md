# Integration — Content

**Owner app:** `content`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-08

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial consumer contract (ROADMAP.md §20 Phase 3, storefront CON-2): staff pages (5 endpoints) and two public reads, the footer's page list and one page by slug. A §19.5 consumer review then fixed: the staff list omits `body` (PageAdminRow); the body rules name the Markdown dialect, what counts as a tag, the decoding before the scheme check and the two fixed refusal strings; write semantics, the 403 case, slug and `q` error details, and path edge cases are stated |

---

## 1. Module

- **Name:** Content — the storefront's editorial pages. This version holds standing policy and help pages (return policy, warranty, terms): a title, a Markdown body without HTML, SEO fields, and a "last updated" date. Staff write them; the storefront reads the published ones. Curated collections join this module in a later version.
- **Base path:** `/api/v1/content/`
- **Auth:** the two `public/…` endpoints need no auth, and a Bearer token sent to them is ignored, never refused. The `admin/…` endpoints need a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module; a shopper's token is refused there.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, exception handler, pagination, the `storefront_read` throttle scope, the public cache header, Unicode normalization, BS dates | Responses lose the envelope and error codes; the last-updated date loses its BS twin |
| `authenticate` | framework | The staff request user behind the `admin/…` access check | Every admin endpoint answers 401/403 |
| `audit` | service call | Every staff write records one central audit event (`page_created`, `page_updated`, `page_deleted`) | Staff writes fail (the record is written inside the same transaction) |

**Consumed by (inbound):** none — no other module calls this one.

## 3. Conventions

- **Response:** project envelope `{ success: true, message, data, meta }`. A delete answers `data: {}` with a `message`.

```json
{ "success": true, "message": "", "data": [ { "slug": "return-policy", "title": "Return policy" }, { "slug": "warranty", "title": "Warranty" } ], "meta": {} }
```

- **Error:** `{ success: false, error: { code, message, details }, meta }`. On this module's own codes `details` maps a field name to a **list of strings**: per-field messages on a `VALIDATION_ERROR` (e.g. `details.q`, `details.slug`), `{ "slug": ["Already in use."] }` on `CONTENT_PAGE_SLUG_TAKEN`, and the reasons on `CONTENT_PAGE_BODY_UNSAFE`. Auth failures follow the core contract §3 (`details.reason`).

```json
{ "success": false, "error": { "code": "CONTENT_PAGE_BODY_UNSAFE", "message": "The page body contains HTML or an unsafe link.", "details": { "body": ["HTML tags are not allowed; use Markdown."] } }, "meta": {} }
```

- **Auth failures** (admin endpoints only): `AUTHENTICATION_REQUIRED` (401) with no token; `AUTHENTICATION_FAILED` (401) for a bad, expired or revoked token or a shopper's token (`error.details.reason` says which; the core contract §3 lists the values); `PERMISSION_DENIED` (403) for a signed-in staff account whose `is_staff` flag has been turned off (normally every staff account has it). Both staff tiers, superadmin and admin, may manage pages.
- **Pagination:** only the staff page list paginates: `?page=` / `?page_size=` (default 20, max 100). Paginated `data` is a **bare array**, with `meta` carrying `count`, `page`, `page_size`, `next`, `previous` (absolute URLs or null). `public/pages/` returns a bare, unpaginated array.
- **Throttling:** the public endpoints use the per-IP `storefront_read` scope (120/minute, one budget shared with the other storefront reads). Staff endpoints use the project default (1000/hour). A trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
- **Caching:** a successful public response carries `Cache-Control: public, max-age=60`, so a page can appear, change or disappear up to a minute late on a cached copy. Errors carry no public cache header.
- **Write statuses:** create answers 201; update and delete 200.
- **IDs:** pages are UUID strings on the staff surface; a malformed id is `NOT_FOUND` (404), like an unknown one. The public surface addresses a page by its `slug`: lowercase ASCII letters and digits in hyphen-separated groups (`return-policy`), at most 80 characters, unique. A slug may be sent in any case; it is stored and matched lower-case. On the public read any slug that matches no published page — including one that breaks the pattern — is `NOT_FOUND`, never a 400. A deleted page's slug can be used again.
- **Times:** ISO 8601, UTC (`…Z`). `last_updated_at_bs` is the Bikram Sambat date in Nepal time: `{ year, month, day, month_name, display }`.
- **Text:** `body` is **CommonMark** Markdown (GFM tables and strikethrough are fine to use). Render it with a CommonMark/GFM renderer with raw HTML switched off, and do not turn bare `www.` text into links beyond what GFM does. The server refuses a body that contains:
  - an HTML tag — `<` immediately followed by a letter-led name and then whitespace, `/` or `>` (`<b>`, `</div>`, `<img src=x>`); a comment `<!--`; a declaration `<!DOCTYPE` or `<![CDATA[`; or a processing instruction `<?`. `a < b` (a space after `<`) and an autolink `<https://example.com>` are not tags; `a<b and c>d` is read as a tag, so put a space after `<` in prose. The check reads the raw text, **including inside code spans and fences**: write `&lt;b&gt;` there.
  - a link or image target (`[x](target)`, `[x](<target>)`, a reference definition `[id]: target`, or an autolink `<scheme:…>`) whose scheme is not `http`, `https`, `mailto` or `tel`. Before the check, HTML entities are decoded (`javascript&#58;`), whitespace and control characters are removed, and the scheme is compared ignoring case. A target with no scheme — `/pages/terms`, `#warranty`, `//cdn.example.com/x.png` — is allowed. Relative targets resolve against the storefront's own origin; this module stores no images.
  - The two refusal reasons in `details.body` are fixed strings: `"HTML tags are not allowed; use Markdown."` and `"Links may use http, https, mailto or tel, or a relative path; not <scheme>:."` (with the refused scheme).
  - `title`, `seo_title` and `seo_description` are plain text, not checked for HTML: escape them when rendering. All text is NFC-normalized and trimmed on write; length limits count the text as sent.
- **List/search/filter/order params:** staff page list — `?q=` (case-insensitive substring of title or slug, at most 100 characters; longer is a `VALIDATION_ERROR` with `details.q`). Both lists are ordered by title, then slug. Nothing else filters or sorts.

## 4. Models

**PageAdmin** — `{ id, slug, title, body, seo_title, seo_description, is_published, last_updated_at, last_updated_at_bs:json, created_at, updated_at }`
- `title` at most 200 characters, not blank. `body` at most 100,000 characters, not blank. `seo_title` at most 70 and `seo_description` at most 160, both may be `""`.
- `last_updated_at` is the date shoppers see: set at creation and moved only when `title` or `body` changes. Publishing, unpublishing, a slug change or an SEO edit leave it; `updated_at` moves on every save.

**PageAdminRow** — PageAdmin without `body`: the staff list's rows. Read one page for its body.

**PageLink** — `{ slug, title }`
- One footer link: a published page.

**PagePublic** — `{ slug, title, body, seo_title, seo_description, last_updated_at, last_updated_at_bs:json }`
- A published page as the storefront renders it. `seo_title` / `seo_description` are `""` when unset — fall back to `title` and nothing.

### Worked examples

`GET /api/v1/content/public/pages/return-policy/` → 200, **PagePublic** (as `data`):

```json
{
  "slug": "return-policy",
  "title": "Return policy",
  "body": "# Returns\n\nReturn an item within **7 days** of delivery. See [our terms](/pages/terms) or [write to us](mailto:help@example.com).",
  "seo_title": "Returns and refunds",
  "seo_description": "How to return an item to Microworld within 7 days.",
  "last_updated_at": "2026-12-08T10:15:00Z",
  "last_updated_at_bs": { "year": 2083, "month": 8, "day": 22, "month_name": "Mangsir", "display": "2083 Mangsir 22" }
}
```

`GET /api/v1/content/admin/pages/<id>/` → 200, **PageAdmin** (as `data`):

```json
{
  "id": "6b1f2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
  "slug": "return-policy",
  "title": "Return policy",
  "body": "# Returns\n\nReturn an item within **7 days** of delivery.",
  "seo_title": "Returns and refunds",
  "seo_description": "How to return an item to Microworld within 7 days.",
  "is_published": true,
  "last_updated_at": "2026-12-08T10:15:00Z",
  "last_updated_at_bs": { "year": 2083, "month": 8, "day": 22, "month_name": "Mangsir", "display": "2083 Mangsir 22" },
  "created_at": "2026-12-08T10:15:00Z",
  "updated_at": "2026-12-08T10:20:00Z"
}
```

## 5. Enums

none — this module defines no enumerated fields.

## 6. Dependency order

- A page needs nothing else: create it with a staff token.
- A public read needs a **published** page.

**Start here:** staff, `POST /api/v1/content/admin/pages/`; storefront, `GET /api/v1/content/public/pages/`.

## 7. Endpoints

### Pages — `/api/v1/content/admin/pages/`

**Use it when:** the admin pages screen — the list with published state and last change, and the editor with its Markdown preview and publish toggle.
**Methods:**
- `GET /api/v1/content/admin/pages/` — paginated list, by title, without bodies (permission: `content.page.list`, risk: low)
- `POST /api/v1/content/admin/pages/` — create (permission: `content.page.create`, risk: medium)
- `GET /api/v1/content/admin/pages/<id>/` — one page, published or not: the editor and its preview (permission: `content.page.read`, risk: low)
- `PATCH /api/v1/content/admin/pages/<id>/` — partial update, including `is_published` (permission: `content.page.update`, risk: medium)
- `DELETE /api/v1/content/admin/pages/<id>/` — delete (permission: `content.page.delete`, risk: medium)
**Send (create/update):**
- create: `slug` (required), `title` (required), `body` (required), `seo_title`, `seo_description`, `is_published` (default `false`)
- update: any subset of the same fields
**Returns:** PageAdmin (list: list[PageAdminRow]; delete: `data: {}`).
**Requires state:** an administrator token. Read, update and delete need the page to exist.
**Side effects:**
- Every write records one audit event `(audit module)`.
- A published page is public at once at `public/pages/<slug>/` and in the footer list; unpublishing or deleting takes it off at once (cached copies may show it for up to a minute). A slug change moves its public address: the old one answers `NOT_FOUND`.
**Notes:**
- Preview an unpublished page from this module's read; the public read answers `NOT_FOUND` until it is published.
- There is no edit history: the audit log records who changed a page and when, not the old text.
- A PATCH that changes nothing (`{}`, or the same values) saves nothing and records no audit event; resending the same `title` or `body` leaves `last_updated_at`. Fields this module does not accept (`id`, `last_updated_at`, …) are ignored. `null` is refused for every field (`VALIDATION_ERROR`); send `""` to clear an SEO field.
- Field validation runs first: a request with a blank title and an unsafe body gets `VALIDATION_ERROR`, and the body is checked once the fields are valid.
- Delete is permanent.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or blank `title` or `body`, a `slug` not matching the pattern, a field over its length, `null`, an `is_published` that is not a boolean (`true`/`false`, or the strings `"true"`/`"false"`), or `?q=` over 100 characters; per field in `error.details`.
- `CONTENT_PAGE_BODY_UNSAFE` (400) — the body has an HTML tag or comment, or an unsafe link target; `error.details.body` says which. Nothing is saved.
- `CONTENT_PAGE_SLUG_TAKEN` (409) — another page has this slug.
- `NOT_FOUND` (404) — no page with this id, or a malformed id.

### Published pages — `/api/v1/content/public/pages/` — **PUBLIC**

**Use it when:** the storefront footer and help menu: one link per published page.
**Methods:**
- `GET /api/v1/content/public/pages/` — every published page's slug and title, by title (permission: `content.storefront.pages`, risk: low)
**Send (create/update):** none.
**Returns:** list[PageLink] — unpaginated; `[]` when nothing is published.
**Requires state:** none.
**Side effects:** none.
**Notes:**
- Link each entry to the storefront's own page route for its `slug`; fetch the body only when the page opens.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — wait for `Retry-After`; keep the last list.

### Published page — `/api/v1/content/public/pages/<slug>/` — **PUBLIC**

**Use it when:** the storefront policy page: title, Markdown body, and "Last updated" with the BS date.
**Methods:**
- `GET /api/v1/content/public/pages/<slug>/` — one published page (permission: `content.storefront.page`, risk: low)
**Send (create/update):** none.
**Returns:** PagePublic.
**Requires state:** the page exists and is published.
**Side effects:** none.
**Notes:**
- Render `body` as Markdown with raw HTML off; use `seo_title` and `seo_description` for the document head when set.
**Errors:**
- `NOT_FOUND` (404) — unknown slug, or the page is unpublished: show the storefront's not-found page.
- `RATE_LIMIT_EXCEEDED` (429) — retry after `Retry-After`.

## 8. Flows

**Publish a policy page (staff)**
1. `POST /api/v1/content/admin/pages/` `{ slug: "return-policy", title: "Return policy", body: "# Returns…" }` → 201 PageAdmin, `is_published: false`; keep `id`.
   - `CONTENT_PAGE_BODY_UNSAFE` → remove the HTML or the link named in `error.details.body`.
   - `CONTENT_PAGE_SLUG_TAKEN` → edit the existing page instead, or choose another slug.
2. Preview: `GET /api/v1/content/admin/pages/<id>/` → render `body` as the storefront would.
3. `PATCH /api/v1/content/admin/pages/<id>/` `{ is_published: true }` → 200; the page is live at `public/pages/return-policy/` and in the footer list.

**Read a policy before buying (visitor)**
1. Footer: `GET /api/v1/content/public/pages/` → links by `slug`.
2. `GET /api/v1/content/public/pages/return-policy/` → PagePublic; show `title`, the rendered `body` and "Last updated `last_updated_at_bs.display`".
   - `NOT_FOUND` → the page was unpublished or renamed; show the not-found page and reload the footer list.

## 9. Gaps

- **No collections yet.** Curated collections (storefront CON-1) are the next phase of ROADMAP.md §20.
- **No page order.** Both lists are by title; the footer cannot choose its own order.
- **No edit history or scheduled publishing.** The audit log records who changed a page and when, not the old text; publishing is immediate (`concepts/content.txt` Out of scope).
- **No redirect after a slug change.** The old slug answers `NOT_FOUND`.
- **Not-found is the generic `NOT_FOUND`.** This module declares no per-resource not-found code.
