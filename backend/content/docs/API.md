# API Documentation — Content

**Owner app:** `content`
**Version:** 1.4.0
**Status:** Active
**Created:** 2026-12-08
**Base prefix:** `/api/v1/content/`
**Auth:** Three surfaces. (1) **Public storefront** (`public/…`): no auth — no authentication class runs, so a sent Bearer token is ignored, never refused; explicitly public (§9). (2) **Staff** (`admin/…`): Bearer staff access token AND `is_staff` — the interim pattern (`CLAUDE.md` §9.3). (3) **Image streams** (`collections/<pk>/images/<kind>/`, `blog/<pk>/cover/`): public; `OptionalStaffJWTAuthentication` lets a staff token preview a not-live collection's image or an unpublished post's cover, any other token is ignored.
**Throttle:** Public reads use the scoped per-IP `storefront_read` throttle (120/minute, shared with the other storefront reads; replaces the anonymous default). The image streams use `storefront_media` (600/minute, shared with inventory's image streams). Staff endpoints use the project default (`UserRateThrottle` 1000/hour).
**Access level:** Mixed — public read surface, staff-only management.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.1.0 | 2026-12-08 | AI (Claude Opus 5.5) | Collections (ROADMAP.md §20 Phase 4, CON-1): staff collections and items (§3), public cards and header (§4.1, §4.2), the image stream (§4.3); the grid is inventory's listing with `?collection=` |
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial API (ROADMAP.md §20 Phase 3, CON-2): staff pages and the public page list and read |
| 1.1.1 | 2026-12-08 | AI (Claude Opus 5.5) | Image validation is `core.media.validate_image_upload` (moved from inventory). No contract change |
| 1.2.0 | 2026-12-09 | AI (Claude Opus 5.5) | FAQ and blog (ROADMAP.md §21 Phase 5): staff FAQ (§6), public FAQ (§7), staff blog (§8), public blog and cover stream (§9); new codes in §5 |
| 1.3.0 | 2026-12-09 | AI (Claude Opus 5.5) | Home hero (ROADMAP.md §21 Phase 6): staff slides (§10), the public hero (§11); new codes in §5 |
| 1.3.1 | 2026-12-11 | AI (Claude Opus 5.5) | No HTTP contract change. §4.3: the collection image stream reads its live gate with the row (one query) |
| 1.4.0 | 2026-12-11 | AI (Claude Opus 5.5) | Home Browse sections (owner request 2026-12-11): staff sections (§12), the public Browse read (§13); new codes in §5 |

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

The staff lists (§1.1, §3.1, §6.1, §8.1, §10.1) and the public blog list (§9.1) use `core.pagination.StandardPagination`: `data` is a bare array and `meta` is `{ count, page, page_size, next, previous }`.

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

## 3. Collections (staff)

### 3.1 List and create — `GET` / `POST /api/v1/content/admin/collections/`

**Policy key(s):** `content.collection.list` (low), `content.collection.create` (medium)
**Access:** staff.
**Request (GET):** `?q=` (case-insensitive substring of card title, label or slug, ≤ 100 characters), `?page=`, `?page_size=`.
**Request (POST):** JSON, or `multipart/form-data` when it carries one image (`DATA_UPLOAD_MAX_NUMBER_FILES = 1`):
```json
{ "slug": "gaming-rigs", "label": "Gaming", "card_title": "Gaming Rigs", "page_title": "Gaming rigs for every budget", "tagline": "Frames, not excuses.", "description": "", "text_color": "#ffffff", "action_color": "#FF5500", "is_published": false, "shows_from": "2026-12-10T09:00:00", "shows_until": null, "position": 1 }
```
**Response:** CollectionAdmin (`INTEGRATION.md` §4): the `DATA_CONTRACT.md` §2 fields minus the image file names, plus `header_image_url`, `card_image_url`, `shows_from_bs`, `shows_until_bs`, `is_live`, `item_count`, `visible_item_count`. POST answers 201.
**Validation Rules:** `DATA_CONTRACT.md` §2. A naive datetime is Nepal time (`default_timezone=Asia/Kathmandu`). Images go through `core.media.validate_image_upload` (`IMAGE_MAX_BYTES`, 5 MB; JPEG/PNG/WEBP decoded by Pillow; 40 MP cap) and are stored as `sanitized_image_upload` re-encodes them: no EXIF/metadata, orientation applied, a UUID file name (§14 file-upload rules: the original file name is not kept).
**Error codes:** `VALIDATION_ERROR` (400), `BAD_REQUEST` (400, more than one file), `CONTENT_COLLECTION_WINDOW_INVALID` (400), `CONTENT_COLLECTION_SLUG_TAKEN` (409).
**Business rules:** audited (`collection_created`). A collection may be created published; it is live once its window allows.
**Query access pattern:** `selectors.list_collections_admin` — one query: two `COUNT(DISTINCT)` annotations over `items` (all, and those whose product passes `inventory.selectors.publicly_visible_q("items__product__")`, joining product, brand, category, department).

### 3.2 Read, update, delete — `GET` / `PATCH` / `DELETE /api/v1/content/admin/collections/<pk>/`

**Policy key(s):** `content.collection.read` (low), `content.collection.update` (medium), `content.collection.delete` (medium)
**Access:** staff.
**Request (PATCH):** any subset of the §3.1 POST fields, or one image; `null` (JSON) or `""` (multipart) clears an image, `shows_from` or `shows_until`.
**Response:** CollectionAdmin; DELETE answers `data: {}`, `message: "Deleted."`.
**Error codes:** as §3.1, plus `NOT_FOUND` (404 — unknown or malformed id).
**Business rules:** the update runs on the locked row and saves only changed fields; the window is checked on the merged values. A replaced or cleared image file is deleted after commit (`transaction.on_commit`), so a rolled-back write never loses a file. Delete cascades to the items and purges both image files after commit. Audited (`collection_updated`, `collection_deleted`).

### 3.3 Items — `GET` / `POST /api/v1/content/admin/collections/<pk>/items/`, `DELETE …/items/<item_id>/`

**Policy key(s):** `content.collection.list_items` (low), `content.collection.add_item` (medium), `content.collection.remove_item` (medium)
**Access:** staff.
**Request (POST):** `{ "product": "<inventory product uuid>" }`.
**Response:** list[CollectionItem] unpaginated; POST answers 201 with one CollectionItem; DELETE answers `data: {}`, `message: "Removed."`.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_COLLECTION_ITEM_PRODUCT_INVALID` (400), `CONTENT_COLLECTION_ITEMS_FULL` (400), `CONTENT_COLLECTION_ITEM_DUPLICATE` (409), `NOT_FOUND` (404).
**Business rules:** add locks the collection row, then checks the product (`inventory.selectors.get_product_by_id`, any status), the duplicate and the cap (`COLLECTION_ITEMS_MAX` = 200), and appends at max position + 1. The unique constraint `uniq_collection_item_product` backs the duplicate check. Audited (`collection_item_added`, `collection_item_removed`).
**Query access pattern:** `selectors.list_collection_items` — one query, `select_related("product")` plus an `is_visible` boolean built from `publicly_visible_q("product__")`.

### 3.4 Reorder — `PUT /api/v1/content/admin/collections/<pk>/items/order/`

**Policy key(s):** `content.collection.order_items` (medium)
**Access:** staff.
**Request:** `{ "items": ["<item uuid>", …] }` — every item of the collection exactly once.
**Response:** list[CollectionItem] in the new order.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_COLLECTION_ORDER_INVALID` (400), `NOT_FOUND` (404).
**Business rules:** under the collection lock; positions become 0…n−1; only changed rows are written (`bulk_update`). Audited (`collection_items_reordered`) only when something moved.

---

## 4. Public collections

### 4.1 Live collections — `GET /api/v1/content/public/collections/`

**Policy key(s):** `content.storefront.collections` (low)
**Access:** public, `Cache-Control: public, max-age=60`.
**Response:** a bare array of CollectionCard, by position, unpaginated.
**Business rules:** live = `is_published` and `shows_from` ≤ now < `shows_until` (each bound only where set; `selectors.live_collection_q`). A live collection with no visible product is left out.
**Error codes:** `RATE_LIMIT_EXCEEDED` (429) only.
**Query access pattern:** `selectors.list_live_collections` — one query on `idx_collection_published_pos` with the visible-product `COUNT(DISTINCT)` and `HAVING > 0`.

### 4.2 Live collection — `GET /api/v1/content/public/collections/<slug>/`

**Policy key(s):** `content.storefront.collection` (low)
**Access:** public, cacheable for 60 seconds.
**Response:** CollectionPublic.
**Error codes:** `NOT_FOUND` (404 — unknown slug or not live), `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** the slug is matched lower-cased; a live collection whose products are all hidden still answers, with `product_count: 0`.

### 4.3 Collection image — `GET /api/v1/content/collections/<pk>/images/<kind>/`

**Policy key(s):** `content.storefront.collection_image` (low)
**Access:** public while the collection is live (`Cache-Control: public, max-age=86400`); a staff token previews a not-live one (`private, no-store`).
**Response:** the raw file (`FileResponse`), content type from the file name.
**Error codes:** `NOT_FOUND` (404), `RATE_LIMIT_EXCEEDED` (429, `storefront_media`).
**Business rules:** `kind` is `header` or `card`. URLs are built by `serializers.collection_image_url` with `core.media.versioned_media_url(path, updated_at)`.

**Query access pattern:** `selectors.get_collection_for_media` — the collection with `is_live` (`live_collection_q`) annotated, so the stream reads the row and its gate in one query.

### 4.4 The collection grid (inventory)

Not an endpoint of this app. `ContentConfig.ready()` registers `selectors.live_collection_product_ids` with `inventory.selectors.register_collection_provider`; inventory's `GET /api/v1/inventory/public/products/?collection=<slug>` calls it (`inventory/docs/API.md`). The provider returns the live collection's product ids in position order, or None for an unknown or not-live slug. Inventory applies its own public filter, so hidden products drop out there.

---

## 5. Error codes

All `CONTENT_*` codes are defined in `content/constants.py` (`ErrorCode`).

| Code | HTTP | Meaning |
|------|------|---------|
| `CONTENT_PAGE_SLUG_TAKEN` | 409 | Another page has this slug; `details.slug` |
| `CONTENT_PAGE_BODY_UNSAFE` | 400 | The body has an HTML tag or comment, or a link target with a scheme other than http, https, mailto or tel; `details.body` lists the reasons |
| `CONTENT_COLLECTION_SLUG_TAKEN` | 409 | Another collection has this slug; `details.slug` |
| `CONTENT_COLLECTION_WINDOW_INVALID` | 400 | `shows_until` is not later than `shows_from`; `details.shows_until` |
| `CONTENT_COLLECTION_ITEM_DUPLICATE` | 409 | The product is already in this collection; `details.product` |
| `CONTENT_COLLECTION_ITEM_PRODUCT_INVALID` | 400 | No product with this id; `details.product` |
| `CONTENT_COLLECTION_ITEMS_FULL` | 400 | The collection already holds 200 products; `details.product` |
| `CONTENT_COLLECTION_ORDER_INVALID` | 400 | The reorder list is not exactly the collection's items; `details.items` |
| `CONTENT_FAQ_ANSWER_UNSAFE` | 400 | The answer has an HTML tag or an unsafe link target (the page-body rule); `details.answer` |
| `CONTENT_FAQ_FULL` | 400 | The FAQ already holds 200 items; `details.question` |
| `CONTENT_BLOG_SLUG_TAKEN` | 409 | Another post has this slug; `details.slug` |
| `CONTENT_BLOG_BODY_UNSAFE` | 400 | The body has an HTML tag or an unsafe link target; `details.body` |
| `CONTENT_HERO_PRODUCT_INVALID` | 400 | No product with this id; `details.product` |
| `CONTENT_HERO_WINDOW_INVALID` | 400 | `shows_until` is not later than `shows_from`; `details.shows_until` |
| `CONTENT_HERO_FULL` | 400 | The hero already holds 20 slides; `details.product` |
| `CONTENT_HOME_SECTION_CATEGORY_INVALID` | 400 | No category with this id; `details.category` |
| `CONTENT_HOME_SECTION_CATEGORY_TAKEN` | 409 | Another section already pins this category; `details.category` |
| `CONTENT_HOME_SECTIONS_FULL` | 400 | The home page already holds 12 Browse sections; `details.category` |

---

## 6. FAQ (staff)

### 6.1 List and create — `GET` / `POST /api/v1/content/admin/faq/`

**Policy key(s):** `content.faq_item.list` (low), `content.faq_item.create` (medium)
**Access:** staff.
**Request (GET):** `?q=` (case-insensitive substring of question or topic, ≤ 100 characters), `?page=`, `?page_size=`.
**Request (POST):**
```json
{ "question": "Do you deliver outside Kathmandu valley?", "answer": "Yes, anywhere in Nepal.", "topic": "Delivery", "position": 3, "is_published": true }
```
**Response:** FaqAdmin (`INTEGRATION.md` §4): the `DATA_CONTRACT.md` §4 fields. POST answers 201. The list is in display order (position, then creation).
**Validation Rules:** `DATA_CONTRACT.md` §4. `position` 0–1,000,000; omitted, the item goes last.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_FAQ_ANSWER_UNSAFE` (400), `CONTENT_FAQ_FULL` (400).
**Business rules:** at most 200 items. Audited (`faq_item_created`).
**Query access pattern:** `selectors.list_faq_admin` — one query, `icontains` on question or topic.

### 6.2 Read, update, delete — `GET` / `PATCH` / `DELETE /api/v1/content/admin/faq/<pk>/`

**Policy key(s):** `content.faq_item.read` (low), `content.faq_item.update` (medium), `content.faq_item.delete` (medium)
**Access:** staff.
**Request (PATCH):** any subset of the §6.1 POST fields. Reordering is a `position` change per item.
**Response:** FaqAdmin; DELETE answers `data: {}`, `message: "Deleted."`.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_FAQ_ANSWER_UNSAFE` (400), `NOT_FOUND` (404 — unknown or malformed id).
**Business rules:** the update runs on the locked row and saves only changed fields. Audited (`faq_item_updated`, `faq_item_deleted`).

---

## 7. Public FAQ

### 7.1 Storefront FAQ — `GET /api/v1/content/public/faq/`

**Policy key(s):** `content.storefront.faq` (low)
**Access:** public, `Cache-Control: public, max-age=60`.
**Response:** a bare array of FaqPublic `{ id, question, answer, topic }`, in display order, unpaginated (at most 200).
**Business rules:** published items only. The storefront groups by `topic` in the order topics first appear; an empty `topic` is ungrouped.
**Error codes:** `RATE_LIMIT_EXCEEDED` (429) only.
**Query access pattern:** `selectors.list_published_faq` — one query on `idx_faq_published_pos`.

---

## 8. Blog (staff)

### 8.1 List and create — `GET` / `POST /api/v1/content/admin/blog/`

**Policy key(s):** `content.blog_post.list` (low), `content.blog_post.create` (medium)
**Access:** staff.
**Request (GET):** `?q=` (case-insensitive substring of title or slug, ≤ 100 characters), `?page=`, `?page_size=`.
**Request (POST):** JSON, or `multipart/form-data` when it carries the cover:
```json
{ "slug": "choosing-a-laptop", "title": "Choosing a laptop for college", "excerpt": "Start with what you run.", "body": "# Choosing a laptop\n\nStart with **what you run**.", "author_name": "Microworld team", "seo_title": "", "seo_description": "", "is_published": false }
```
**Response:** BlogAdmin (`INTEGRATION.md` §4): the `DATA_CONTRACT.md` §5 fields minus the image file name, plus `cover_image_url` and `published_at_bs`. POST answers 201. The list returns BlogAdminRow (BlogAdmin without `body`): never-published drafts first (newest created first), then posts by `published_at`, newest first.
**Validation Rules:** `DATA_CONTRACT.md` §5. The cover goes through `core.media.validate_image_upload` and `sanitized_image_upload`, as collection images do (§3.1).
**Error codes:** `VALIDATION_ERROR` (400), `BAD_REQUEST` (400, more than one file), `CONTENT_BLOG_BODY_UNSAFE` (400), `CONTENT_BLOG_SLUG_TAKEN` (409).
**Business rules:** a post created published gets `published_at` now. Audited (`blog_post_created`).
**Query access pattern:** `selectors.list_blog_posts_admin` — one query, `icontains` on title or slug, `body` deferred.

### 8.2 Read, update, delete — `GET` / `PATCH` / `DELETE /api/v1/content/admin/blog/<pk>/`

**Policy key(s):** `content.blog_post.read` (low), `content.blog_post.update` (medium), `content.blog_post.delete` (medium)
**Access:** staff.
**Request (PATCH):** any subset of the §8.1 POST fields, or the cover; `null` (JSON) or `""` (multipart) clears the cover.
**Response:** BlogAdmin; DELETE answers `data: {}`, `message: "Deleted."`.
**Error codes:** as §8.1, plus `NOT_FOUND` (404 — unknown or malformed id).
**Business rules:** the update runs on the locked row and saves only changed fields. The first publish sets `published_at`; unpublishing and republishing keep it. A replaced or cleared cover file is deleted after commit; delete purges the cover after commit. Audited (`blog_post_updated`, `blog_post_deleted`).

---

## 9. Public blog

### 9.1 Published posts — `GET /api/v1/content/public/blog/`

**Policy key(s):** `content.storefront.blog_posts` (low)
**Access:** public, cacheable for 60 seconds.
**Request:** `?page=`, `?page_size=` (default 20, max 100).
**Response:** paginated BlogCard `{ slug, title, excerpt, cover_image_url, author_name, published_at, published_at_bs }`, newest first.
**Error codes:** `NOT_FOUND` (404 — a page number past the end), `RATE_LIMIT_EXCEEDED` (429).
**Query access pattern:** `selectors.list_published_blog_posts` — one count and one page query on `idx_blog_published_at`, `body` deferred.

### 9.2 Published post — `GET /api/v1/content/public/blog/<slug>/`

**Policy key(s):** `content.storefront.blog_post` (low)
**Access:** public, cacheable for 60 seconds.
**Response:** BlogPostPublic: BlogCard plus `body`, `seo_title`, `seo_description`.
**Error codes:** `NOT_FOUND` (404 — unknown slug or unpublished post), `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** the slug is matched lower-cased.

### 9.3 Blog cover — `GET /api/v1/content/blog/<pk>/cover/`

**Policy key(s):** `content.storefront.blog_cover` (low)
**Access:** public while the post is published (`Cache-Control: public, max-age=86400`); a staff token previews an unpublished post's cover (`private, no-store`).
**Response:** the raw file (`FileResponse`).
**Error codes:** `NOT_FOUND` (404 — unknown id, no cover, or unpublished for a non-staff caller), `RATE_LIMIT_EXCEEDED` (429, `storefront_media`).
**Business rules:** URLs are built by `serializers.blog_cover_url` with `core.media.versioned_media_url(path, updated_at)`, so a replaced cover gets a new URL.

---

## 10. Home hero (staff)

### 10.1 List and create — `GET` / `POST /api/v1/content/admin/hero/`

**Policy key(s):** `content.hero_slide.list` (low), `content.hero_slide.create` (medium)
**Access:** staff.
**Request (GET):** `?page=`, `?page_size=`.
**Request (POST):**
```json
{ "product": "a3c1e2f4-5b6d-4e7f-8a9b-0c1d2e3f4a5b", "youtube_url": "https://youtu.be/dQw4w9WgXcQ", "quote": "The laptop that keeps up with you.", "display_price": "199999.00", "is_published": true, "shows_from": "2026-12-10T09:00:00", "shows_until": null, "position": 0 }
```
**Response:** HeroSlideAdmin (`INTEGRATION.md` §4): the `DATA_CONTRACT.md` §6 fields with `product` as `{ id, name, slug, status }`, plus `is_visible`, `youtube_video_id`, `shows_from_bs`, `shows_until_bs`, `is_live`. POST answers 201. The list is in display order (position, then creation).
**Validation Rules:** `DATA_CONTRACT.md` §6. A naive datetime is Nepal time.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_HERO_PRODUCT_INVALID` (400), `CONTENT_HERO_WINDOW_INVALID` (400), `CONTENT_HERO_FULL` (400).
**Business rules:** the product may be any status (a slide may be staged for a draft). At most 20 slides. Audited (`hero_slide_created`).
**Query access pattern:** `selectors.list_hero_slides_admin` — one query, `select_related("product")` plus an `is_visible` boolean built from `publicly_visible_q("product__")`.

### 10.2 Read, update, delete — `GET` / `PATCH` / `DELETE /api/v1/content/admin/hero/<pk>/`

**Policy key(s):** `content.hero_slide.read` (low), `content.hero_slide.update` (medium), `content.hero_slide.delete` (medium)
**Access:** staff.
**Request (PATCH):** any subset of the §10.1 POST fields; `null` clears `display_price`, `shows_from` or `shows_until`.
**Response:** HeroSlideAdmin; DELETE answers `data: {}`, `message: "Deleted."`.
**Error codes:** as §10.1 except `CONTENT_HERO_FULL`, plus `NOT_FOUND` (404 — unknown or malformed id).
**Business rules:** the update runs on the locked row and saves only changed fields; the window is checked on the merged values. Audited (`hero_slide_updated`, `hero_slide_deleted`).

---

## 11. Public home hero

### 11.1 Home hero — `GET /api/v1/content/public/hero/`

**Policy key(s):** `content.storefront.hero` (low)
**Access:** public, `Cache-Control: public, max-age=60`.
**Response:** a bare array of HeroSlidePublic `{ id, youtube_url, youtube_video_id, quote, display_price, product: ProductCard }`, in display order, unpaginated (at most 20).
**Business rules:** live slides only (published, inside their window), and only while the product passes inventory's storefront visibility rule. `display_price` is a 2-decimal string or null; it is display-only. The card is inventory's ProductCard, so its own price and any live deal are the real ones.
**Error codes:** `RATE_LIMIT_EXCEEDED` (429) only.
**Query access pattern:** `services.public_hero_slides` — one query for the live, visible slides on `idx_hero_published_pos`, then one prefetched card read through `inventory.services.published_product_cards` for all their products: a fixed number of queries however many slides there are (tested).

---

## 12. Home Browse sections (staff)

### 12.1 List and create — `GET` / `POST /api/v1/content/admin/home-sections/`

**Policy key(s):** `content.home_section.list` (low), `content.home_section.create` (medium)
**Access:** staff.
**Request (GET):** `?page=`, `?page_size=`.
**Request (POST):**
```json
{ "category": "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a", "heading": "Laptops for every budget", "is_published": true, "position": 0 }
```
**Response:** HomeSectionAdmin (`INTEGRATION.md` §4): the `DATA_CONTRACT.md` §7 fields with `category` as `{ id, name, slug, is_active }`, plus `is_visible`. POST answers 201. The list is in display order (position, then creation).
**Validation Rules:** `DATA_CONTRACT.md` §7.
**Error codes:** `VALIDATION_ERROR` (400), `CONTENT_HOME_SECTION_CATEGORY_INVALID` (400), `CONTENT_HOME_SECTION_CATEGORY_TAKEN` (409), `CONTENT_HOME_SECTIONS_FULL` (400).
**Business rules:** the category may be inactive (a section may be staged). One section per category; at most 12 sections. Audited (`home_section_created`).
**Query access pattern:** `selectors.list_home_sections_admin` — one query, `select_related("category")` plus an `is_visible` boolean built from inventory's `public_category_q("category__")`.

### 12.2 Read, update, delete — `GET` / `PATCH` / `DELETE /api/v1/content/admin/home-sections/<pk>/`

**Policy key(s):** `content.home_section.read` (low), `content.home_section.update` (medium), `content.home_section.delete` (medium)
**Access:** staff.
**Request (PATCH):** any subset of the §12.1 POST fields.
**Response:** HomeSectionAdmin; DELETE answers `data: {}`, `message: "Deleted."`.
**Error codes:** as §12.1 except `CONTENT_HOME_SECTIONS_FULL`, plus `NOT_FOUND` (404 — unknown or malformed id).
**Business rules:** the update runs on the locked row and saves only changed fields; moving a section to a category another section pins is `CONTENT_HOME_SECTION_CATEGORY_TAKEN` (checked first, and a lost race on `uniq_home_section_category` answers the same). Audited (`home_section_updated`, `home_section_deleted`).

---

## 13. Public home Browse

### 13.1 Browse sections — `GET /api/v1/content/public/home-sections/`

**Policy key(s):** `content.storefront.home_sections` (low)
**Access:** public, `Cache-Control: public, max-age=60`.
**Response:** a bare array of HomeSectionPublic `{ id, heading, category: { id, name, slug, image_url }, products: [ProductCard] }`, in display order, unpaginated (at most 12 rows of at most 16 cards).
**Business rules:** published sections on a category the storefront shows (active, under an active department), and only while the category or a subcategory has at least one listed product. `heading` falls back to the category name. Each row's products are ranked by inventory: featured first, then product-page views over the last 30 Nepal-time days, then newest published.
**Error codes:** `RATE_LIMIT_EXCEEDED` (429) only.
**Query access pattern:** `services.public_home_sections` — one query for the published, visible sections on `idx_home_section_pub_pos`; one ranking query per section through `inventory.selectors.top_public_product_ids` (the listing's category-subtree filter plus a correlated views sum, `LIMIT 16`); then one prefetched card read through `inventory.services.published_product_cards` for every product at once. The cost grows by one query per section (at most 12) and not at all per product (tested).

