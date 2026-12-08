# FLOWS — Content

**Owner app:** `content`
**Updated:** 2026-12-08
**Purpose:** The user-flow binding layer for the content app — connects the product intent in
`concepts/content.txt` to the callable endpoints in `backend/content/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **Pages only (ROADMAP.md §20 Phase 3).** Policy and help pages are live. Curated collections
> (`concepts/content.txt` flows 3–4) arrive in Phase 4 and get their flows here then.

---

## Flow: Publish a policy page

- **Actor:** Admin
- **Goal:** Put a return, warranty or terms page on the storefront, previewed before it goes live.
- **Entry point:** Admin / Pages

**Steps:**

1. **Admin / Pages** — load the list →
   `GET /api/v1/content/admin/pages/?q=<term>` (`content.page.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Each row shows `is_published` and `last_updated_at`.
   - *Failure — `VALIDATION_ERROR`:* a search over 100 characters.
2. **Admin / Pages (editor)** — create the page unpublished: slug, title, Markdown body, SEO fields →
   `POST /api/v1/content/admin/pages/` (`content.page.create`)
   - **Requires state:** an administrator token.
   - **Side effects:** the page exists, not yet public; one audit event **(cross-app: audit)**.
   - *Failure — `CONTENT_PAGE_BODY_UNSAFE`:* show `error.details.body` under the editor — remove the HTML tag or the link with an unsafe scheme.
   - *Failure — `CONTENT_PAGE_SLUG_TAKEN` (409):* inline on the slug — open the existing page instead.
   - *Failure — `VALIDATION_ERROR`:* per-field errors from `error.details` (a slug with spaces or symbols, a blank title or body; capitals in a slug are lower-cased, not refused).
3. **Admin / Pages (editor)** — preview, edit, then publish →
   `GET /api/v1/content/admin/pages/<id>/` (`content.page.read`), then
   `PATCH /api/v1/content/admin/pages/<id>/` (`content.page.update`) with `{ is_published: true }`
   - **Requires state:** the page exists.
   - **Side effects:** published, the page is live at its slug and in the footer list (cached copies catch up within a minute). A title or body edit moves its public "Last updated" date; publishing alone does not. One audit event per write **(cross-app: audit)**.
   - *Failure — `NOT_FOUND`:* deleted meanwhile.
4. **Admin / Pages** — take a page down →
   `PATCH /api/v1/content/admin/pages/<id>/` with `{ is_published: false }`, or `DELETE /api/v1/content/admin/pages/<id>/` (`content.page.delete`)
   - **Requires state:** the page exists.
   - **Side effects:** it leaves the storefront at once; delete also removes it here. One audit event **(cross-app: audit)**.

## Flow: Read a policy before buying

- **Actor:** Anonymous visitor / Customer
- **Goal:** Check the return or warranty terms from any storefront page, then carry on shopping.
- **Entry point:** Store / Footer

**Steps:**

1. **Store / Footer** — render one link per published page →
   `GET /api/v1/content/public/pages/` (`content.storefront.pages`)
   - **Requires state:** none (public; a sent token is ignored).
   - **Side effects:** none. `[]` → show no policy links.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* keep the last list; retry after `Retry-After`.
2. **Store / Policy page** — open a link →
   `GET /api/v1/content/public/pages/<slug>/` (`content.storefront.page`)
   - **Requires state:** the page is published.
   - **Side effects:** none. Show `title`, the Markdown `body` rendered with raw HTML off, and "Last updated" from `last_updated_at_bs.display`; use `seo_title` / `seo_description` in the document head when set.
   - *Failure — `NOT_FOUND`:* unpublished or renamed — show the not-found page and reload the footer list.

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `content.page.list` | `GET /api/v1/content/admin/pages/` | Publish a policy page | Staff; `?q=`; paginated |
| `content.page.create` | `POST /api/v1/content/admin/pages/` | Publish a policy page | Markdown without HTML; safe link schemes only |
| `content.page.read` | `GET /api/v1/content/admin/pages/<id>/` | Publish a policy page | The editor and preview, published or not |
| `content.page.update` | `PATCH /api/v1/content/admin/pages/<id>/` | Publish a policy page | Publishing; title/body edits move "Last updated" |
| `content.page.delete` | `DELETE /api/v1/content/admin/pages/<id>/` | Publish a policy page | Immediate |
| `content.storefront.pages` | `GET /api/v1/content/public/pages/` | Read a policy before buying | PUBLIC; slugs and titles, by title |
| `content.storefront.page` | `GET /api/v1/content/public/pages/<slug>/` | Read a policy before buying | PUBLIC; 404 unless published |

## Cross-app dependencies

- **This app references (outbound):** every staff write emits a central audit event **(cross-app: audit)**.
  No other app's endpoint is called.
- **Referenced by other apps (inbound):** none — no other flow file references a content endpoint.

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- Collections (`concepts/content.txt` flows 3–4) are Phase 4 of ROADMAP.md §20.
- The footer lists pages by title; if the storefront needs its own order, a display position would be added.
- Sitemap.xml and an edit history of policy text stay open (`concepts/content.txt` Open questions).
