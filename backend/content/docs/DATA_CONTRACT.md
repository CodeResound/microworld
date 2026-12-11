# Data Contract — Content

**Owner app:** `content`
**Version:** 1.4.0
**Status:** Active
**Created:** 2026-12-08
**Purpose:** Owns the storefront's editorial data (`concepts/content.txt`). It holds standing policy and help pages (return policy, warranty, terms) as Markdown without HTML, and curated collections of hand-picked products, the storefront FAQ, blog posts, and the home hero slides. It does not own products, which collections only reference.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.1.0 | 2026-12-08 | AI (Claude Opus 5.5) | `Collection` and `CollectionItem` (ROADMAP.md §20 Phase 4, storefront CON-1), migration `0002_collections`; the collection provider inventory's listing calls |
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial contract (ROADMAP.md §20 Phase 3, storefront CON-2): `Page`, migration `0001_initial` |
| 1.1.1 | 2026-12-08 | AI (Claude Opus 5.5) | Image validation and re-encoding come from `core.media` (moved from inventory, ROADMAP.md §11.1). No schema change |
| 1.2.0 | 2026-12-09 | AI (Claude Opus 5.5) | `FaqItem` (§4) and `BlogPost` (§5) (ROADMAP.md §21 Phase 5), migration `0003_faq_and_blog` |
| 1.3.0 | 2026-12-09 | AI (Claude Opus 5.5) | `HeroSlide` (§6) (ROADMAP.md §21 Phase 6, part of storefront CON-3), migration `0004_hero_slides` |
| 1.3.1 | 2026-12-11 | AI (Claude Opus 5.5) | Migration `0005_tidy_fk_indexes` (index-only, reversible): drops the single-column index on 1 foreign key that already leads a composite or unique index (§Foreign-Key Indexes). No field, payload or API change. |
| 1.4.0 | 2026-12-11 | AI (Claude Opus 5.5) | `HomeCategorySection` (§7) (owner request 2026-12-11: pin categories to the home Browse section), migration `0006_home_category_sections` (additive) |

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

---

## 2. Collection

**Purpose:** An editorial collection: the storefront's `/featured/<slug>` page and its home card, with hand-picked, ordered products (`CollectionItem`).
**Table:** `content_collection`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| slug | SlugField(80), unique | Yes | No | No | Same rule as `Page.slug` (§39.7), its own namespace. The storefront URL segment |
| label | CharField(40) | Yes | No | No | Menu label; not blank; normalized (§39.2) |
| card_title | CharField(80) | Yes | No | No | The home card's title; not blank; normalized |
| page_title | CharField(150) | Yes | No | No | The collection page's heading; not blank; normalized |
| tagline | CharField(200), blank | No | No | No | Normalized; plain text |
| description | TextField(2000), blank | No | No | No | Normalized; plain text (rendered as text, never HTML) |
| header_image | ImageField, `content/collections/` | No | Yes | No | Page header. JPEG/PNG/WEBP, ≤ 5 MB, ≤ 40 MP (`core.media.validate_image_upload`), stored re-encoded without metadata under a UUID name (`core.media.sanitized_image_upload`); not resized. Streamed, never URL-served |
| card_image | ImageField, `content/collections/` | No | Yes | No | Home card image; same checks |
| text_color | CharField(7), blank | No | No | No | `#RRGGBB`, stored upper-case, or `""` |
| action_color | CharField(7), blank | No | No | No | `#RRGGBB`, stored upper-case, or `""` |
| is_published | BooleanField | No | No | No | Default `false` |
| shows_from | DateTimeField | No | Yes | No | Live from (inclusive). Entered in Nepal time, stored UTC (§39.5) |
| shows_until | DateTimeField | No | Yes | No | Live until (exclusive) |
| position | PositiveIntegerField | No | No | No | Default 0; display order among collections |
| created_at | DateTimeField | — | No | Yes | `auto_now_add` |
| updated_at | DateTimeField | — | No | Yes | `auto_now`; versions the image URLs (`core.media`) |

**Live:** `is_published` and (`shows_from` null or ≤ now) and (`shows_until` null or > now).

### Validation Rules

- `slug` unique across collections; taken → `CONTENT_COLLECTION_SLUG_TAKEN` (409), also when a concurrent create wins the unique index.
- `shows_until` > `shows_from` when both are set → else `CONTENT_COLLECTION_WINDOW_INVALID` (400); also the check constraint `chk_collection_window_order`.
- Normalization runs in the serializer and again in the service.
- One uploaded file per request (`DATA_UPLOAD_MAX_NUMBER_FILES = 1`).

### Indexes

- `idx_collection_published_pos` (`is_published`, `position`): the storefront's live-collection list in display order.
- The unique index on `slug` serves the public read and the listing provider by slug.

### Soft Delete

N/A — a collection is deleted outright by staff (audited), with its items and image files. Products are untouched; the audit event keeps who deleted it and when.

### Example payload

```json
{
  "id": "0c7e7a52-3f0e-4f8e-9a52-1d1b2b6f7a10",
  "slug": "gaming-rigs",
  "label": "Gaming",
  "card_title": "Gaming Rigs",
  "page_title": "Gaming rigs for every budget",
  "tagline": "Frames, not excuses.",
  "description": "Laptops and desktops that hold 144 fps.",
  "header_image": "content/collections/header.png",
  "card_image": null,
  "text_color": "#FFFFFF",
  "action_color": "#FF5500",
  "is_published": true,
  "shows_from": "2026-12-10T03:15:00Z",
  "shows_until": null,
  "position": 1,
  "created_at": "2026-12-08T10:15:00Z",
  "updated_at": "2026-12-08T10:20:00Z"
}
```

### Cross-App Dependencies

- `audit` (service call): `collection_created`, `collection_updated`, `collection_deleted`.
- `inventory` (service call): `inventory.selectors.publicly_visible_q` decides the visible counts. The images are checked and re-encoded by `core.media` (`validate_image_upload`, `IMAGE_MAX_BYTES`, `sanitized_image_upload`), a shared utility.
- `inventory` (inbound, provider): `content.selectors.live_collection_product_ids` is registered with `inventory.selectors.register_collection_provider` in `ContentConfig.ready()`. Inventory's listing calls it for `?collection=<slug>`; inventory never imports content.

---

## 3. CollectionItem

**Purpose:** One hand-picked product in a collection, at a position.
**Table:** `content_collectionitem`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| collection | FK → `Collection`, CASCADE | Yes | No | No | `related_name="items"` |
| product | FK → `inventory.Product`, CASCADE | Yes | No | No | Any status; hidden from the public until the storefront shows it. No reverse accessor on Product (`related_name="+"`) |
| position | PositiveIntegerField | — | No | Yes | 0 first; set on add (max + 1) and by the reorder |
| created_at | DateTimeField | — | No | Yes | `auto_now_add`; breaks position ties |
| updated_at | DateTimeField | — | No | Yes | `auto_now` |

### Validation Rules

- `uniq_collection_item_product` (`collection`, `product`): a product once per collection → `CONTENT_COLLECTION_ITEM_DUPLICATE` (409).
- At most `COLLECTION_ITEMS_MAX` (200) items per collection → `CONTENT_COLLECTION_ITEMS_FULL` (400). Checked under the collection row lock, so concurrent adds cannot pass it.
- An unknown product → `CONTENT_COLLECTION_ITEM_PRODUCT_INVALID` (400).

### Indexes

- The unique constraint's index (`collection`, `product`) serves the duplicate check and the per-collection item reads.

### Soft Delete

N/A — an item is removed outright (audited on the collection). Deleting its product or its collection deletes it (CASCADE).

### Example payload

```json
{ "id": "5d2a8c1e-7b3f-4e21-9c0d-2f6a1b8e4c33", "collection": "0c7e7a52-3f0e-4f8e-9a52-1d1b2b6f7a10", "product": "a3c1e2f4-5b6d-4e7f-8a9b-0c1d2e3f4a5b", "position": 0, "created_at": "2026-12-08T10:16:00Z", "updated_at": "2026-12-08T10:16:00Z" }
```

### Cross-App Dependencies

- `inventory` (FK): `product` → `inventory.Product`, CASCADE — recorded in `inventory/docs/DATA_CONTRACT.md` as an inbound reference. Deleting a product removes it from every collection.
- `audit` (service call): `collection_item_added`, `collection_item_removed`, `collection_items_reordered`.

---

## 4. FaqItem

**Purpose:** One storefront FAQ entry, public while published, in display order.
**Table:** `content_faqitem`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| question | CharField(300) | Yes | No | No | Not blank; normalized (§39.2) |
| answer | TextField | Yes | No | No | Markdown, not blank, at most 10,000 characters; normalized. The same safety rule as a page body (§1) |
| topic | CharField(60), blank | No | No | No | An optional grouping label ("Orders", "Warranty"); normalized. Free text, not an enum |
| position | PositiveIntegerField | No | No | Yes | 0 to 1,000,000. Omitted on create: one past the highest position (last) |
| is_published | BooleanField | No | No | No | Default `false`. Only published items are public |
| created_at | DateTimeField | — | No | Yes | `auto_now_add` |
| updated_at | DateTimeField | — | No | Yes | `auto_now` |

### Validation Rules

- `answer`: `content.validators.body_safety_problems` must return nothing, else `CONTENT_FAQ_ANSWER_UNSAFE` (400) with the reasons in `details.answer`.
- At most `FAQ_ITEMS_MAX` = 200 items in total, published or not; a create past it is `CONTENT_FAQ_FULL` (400). The count is read without a lock, so two simultaneous creates at 199 can both land; the bound exists to keep the one public read small, not as an invariant.
- Positions need not be unique or contiguous; ties fall back to creation order.
- Normalization runs in the serializer and again in the service.

### Indexes

- `idx_faq_published_pos` (`is_published`, `position`): the public FAQ read, published items in display order.

### Soft Delete

N/A — an item is deleted outright by staff (audited). Nothing references it.

### Example payload

```json
{
  "id": "0d6c2b1a-3e4f-4a5b-9c8d-7e6f5a4b3c2d",
  "question": "Do you deliver outside Kathmandu valley?",
  "answer": "Yes, anywhere in Nepal. [Message us on WhatsApp](https://wa.me/9779800000000) for a quote.",
  "topic": "Delivery",
  "position": 3,
  "is_published": true,
  "created_at": "2026-12-09T04:00:00Z",
  "updated_at": "2026-12-09T04:00:00Z"
}
```

### Cross-App Dependencies

- `audit` (service call): every staff write records one event (`faq_item_created`, `faq_item_updated`, `faq_item_deleted`).
- No model references another app, and no other app references `FaqItem`.

---

## 5. BlogPost

**Purpose:** A blog article, public at its slug while published.
**Table:** `content_blogpost`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| slug | SlugField(120), unique | Yes | No | No | ASCII (§39.7), the page-slug rule (§1), stored lower-case. The storefront's `/blog/<slug>` |
| title | CharField(200) | Yes | No | No | Not blank; normalized |
| excerpt | CharField(300), blank | No | No | No | The list summary; normalized |
| body | TextField | Yes | No | No | Markdown, not blank, at most 100,000 characters; normalized; the page-body safety rule (§1) |
| cover_image | ImageField, `content/blog/` | No | Yes | No | JPEG/PNG/WEBP, ≤ 5 MB, ≤ 40 MP (`core.media.validate_image_upload`), stored re-encoded without metadata under a UUID name (`core.media.sanitized_image_upload`); not resized. Streamed, never URL-served |
| author_name | CharField(100), blank | No | No | No | A byline as plain text (not a staff account); normalized |
| seo_title | CharField(70), blank | No | No | No | Normalized |
| seo_description | CharField(160), blank | No | No | No | Normalized |
| is_published | BooleanField | No | No | No | Default `false`. Only published posts are public |
| published_at | DateTimeField | — | Yes | Yes | Set the first time the post is published (on create or update) and never moved after, so unpublishing and republishing keep the date. Null until first published |
| created_at | DateTimeField | — | No | Yes | `auto_now_add` |
| updated_at | DateTimeField | — | No | Yes | `auto_now`; versions the cover URL |

### Validation Rules

- `slug` unique across posts; a taken slug is `CONTENT_BLOG_SLUG_TAKEN` (409), also when a concurrent create wins the unique index.
- `body`: `body_safety_problems` must return nothing, else `CONTENT_BLOG_BODY_UNSAFE` (400) with the reasons in `details.body`.
- `cover_image`: one file per request (`DATA_UPLOAD_MAX_NUMBER_FILES = 1`); `null` (JSON) or `""` (multipart) clears it. A replaced or cleared file is deleted after commit.
- Normalization runs in the serializer and again in the service.

### Indexes

- `idx_blog_published_at` (`is_published`, `-published_at`): the public blog list, published posts newest first.
- The unique index on `slug` serves the public read by slug.

### Soft Delete

N/A — a post is deleted outright by staff (audited), and its cover file is deleted after commit. Nothing references a post.

### Example payload

```json
{
  "id": "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d",
  "slug": "choosing-a-laptop",
  "title": "Choosing a laptop for college",
  "excerpt": "Start with what you run, then pick the screen.",
  "body": "# Choosing a laptop\n\nStart with **what you run**.",
  "cover_image": "content/blog/1f0e2d3c-4b5a-4968-8776-655443322110.webp",
  "author_name": "Microworld team",
  "seo_title": "How to choose a laptop",
  "seo_description": "A short buying guide for students.",
  "is_published": true,
  "published_at": "2026-12-09T05:30:00Z",
  "created_at": "2026-12-09T05:00:00Z",
  "updated_at": "2026-12-09T05:30:00Z"
}
```

### Cross-App Dependencies

- `audit` (service call): every staff write records one event (`blog_post_created`, `blog_post_updated`, `blog_post_deleted`).
- `core.media` (shared utility, §2): cover validation, re-encoding and the versioned URL.
- No model references another app, and no other app references `BlogPost`.

---

## 6. HeroSlide

**Purpose:** One rotating home hero slide: a product, a YouTube video and a quote, with an optional display-only alternate price.
**Table:** `content_heroslide`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| product | FK → `inventory.Product`, CASCADE | Yes | No | No | Any status; the public hero leaves the slide out while the storefront does not show the product. Deleting the product deletes its slides |
| youtube_url | URLField(200) | Yes | No | No | An https YouTube link: `youtube.com`/`www.`/`m.` `/watch?v=<id>`, `/shorts/<id>`, `/embed/<id>`, `/live/<id>`, `youtu.be/<id>`, or `youtube-nocookie.com/embed/<id>`, where `<id>` is 11 characters of `[A-Za-z0-9_-]`. Stored as entered (trimmed); the video id is derived on read |
| quote | CharField(300) | Yes | No | No | Not blank; normalized (§39.2). Plain text |
| display_price | DecimalField(12,2) | No | Yes | No | Display only: shown beside the product's real price, never charged, not a deal, never read by checkout. Above zero when set |
| is_published | BooleanField | No | No | No | Default `false` |
| shows_from | DateTimeField | No | Yes | No | Live from (inclusive). Sent without an offset, read as Nepal time |
| shows_until | DateTimeField | No | Yes | No | Live until (exclusive); later than `shows_from` when both are set |
| position | PositiveIntegerField | No | No | Yes | 0 to 1,000,000. Omitted on create: highest + 1 (0 for the first) |
| created_at | DateTimeField | — | No | Yes | `auto_now_add` |
| updated_at | DateTimeField | — | No | Yes | `auto_now` |

### Validation Rules

- `product` must exist (`inventory.selectors.get_product_by_id`), else `CONTENT_HERO_PRODUCT_INVALID` (400).
- `shows_until` later than `shows_from` when both are set (checked on the merged values), else `CONTENT_HERO_WINDOW_INVALID` (400); also the `chk_hero_window_order` constraint.
- `display_price` ≥ 0.01, 12 digits with 2 decimal places; also the `chk_hero_display_price_positive` constraint.
- At most `HERO_SLIDES_MAX` = 20 slides, live or not; a create past it is `CONTENT_HERO_FULL` (400). Read without a lock, like the FAQ cap (§4).
- Live: `is_published`, and `shows_from` ≤ now < `shows_until` where set (the collection rule, `selectors.live_collection_q`). Shown publicly only while the product passes `inventory.selectors.publicly_visible_q`.

### Indexes

- `idx_hero_published_pos` (`is_published`, `position`): the public hero, published slides in display order.

### Soft Delete

N/A — a slide is deleted outright by staff (audited), or with its product. Nothing references a slide.

### Example payload

```json
{
  "id": "3e2d1c0b-9a8f-4e7d-b6c5-a4b3c2d1e0f9",
  "product": "a3c1e2f4-5b6d-4e7f-8a9b-0c1d2e3f4a5b",
  "youtube_url": "https://youtu.be/dQw4w9WgXcQ",
  "quote": "The laptop that keeps up with you.",
  "display_price": "199999.00",
  "is_published": true,
  "shows_from": "2026-12-10T03:15:00Z",
  "shows_until": null,
  "position": 0,
  "created_at": "2026-12-09T05:00:00Z",
  "updated_at": "2026-12-09T05:00:00Z"
}
```

### Cross-App Dependencies

- `inventory` (FK): `HeroSlide.product` → `inventory.Product`, CASCADE. Recorded in inventory's `INTEGRATION.md` §2 inbound note.
- `inventory` (selector and service call): `get_product_by_id` checks the product on write; `publicly_visible_q` filters the public read; `services.published_product_cards` renders the public ProductCards (§4: never inventory's serializers).
- `audit` (service call): every staff write records one event (`hero_slide_created`, `hero_slide_updated`, `hero_slide_deleted`).

## 7. HomeCategorySection

**Purpose:** A category pinned to the storefront home's Browse section. The public read shows each published section with the category's top 16 products.
**Table:** `content_homecategorysection`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| category | FK → `inventory.Category`, CASCADE | Yes | No | No | Active or not; the public read leaves the section out while the storefront does not show the category. One section per category. Deleting the category deletes its section |
| heading | CharField(80) | No | No | No | Optional row title; blank shows the category's name. Normalized (§39.2), trimmed. Plain text |
| position | PositiveIntegerField | No | No | Yes | 0 to 1,000,000. Omitted on create: highest + 1 (0 for the first) |
| is_published | BooleanField | No | No | No | Default `false` |
| created_at | DateTimeField | — | No | Yes | `auto_now_add` |
| updated_at | DateTimeField | — | No | Yes | `auto_now` |

### Validation Rules

- `category` must exist (`inventory.selectors.get_category_by_id`), else `CONTENT_HOME_SECTION_CATEGORY_INVALID` (400).
- One section per category: a second pin, or a PATCH moving a section to a pinned category, is `CONTENT_HOME_SECTION_CATEGORY_TAKEN` (409); also the `uniq_home_section_category` constraint, whose violation answers the same.
- At most `HOME_SECTIONS_MAX` = 12 sections, published or not; a create past it is `CONTENT_HOME_SECTIONS_FULL` (400). Read without a lock, like the FAQ and hero caps (§4, §6).
- Shown publicly while `is_published`, the category passes `inventory.selectors.public_category_q` (active, under an active department), and the category or a subcategory has at least one product passing `publicly_visible_q`.

### Indexes

- `idx_home_section_pub_pos` (`is_published`, `position`): the public read, published sections in display order.
- `uniq_home_section_category` (`category`): the one-per-category rule; it also serves the `category` foreign key, which has no index of its own (Foreign-Key Indexes below).

### Soft Delete

N/A — a section is deleted outright by staff (audited), or with its category. Nothing references a section.

### Example payload

```json
{
  "id": "7b1f0e2d-4c3a-4b5e-9d8f-1a2b3c4d5e6f",
  "category": "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a",
  "heading": "Laptops for every budget",
  "position": 0,
  "is_published": true,
  "created_at": "2026-12-11T05:00:00Z",
  "updated_at": "2026-12-11T05:00:00Z"
}
```

**Migration & rollback (0006):** additive, one new table. Reversing drops it and the pins with it; categories and products are untouched.

### Cross-App Dependencies

- `inventory` (FK): `HomeCategorySection.category` → `inventory.Category`, CASCADE. Recorded in inventory's `DATA_CONTRACT.md` cross-app note and `INTEGRATION.md` §2 inbound note.
- `inventory` (selector and service call): `get_category_by_id` checks the category on write; `public_category_q` filters the public read and builds `is_visible`; `top_public_product_ids` ranks each row's products; `services.public_category_summary` and `services.published_product_cards` render the category header and the ProductCards (§4: never inventory's serializers).
- `audit` (service call): every staff write records one event (`home_section_created`, `home_section_updated`, `home_section_deleted`).

## Foreign-Key Indexes

These foreign keys have no single-column index of their own (`db_index=False`). Each is the leading column of a full B-tree index on the same table, and that index serves every lookup, join and `ON DELETE` check on the column. Migration `0005_tidy_fk_indexes` dropped the redundant single-column indexes. `core/tests/test_schema_indexes.py` fails if any of these foreign keys stops leading an index.

| Foreign key | Covering index | Main query served |
|---|---|---|
| `CollectionItem.collection` | `uniq_collection_item_product` (`collection`, `product`) | the per-collection item reads |
| `HomeCategorySection.category` | `uniq_home_section_category` (`category`) — declared without an FK index from the start (migration `0006`) | the one-per-category check and `ON DELETE` from inventory |

**Migration & rollback (0005):** index-only. Each `AlterField` changes Django's state only; the database drops exactly one index per row (`DROP INDEX IF EXISTS`), so no foreign-key constraint is re-validated and no other index is touched. No data change. Reversing recreates each single-column index.
