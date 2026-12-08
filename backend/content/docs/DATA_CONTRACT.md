# Data Contract — Content

**Owner app:** `content`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-08
**Purpose:** Owns the storefront's editorial data (`concepts/content.txt`). This version holds standing policy and help pages (return policy, warranty, terms) as Markdown without HTML. Curated collections are the next phase (ROADMAP.md §20 Phase 4). It does not own products, which collections will only reference.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial contract (ROADMAP.md §20 Phase 3, storefront CON-2): `Page`, migration `0001_initial` |

---

## Deliberate Deviations

- The concept says the server refuses HTML tags in a body. This contract also refuses link and image targets whose scheme is not `http`, `https`, `mailto` or `tel` (relative paths and `#anchors` are allowed). Markdown itself turns `[x](javascript:…)` into a live link, so refusing tags alone would leave the legacy stored-XSS hole open through a renderer that does not filter link targets.
- The concept's "time it was last changed" is `last_updated_at`, which moves only when the title or body changes. Publishing or an SEO edit does not restate a policy's date to shoppers; `updated_at` still records every save.

---

## 1. Page

**Purpose:** A standing storefront page, public at its slug while published.
**Table:** `content_page`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| slug | SlugField(80), unique | Yes | No | No | ASCII (§39.7): `^[a-z0-9]+(-[a-z0-9]+)*$`, stored lower-case. The storefront URL segment |
| title | CharField(200) | Yes | No | No | Not blank; normalized (§39.2) |
| body | TextField | Yes | No | No | Markdown, not blank, at most 100,000 characters; normalized. No HTML tags or comments; link targets limited as in §Deliberate Deviations |
| seo_title | CharField(70), blank | No | No | No | The page's `<title>` override; normalized |
| seo_description | CharField(160), blank | No | No | No | The meta description; normalized |
| is_published | BooleanField | No | No | No | Default `false`. Only published pages are public |
| last_updated_at | DateTimeField | — | No | Yes | Set at creation and whenever `title` or `body` changes. The public "Last updated" date |
| created_at | DateTimeField | — | No | Yes | `auto_now_add` |
| updated_at | DateTimeField | — | No | Yes | `auto_now`: every save |

### Validation Rules

- `slug` unique across pages; a taken slug is `CONTENT_PAGE_SLUG_TAKEN` (409), also when a concurrent create wins the unique index.
- `body`: `content.validators.body_safety_problems` must return nothing, else `CONTENT_PAGE_BODY_UNSAFE` (400) with the reasons in `details.body`. A tag is `<` directly followed by a letter-led name (or `/` and one) and then whitespace, `/` or `>`, as a browser reads one; comments `<!--`, declarations `<!X`/`<![CDATA[` and processing instructions `<?` are refused too; `a < b` is prose. Link targets are read from `[x](target)`, `[x](<target>)`, reference definitions and `<scheme:…>` autolinks, after decoding HTML entities and removing whitespace and control characters.
- Normalization runs in the serializer and again in the service.

### Indexes

- `idx_page_published_title` (`is_published`, `title`): the public footer list, published pages by title.
- The unique index on `slug` serves the public read by slug.

### Soft Delete

N/A — a page is deleted outright by staff (audited). Nothing references a page; the audit event keeps who deleted it and when.

### Example payload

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
  "created_at": "2026-12-08T10:15:00Z",
  "updated_at": "2026-12-08T10:20:00Z"
}
```

### Cross-App Dependencies

- `audit` (service call): every staff write records one event (`page_created`, `page_updated`, `page_deleted`).
- No model references another app, and no other app references `Page`.
