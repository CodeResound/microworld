# Integration — Content

**Owner app:** `content`
**Version:** 1.4.0
**Status:** Active
**Created:** 2026-12-08

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.4.0 | 2026-12-11 | AI (Claude Opus 5.5) | Home Browse sections (owner request 2026-12-11): staff pin categories to the home page (5 endpoints) and the public Browse read with each category's top 16 ProductCards; HomeSectionAdmin and HomeSectionPublic with worked examples, checked by a §19.5 consumer review; §2 inventory row gains the category rule and ranking; two flows |
| 1.3.0 | 2026-12-09 | AI (Claude Opus 5.5) | Home hero (ROADMAP.md §21 Phase 6): staff hero slides (5 endpoints) and the public hero with ProductCards; HeroSlideAdmin and HeroSlidePublic with worked examples; §2 inventory row gains the card service; two flows |
| 1.2.0 | 2026-12-09 | AI (Claude Opus 5.5) | FAQ and blog (ROADMAP.md §21 Phase 5): staff FAQ items and blog posts (10 endpoints), the public FAQ, the public blog list and post, and the blog cover stream; FaqAdmin, FaqPublic, BlogAdmin, BlogAdminRow, BlogCard and BlogPostPublic; two flows. A §19.5 consumer review then pinned: an empty first page is `[]`, every order's tie-breaks, the default FAQ position, case-sensitive topics, ignored read-only fields and validation order on FAQ and blog writes, that a republished post keeps its place, re-encoding keeps the format, and new gaps (alt text, image size, concurrent edits, the preview 404); the collection examples' `?v=` now match their `updated_at` |
| 1.1.1 | 2026-12-08 | AI (Claude Opus 5.5) | §19.5 consumer review of the collections: token handling on the image stream, multipart encoding, which fields `null` clears, colour roles, error keys and fixed strings, the grid's pointers into the inventory contract and its cache skew, the admin preview through an object URL, image cache and URL versioning, metadata stripped from uploaded images (code changed in the same commit), worked failure and CollectionPublic examples, new gaps |
| 1.1.0 | 2026-12-08 | AI (Claude Opus 5.5) | Collections (ROADMAP.md §20 Phase 4, storefront CON-1): staff collections and their ordered items (9 endpoints), the public collection cards and page header, the collection image stream, and the collection grid through the inventory listing's `?collection=` |
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial consumer contract (ROADMAP.md §20 Phase 3, storefront CON-2): staff pages (5 endpoints) and two public reads, the footer's page list and one page by slug. A §19.5 consumer review then fixed: the staff list omits `body` (PageAdminRow); the body rules name the Markdown dialect, what counts as a tag, the decoding before the scheme check and the two fixed refusal strings; write semantics, the 403 case, slug and `q` error details, and path edge cases are stated |

---

## 1. Module

- **Name:** Content — the storefront's editorial pages. Five kinds: standing **policy pages** (return policy, warranty, terms: a title, a Markdown body without HTML, SEO fields and a "last updated" date) and curated **collections** (the storefront's `/featured/<slug>` pages and home featured cards: texts, colours, two images, an optional schedule, and hand-picked products in the admin's order), the **FAQ** (questions with Markdown answers, grouped by an optional topic), the **blog** (articles with a Markdown body and an optional cover image) the **home hero** (rotating slides: a product with its storefront card, a YouTube video, a quote and an optional display-only price) and the **home Browse sections** (categories pinned to the home page, each shown with its top 16 products). Staff write them; the storefront reads the published and live ones. A collection's product grid is not served here: it is the inventory module's product listing with `?collection=<slug>`, so it has the catalogue's filters, sorts and facets.
- **Base path:** `/api/v1/content/`
- **Auth:** the `public/…` endpoints need no auth, and a Bearer token sent to them is ignored, never refused. The image streams (`collections/<id>/images/<kind>/` and `blog/<id>/cover/`) are public too; they also read a staff token: a valid staff session may fetch the image of a collection that is not live, or the cover of an unpublished post. Every other token — a shopper's, an expired or revoked one, garbage, or a staff session still held at a credential gate (`AUTH_PASSWORD_CHANGE_REQUIRED`, `AUTH_MFA_ENROLLMENT_REQUIRED`) — is treated as anonymous, never refused. The `admin/…` endpoints need a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module; a shopper's token is refused there.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, exception handler, pagination, the `storefront_read` throttle scope, the public cache header, Unicode normalization, BS dates | Responses lose the envelope and error codes; the last-updated date loses its BS twin |
| `authenticate` | framework | The staff request user behind the `admin/…` access check | Every admin endpoint answers 401/403 |
| `audit` | service call | Every staff write records one central audit event (`page_created`, `page_updated`, `page_deleted`, `collection_created`, `collection_updated`, `collection_deleted`, `collection_item_added`, `collection_item_removed`, `collection_items_reordered`, `faq_item_created`, `faq_item_updated`, `faq_item_deleted`, `blog_post_created`, `blog_post_updated`, `blog_post_deleted`, `hero_slide_created`, `hero_slide_updated`, `hero_slide_deleted`, `home_section_created`, `home_section_updated`, `home_section_deleted`) | Staff writes fail (the record is written inside the same transaction) |
| `inventory` | FK + service call | A Browse section references an inventory category: inventory checks the id on write, its category rule (active, under an active department) decides `is_visible` and which sections show, it ranks each section's products (featured, then 30-day page views, then newest; subcategories included) and renders the category header and the ProductCards. A collection item and a hero slide reference an inventory product; the storefront-visibility rule (published, under an active brand, category and department) decides `is_visible`, the public counts and which hero slides show; the product picker validates an id through inventory; the public hero's product cards are inventory's ProductCard, rendered by inventory | Collections and hero slides cannot hold products, and Browse sections cannot hold categories; counts, visibility, the hero's cards and the Browse rows cannot be computed |

**Consumed by (inbound):** `inventory` — its public listing's `?collection=<slug>` asks this module for a live collection's products in order (a provider this module registers at start-up; inventory never imports content). Without this module that parameter answers `VALIDATION_ERROR` for every slug.

## 3. Conventions

- **Response:** project envelope `{ success: true, message, data, meta }`. A delete answers `data: {}` with a `message`.

```json
{ "success": true, "message": "", "data": [ { "slug": "return-policy", "title": "Return policy" }, { "slug": "warranty", "title": "Warranty" } ], "meta": {} }
```

- **Error:** `{ success: false, error: { code, message, details }, meta }`. On this module's own codes `details` maps a field name to a **list of strings**: per-field messages on a `VALIDATION_ERROR` (e.g. `details.q`, `details.slug`), `{ "slug": ["Already in use."] }` on `CONTENT_PAGE_SLUG_TAKEN` and `CONTENT_COLLECTION_SLUG_TAKEN`, the reasons on `CONTENT_PAGE_BODY_UNSAFE`, `details.shows_until` on `CONTENT_COLLECTION_WINDOW_INVALID`, `details.product` on the item codes, `details.items` on `CONTENT_COLLECTION_ORDER_INVALID`, `details.answer` on `CONTENT_FAQ_ANSWER_UNSAFE`, `details.question` on `CONTENT_FAQ_FULL`, `{ "slug": ["Already in use."] }` on `CONTENT_BLOG_SLUG_TAKEN`, the reasons in `details.body` on `CONTENT_BLOG_BODY_UNSAFE`, `details.product` on `CONTENT_HERO_PRODUCT_INVALID` and `CONTENT_HERO_FULL`, `details.shows_until` on `CONTENT_HERO_WINDOW_INVALID`, and `details.category` on `CONTENT_HOME_SECTION_CATEGORY_INVALID`, `CONTENT_HOME_SECTION_CATEGORY_TAKEN` and `CONTENT_HOME_SECTIONS_FULL`. Auth failures follow the core contract §3 (`details.reason`).

```json
{ "success": false, "error": { "code": "CONTENT_PAGE_BODY_UNSAFE", "message": "The page body contains HTML or an unsafe link.", "details": { "body": ["HTML tags are not allowed; use Markdown."] } }, "meta": {} }
```

- **Auth failures** (admin endpoints only): `AUTHENTICATION_REQUIRED` (401) with no token; `AUTHENTICATION_FAILED` (401) for a bad, expired or revoked token or a shopper's token (`error.details.reason` says which; the core contract §3 lists the values); `PERMISSION_DENIED` (403) for a signed-in staff account whose `is_staff` flag has been turned off (normally every staff account has it). Both staff tiers, superadmin and admin, may manage pages, collections, the FAQ, the blog, the home hero and the home Browse sections.
- **Pagination:** the staff page, collection, FAQ, blog, hero and Browse section lists and the public blog list paginate: `?page=` / `?page_size=` (default 20, max 100); a page number past the end is `NOT_FOUND` (404), but the first page of an empty list is a 200 with `data: []`. A `page_size` above 100 is capped at 100. Paginated `data` is a **bare array**, with `meta` carrying `count`, `page`, `page_size`, `next`, `previous` (absolute URLs or null). `public/pages/`, `public/collections/`, `public/faq/`, `public/hero/`, `public/home-sections/` and a collection's staff item list return bare, unpaginated arrays.
- **Throttling:** the public reads use the per-IP `storefront_read` scope (120/minute, one budget shared with the other storefront reads); the two image streams use the per-IP `storefront_media` scope (600/minute, shared with the catalogue's image streams). Staff endpoints use the project default (1000/hour). A trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
- **Caching:** a successful public read carries `Cache-Control: public, max-age=60`, so a page or collection can appear, change or disappear up to a minute late on a cached copy. Errors carry no public cache header. A collection image served publicly carries `Cache-Control: public, max-age=86400`; its URL changes whenever the collection is edited (`?v=`), so a replaced image is never stale. A staff preview of a not-live collection's image carries `private, no-store`. A blog cover behaves the same way: public and cached for a day while the post is published (its URL changes on every edit of the post), `private, no-store` as a staff preview.
- **Write statuses:** creates (a page, a collection, an item, an FAQ item, a post, a hero slide, a Browse section) answer 201; updates, the reorder and deletes 200.
- **Uploads:** collection images and a blog post's `cover_image` (one optional file; a JSON create without it is fine) are sent as `multipart/form-data` on create or PATCH, **one file per request**: a request carrying two files is refused with `BAD_REQUEST` (400) before anything is saved, so send the second image in its own PATCH. JPEG, PNG or WEBP (checked by decoding, not by file name), at most 5 MB and 40 megapixels; anything else is a `VALIDATION_ERROR` on that field. Send the field as JSON `null` (or an empty multipart value) to clear an image. A replaced or cleared file is deleted from storage. The image is stored re-encoded without its metadata (EXIF position, camera details) under a server-generated name; it keeps its format (a PNG stays PNG) and is not resized or cropped, so upload it at the size the storefront shows it. In a multipart request the other fields travel beside the file as form values: booleans as `true`/`false` (or `1`/`0`), `position` as digits, a datetime as text, and an empty value for `shows_from` / `shows_until` clears it.
- **IDs:** pages, collections, collection items, FAQ items, blog posts, hero slides and Browse sections are UUID strings on the staff surface; a malformed id is `NOT_FOUND` (404), like an unknown one. The public surface addresses a page by its `slug`: lowercase ASCII letters and digits in hyphen-separated groups (`return-policy`), at most 80 characters, unique. A slug may be sent in any case; it is stored and matched lower-case. On the public read any slug that matches no published page — including one that breaks the pattern — is `NOT_FOUND`, never a 400. A deleted page's slug can be used again. Collections and blog posts follow the same slug rules, each in its own namespace (a page, a collection and a post may share a slug); a post's slug may be up to 120 characters. FAQ items have no slug: the public FAQ carries each item's `id`, usable as an anchor.
- **Times:** ISO 8601, UTC (`…Z`). `last_updated_at_bs`, `shows_from_bs`, `shows_until_bs` and `published_at_bs` are the Bikram Sambat date in Nepal time: `{ year, month, day, month_name, display }`, or `null` with their time. A collection's or hero slide's `shows_from` / `shows_until` may be sent with an offset (`2026-12-10T09:00:00+05:45`, `…Z`) or without one, which is read as **Nepal time**.
- **Colours:** `text_color` and `action_color` are `#RRGGBB` (either case on input, stored upper-case) or `""` for none; the storefront keeps its own default then. They are the two colours the storefront's featured collections already carry: `text_color` for the collection's text drawn over its header and card images, `action_color` for its call to action (the card's link and the page's buttons). The server only stores them.
- **Text:** a page's `body`, an FAQ item's `answer` and a blog post's `body` are **CommonMark** Markdown under the same rules; below, "body" means any of the three (the refusal reasons land in `details.answer` for an FAQ answer) (GFM tables and strikethrough are fine to use). Render it with a CommonMark/GFM renderer with raw HTML switched off, and do not turn bare `www.` text into links beyond what GFM does. The server refuses a body that contains:
  - an HTML tag — `<` immediately followed by a letter-led name and then whitespace, `/` or `>` (`<b>`, `</div>`, `<img src=x>`); a comment `<!--`; a declaration `<!DOCTYPE` or `<![CDATA[`; or a processing instruction `<?`. `a < b` (a space after `<`) and an autolink `<https://example.com>` are not tags; `a<b and c>d` is read as a tag, so put a space after `<` in prose. The check reads the raw text, **including inside code spans and fences**: write `&lt;b&gt;` there.
  - a link or image target (`[x](target)`, `[x](<target>)`, a reference definition `[id]: target`, or an autolink `<scheme:…>`) whose scheme is not `http`, `https`, `mailto` or `tel`. Before the check, HTML entities are decoded (`javascript&#58;`), whitespace and control characters are removed, and the scheme is compared ignoring case. A target with no scheme — `/pages/terms`, `#warranty`, `//cdn.example.com/x.png` — is allowed. Relative targets resolve against the storefront's own origin; this module stores no images.
  - The two refusal reasons in `details.body` are fixed strings: `"HTML tags are not allowed; use Markdown."` and `"Links may use http, https, mailto or tel, or a relative path; not <scheme>:."` (with the refused scheme).
  - `title`, `seo_title` and `seo_description` are plain text, not checked for HTML: escape them when rendering. So are an FAQ item's `question` and `topic` and a post's `excerpt` and `author_name`. So are every collection text field (`label`, `card_title`, `page_title`, `tagline`, `description`): render them as text, never as HTML or Markdown. All text is NFC-normalized and trimmed on write; length limits count the text as sent.
- **List/search/filter/order params:** staff page list — `?q=` (case-insensitive substring of title or slug, at most 100 characters; longer is a `VALIDATION_ERROR` with `details.q`); both page lists are ordered by title, then slug. Staff collection list — `?q=` (case-insensitive substring of card title, label or slug, at most 100 characters; longer is a `VALIDATION_ERROR` with `details.q`), ordered by `position`, then card title, then slug; `public/collections/` uses the same order. A collection's items are in their own order (`position`). Staff FAQ list — `?q=` (case-insensitive substring of question or topic, at most 100 characters), in display order (`position`, then creation time, oldest first); `public/faq/` uses the same order. Staff blog list — `?q=` (case-insensitive substring of title or slug, at most 100 characters): never-published drafts first (newest created first), then by `published_at`, newest first, ties by newest created; `public/blog/` is the same without the drafts. A post unpublished and published again keeps its first `published_at`, so it returns to its old place in both lists, not to the top. Staff hero list and `public/hero/` — display order (`position`, then creation time, oldest first). Nothing else filters or sorts.

## 4. Models

**PageAdmin** — `{ id, slug, title, body, seo_title, seo_description, is_published, last_updated_at, last_updated_at_bs:json, created_at, updated_at }`
- `title` at most 200 characters, not blank. `body` at most 100,000 characters, not blank. `seo_title` at most 70 and `seo_description` at most 160, both may be `""`.
- `last_updated_at` is the date shoppers see: set at creation and moved only when `title` or `body` changes. Publishing, unpublishing, a slug change or an SEO edit leave it; `updated_at` moves on every save.

**PageAdminRow** — PageAdmin without `body`: the staff list's rows. Read one page for its body.

**PageLink** — `{ slug, title }`
- One footer link: a published page.

**PagePublic** — `{ slug, title, body, seo_title, seo_description, last_updated_at, last_updated_at_bs:json }`
- A published page as the storefront renders it. `seo_title` / `seo_description` are `""` when unset — fall back to `title` and nothing.

**CollectionAdmin** — `{ id, slug, label, card_title, page_title, tagline, description, header_image_url?, card_image_url?, text_color, action_color, is_published, shows_from?, shows_from_bs?:json, shows_until?, shows_until_bs?:json, is_live, position, item_count, visible_item_count, created_at, updated_at }`
- `label` (menus, at most 40), `card_title` (the home card, at most 80) and `page_title` (the collection page heading, at most 150) are required, not blank. `tagline` (at most 200) and `description` (at most 2,000, plain text) may be `""`.
- `header_image_url` / `card_image_url` are paths on this API (`/api/v1/content/collections/<id>/images/header/?v=…`), or `null` when the image is not set. Prefix them with the API origin.
- **Live** means `is_published` is true and, where set, `shows_from` ≤ now < `shows_until`. `is_live` is that, computed at read time. `shows_until` must be later than `shows_from` when both are set.
- `position` (a whole number ≥ 0, default 0) orders collections; ties go by card title, then slug.
- `item_count` counts every item; `visible_item_count` only those whose product the storefront shows (published, under an active brand, category and department).

**CollectionItem** — `{ id, product: { id, name, slug, status[enum] }, position, is_visible, created_at }`
- One hand-picked product. `status` is the inventory product status. `is_visible` is whether the storefront shows the product now; a hidden item stays in the collection and returns when its product is shown again.
- `position` is 0 for the first item; the list is always in position order.

**CollectionCard** — `{ slug, label, card_title, tagline, card_image_url?, text_color, action_color, product_count }`
- One home featured card. `product_count` counts the products the storefront shows (at least 1 here).

**CollectionPublic** — `{ slug, label, card_title, page_title, tagline, description, header_image_url?, card_image_url?, text_color, action_color, product_count }`
- A collection page's header. `product_count` as in CollectionCard, but may be 0 on a live collection whose products are all hidden: show the header and an empty grid. The products themselves come from the inventory listing (§7, Collection grid).

**FaqAdmin** — `{ id, question, answer, topic, position, is_published, created_at, updated_at }`
- `question` at most 300 characters and `answer` at most 10,000, both required, not blank. `topic` at most 60, may be `""` (no group).
- `position` a whole number 0–1,000,000; omitted on create, it is the highest existing position + 1 (0 for the first item). Positions need not be unique: ties go by creation time, oldest first.
- At most 200 items in all, published or not.

**FaqPublic** — `{ id, question, answer, topic }`
- A published item as the storefront shows it. Group the list by `topic` in the order topics first appear; topics compare as exact text (`Delivery` and `delivery` are two groups, so staff should reuse one spelling). Items with `topic: ""` belong to no group; where that block goes is the storefront's choice.

**BlogAdmin** — `{ id, slug, title, excerpt, body, cover_image_url?, author_name, seo_title, seo_description, is_published, published_at?, published_at_bs?:json, created_at, updated_at }`
- `title` at most 200 and `body` at most 100,000 characters, both required, not blank. `excerpt` at most 300, `author_name` at most 100 (a byline as plain text, not an account), `seo_title` at most 70 and `seo_description` at most 160; each may be `""`.
- `cover_image_url` is a path on this API (`/api/v1/content/blog/<id>/cover/?v=…`), or `null` with no cover. Prefix it with the API origin.
- `published_at` is `null` until the post is first published, then fixed: unpublishing and publishing again keep the first date.

**BlogAdminRow** — BlogAdmin without `body`: the staff list's rows.

**BlogCard** — `{ slug, title, excerpt, cover_image_url?, author_name, published_at, published_at_bs:json }`
- One entry of the public blog list; `published_at` is always set here.

**BlogPostPublic** — `{ slug, title, excerpt, body, cover_image_url?, author_name, seo_title, seo_description, published_at, published_at_bs:json }`
- A published post as the storefront renders it. `seo_title` / `seo_description` are `""` when unset — fall back to `title` and `excerpt`.

**HeroSlideAdmin** — `{ id, product: { id, name, slug, status[enum] }, is_visible, youtube_url, youtube_video_id?, quote, display_price?, is_published, shows_from?, shows_from_bs?:json, shows_until?, shows_until_bs?:json, is_live, position, created_at, updated_at }`
- `youtube_url` is an https YouTube link: `youtube.com` (also `www.`, `m.`) `/watch?v=<id>`, `/shorts/<id>`, `/embed/<id>` or `/live/<id>`, `youtu.be/<id>`, or `youtube-nocookie.com/embed/<id>`; extra query parameters (`&t=42s`) are kept as sent. Hosts match in any case; `http://`, other hosts (`music.youtube.com`, `vimeo.com`), `/v/<id>`, playlist-only and channel links are refused on write. At most 200 characters. `youtube_video_id` is the 11-character id taken from it; it is always set for a slide written through this API, and is `null` only if a stored link can no longer be read (treat that as no video). The embed by id drops a start time: to honour `&t=`, read it from `youtube_url`. A `/shorts/` link is a vertical video.
- `quote` at most 300 characters, required, plain text.
- `display_price` is a 2-decimal string above zero, in NPR, at most 9999999999.99, or `null`. On write it may be a string or a JSON number with at most 2 decimals; `null` or `""` clears it. It is **display only**: never charged, not a deal, never read at checkout. The server does not compare it with the product's price: it may be lower, equal or higher. Show it beside the card's real price (it may read as a "was" price, so show it struck through only when it is higher than the price the card shows); the card's own `price_min`/`price_max` and `deal` stay the truth.
- **Live** is the collection rule: `is_published`, and `shows_from` ≤ now < `shows_until` where set (start included, end excluded). Either end may be left out or lie in the past. `is_visible` says whether the storefront shows the product now: published, under an active brand, category and department; stock does not count. Both are computed at read time. A slide is in the public hero exactly when `is_live && is_visible`.
- The same product may be on more than one slide.
- `position` a whole number 0–1,000,000; omitted on create, highest + 1 (0 for the first). Ties go by creation time. At most 20 slides, live or not.

**HeroSlidePublic** — `{ id, youtube_url, youtube_video_id, quote, display_price?, product: ProductCard }`
- One live slide. `product` is the inventory module's **ProductCard (public)**, exactly as its listing returns it, including the card's live `deal` when there is one: `{ id, name, slug, brand_name, category_slug, short_description, is_featured, default_variant?, price?, compare_at_price?, price_min?, price_max?, availability:[enum], primary_image?:json, rating_average?:number, rating_count, swatches:json, deal?:Deal }`. The `inventory` contract §4 defines each field, `primary_image` and `Deal`.
- No `shows_until` is exposed: the public hero cannot count down to a slide's end.

**HomeSectionAdmin** — `{ id, category: { id, name, slug, is_active }, is_visible, heading, position, is_published, created_at, updated_at }`
- One category pinned to the home Browse section. `heading` is the row title staff typed, `""` when blank (the storefront then shows the category's name), at most 80 characters, normalized and trimmed.
- `is_visible` says whether the storefront shows the category now: the category is active and its department is active (the same rule the inventory listing applies to `?category=<slug>`; a parent category's state is not considered by either). It does not count products: a published, visible section whose category and subcategories have no listed product is still left out of the public read, and this shape does not say so; check the category's listing. A section is on `public/home-sections/` exactly when `is_published && is_visible` and the category (with its subcategories) has at least one product the storefront lists.
- `position` a whole number 0–1,000,000; omitted on create, highest + 1 (0 for the first). Ties go by creation time. One section per category; at most 12 sections, published or not.

**HomeSectionPublic** — `{ id, heading, category: { id, name, slug, image_url? }, products: list[ProductCard] }`
- One Browse row. `heading` is never blank: staff's heading, or the category's `name` when they left it blank. `category` is the navigation's category header (`image_url` is a root-relative, versioned path, or null); link the row's "see all" to the category listing by `category.slug`.
- `products` holds 1 to 16 inventory **ProductCard (public)** objects, exactly as the inventory listing returns them (same shape as HeroSlidePublic's `product`). Order: featured products first, then by product-page views over the last 30 Nepal-time days, then newest published, then newest created (a stable order between reads of unchanged data). Stock does not rank: an out-of-stock product stays in its place with its card's `availability`. Products in the category's subcategories count, exactly as the inventory listing's `?category=<slug>` counts them (it includes descendants), so "see all" lists every product the row draws from. A product may appear in two rows when both its category and a parent are pinned.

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

`GET /api/v1/content/public/collections/` → 200, list[**CollectionCard**] (as `data`):

```json
[
  {
    "slug": "gaming-rigs",
    "label": "Gaming",
    "card_title": "Gaming Rigs",
    "tagline": "Frames, not excuses.",
    "card_image_url": "/api/v1/content/collections/0c7e7a52-3f0e-4f8e-9a52-1d1b2b6f7a10/images/card/?v=1796725200000000",
    "text_color": "#FFFFFF",
    "action_color": "#FF5500",
    "product_count": 12
  }
]
```

`GET /api/v1/content/admin/collections/<id>/` → 200, **CollectionAdmin** (as `data`):

```json
{
  "id": "0c7e7a52-3f0e-4f8e-9a52-1d1b2b6f7a10",
  "slug": "gaming-rigs",
  "label": "Gaming",
  "card_title": "Gaming Rigs",
  "page_title": "Gaming rigs for every budget",
  "tagline": "Frames, not excuses.",
  "description": "Laptops and desktops that hold 144 fps in the games people play.",
  "header_image_url": "/api/v1/content/collections/0c7e7a52-3f0e-4f8e-9a52-1d1b2b6f7a10/images/header/?v=1796725200000000",
  "card_image_url": null,
  "text_color": "#FFFFFF",
  "action_color": "#FF5500",
  "is_published": true,
  "shows_from": "2026-12-10T03:15:00Z",
  "shows_from_bs": { "year": 2083, "month": 8, "day": 24, "month_name": "Mangsir", "display": "2083 Mangsir 24" },
  "shows_until": null,
  "shows_until_bs": null,
  "is_live": false,
  "position": 1,
  "item_count": 14,
  "visible_item_count": 12,
  "created_at": "2026-12-08T10:15:00Z",
  "updated_at": "2026-12-08T10:20:00Z"
}
```

`GET /api/v1/content/admin/collections/<id>/items/` → 200, list[**CollectionItem**] (as `data`):

```json
[
  { "id": "5d2a8c1e-7b3f-4e21-9c0d-2f6a1b8e4c33", "product": { "id": "a3c1e2f4-5b6d-4e7f-8a9b-0c1d2e3f4a5b", "name": "ROG Zephyrus G14", "slug": "rog-zephyrus-g14", "status": "published" }, "position": 0, "is_visible": true, "created_at": "2026-12-08T10:16:00Z" },
  { "id": "9e4b7a2c-1d3f-4b5e-8c6a-7f0e2d1c3b4a", "product": { "id": "b4d2f3a5-6c7e-4f8a-9b0c-1d2e3f4a5b6c", "name": "Legion 7", "slug": "legion-7", "status": "draft" }, "position": 1, "is_visible": false, "created_at": "2026-12-08T10:17:00Z" }
]
```

`GET /api/v1/content/public/collections/gaming-rigs/` → 200, **CollectionPublic** (as `data`):

```json
{
  "slug": "gaming-rigs",
  "label": "Gaming",
  "card_title": "Gaming Rigs",
  "page_title": "Gaming rigs for every budget",
  "tagline": "Frames, not excuses.",
  "description": "Laptops and desktops that hold 144 fps in the games people play.",
  "header_image_url": "/api/v1/content/collections/0c7e7a52-3f0e-4f8e-9a52-1d1b2b6f7a10/images/header/?v=1796725200000000",
  "card_image_url": "/api/v1/content/collections/0c7e7a52-3f0e-4f8e-9a52-1d1b2b6f7a10/images/card/?v=1796725200000000",
  "text_color": "#FFFFFF",
  "action_color": "#FF5500",
  "product_count": 12
}
```

`POST /api/v1/content/admin/collections/<id>/items/` with a product already in it → 409:

```json
{ "success": false, "error": { "code": "CONTENT_COLLECTION_ITEM_DUPLICATE", "message": "This product is already in the collection.", "details": { "product": ["Already in this collection."] } }, "meta": {} }
```

`GET /api/v1/inventory/public/products/?collection=summer-sale` after the collection ended → 400:

```json
{ "success": false, "error": { "code": "VALIDATION_ERROR", "message": "Validation failed.", "details": { "collection": ["Unknown collection."] } }, "meta": {} }
```

The reorder (`PUT …/items/order/` with `{ "items": ["9e4b7a2c-…", "5d2a8c1e-…"] }`) answers 200 with the list[CollectionItem] above in the new order, positions renumbered from 0; an add answers 201 with one CollectionItem.

`GET /api/v1/content/public/faq/` → 200, list[**FaqPublic**] (as `data`):

```json
[
  { "id": "0d6c2b1a-3e4f-4a5b-9c8d-7e6f5a4b3c2d", "question": "Do you deliver outside Kathmandu valley?", "answer": "Yes, anywhere in Nepal. [Message us on WhatsApp](https://wa.me/9779800000000) for a quote.", "topic": "Delivery" },
  { "id": "7f1e2d3c-4b5a-4c6d-8e7f-9a0b1c2d3e4f", "question": "Is there a warranty?", "answer": "Every item carries the brand's warranty. See [our warranty](/pages/warranty).", "topic": "Warranty" }
]
```

`GET /api/v1/content/public/blog/?page=1` → 200, paginated list[**BlogCard**] (the whole body):

```json
{
  "success": true,
  "message": "",
  "data": [
    {
      "slug": "choosing-a-laptop",
      "title": "Choosing a laptop for college",
      "excerpt": "Start with what you run, then pick the screen.",
      "cover_image_url": "/api/v1/content/blog/9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d/cover/?v=1796794200000000",
      "author_name": "Microworld team",
      "published_at": "2026-12-09T05:30:00Z",
      "published_at_bs": { "year": 2083, "month": 8, "day": 23, "month_name": "Mangsir", "display": "2083 Mangsir 23" }
    }
  ],
  "meta": { "count": 1, "page": 1, "page_size": 20, "next": null, "previous": null }
}
```

`GET /api/v1/content/public/blog/choosing-a-laptop/` → 200, **BlogPostPublic** (as `data`): the BlogCard above plus `"body": "# Choosing a laptop\n\nStart with **what you run**."`, `"seo_title": ""` and `"seo_description": ""`.

`GET /api/v1/content/admin/blog/<id>/` → 200, **BlogAdmin** (as `data`), for a draft never published:

```json
{
  "id": "4c3b2a19-0f8e-4d7c-b6a5-948372615a0b",
  "slug": "phones-under-50000",
  "title": "Phones under 50,000",
  "excerpt": "",
  "body": "# Phones under 50,000\n\nThree picks.",
  "cover_image_url": null,
  "author_name": "",
  "seo_title": "",
  "seo_description": "",
  "is_published": false,
  "published_at": null,
  "published_at_bs": null,
  "created_at": "2026-12-09T06:00:00Z",
  "updated_at": "2026-12-09T06:00:00Z"
}
```

`POST /api/v1/content/admin/faq/` past the cap → 400:

```json
{ "success": false, "error": { "code": "CONTENT_FAQ_FULL", "message": "The FAQ holds at most 200 items.", "details": { "question": ["At most 200 items."] } }, "meta": {} }
```

`GET /api/v1/content/public/hero/` → 200, list[**HeroSlidePublic**] (as `data`; the card is abbreviated here — it is the full inventory ProductCard):

```json
[
  {
    "id": "3e2d1c0b-9a8f-4e7d-b6c5-a4b3c2d1e0f9",
    "youtube_url": "https://youtu.be/dQw4w9WgXcQ",
    "youtube_video_id": "dQw4w9WgXcQ",
    "quote": "The laptop that keeps up with you.",
    "display_price": "199999.00",
    "product": { "id": "a3c1e2f4-5b6d-4e7f-8a9b-0c1d2e3f4a5b", "name": "ROG Zephyrus G14", "slug": "rog-zephyrus-g14", "price_min": "185000.00", "price_max": "185000.00", "deal": null }
  }
]
```

`POST /api/v1/content/admin/hero/` → 201, **HeroSlideAdmin** (as `data`; `message` is `""`, as on every hero read and write except a delete, which answers `"Deleted."`):

```json
{
  "id": "3e2d1c0b-9a8f-4e7d-b6c5-a4b3c2d1e0f9",
  "product": { "id": "a3c1e2f4-5b6d-4e7f-8a9b-0c1d2e3f4a5b", "name": "ROG Zephyrus G14", "slug": "rog-zephyrus-g14", "status": "published" },
  "is_visible": true,
  "youtube_url": "https://youtu.be/dQw4w9WgXcQ",
  "youtube_video_id": "dQw4w9WgXcQ",
  "quote": "The laptop that keeps up with you.",
  "display_price": "199999.00",
  "is_published": true,
  "shows_from": "2026-12-10T03:15:00Z",
  "shows_from_bs": { "year": 2083, "month": 8, "day": 24, "month_name": "Mangsir", "display": "2083 Mangsir 24" },
  "shows_until": null,
  "shows_until_bs": null,
  "is_live": false,
  "position": 0,
  "created_at": "2026-12-09T06:00:00Z",
  "updated_at": "2026-12-09T06:00:00Z"
}
```

`POST /api/v1/content/admin/hero/` with 20 slides already → 400 (the other two hero codes have the same shape: `"No such product."` with `details.product: ["Unknown product."]`, and `"The slide must end after it starts."` with `details.shows_until: ["Must be later than shows_from."]`):

```json
{ "success": false, "error": { "code": "CONTENT_HERO_FULL", "message": "The hero holds at most 20 slides.", "details": { "product": ["At most 20 slides."] } }, "meta": {} }
```

`POST /api/v1/content/admin/hero/` with a Vimeo link → 400:

```json
{ "success": false, "error": { "code": "VALIDATION_ERROR", "message": "Validation failed.", "details": { "youtube_url": ["Use an https YouTube video link: youtube.com/watch?v=…, /shorts/…, /embed/…, /live/… or youtu.be/…."] } }, "meta": {} }
```

`GET /api/v1/content/public/home-sections/` → 200, list[**HomeSectionPublic**] (as `data`; the cards are abbreviated here — each is the full inventory ProductCard):

```json
[
  {
    "id": "7b1f0e2d-4c3a-4b5e-9d8f-1a2b3c4d5e6f",
    "heading": "Laptops for every budget",
    "category": { "id": "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a", "name": "Laptops", "slug": "laptops", "image_url": "/api/v1/inventory/categories/5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a/image/?v=1796725200000000" },
    "products": [
      { "id": "a3c1e2f4-5b6d-4e7f-8a9b-0c1d2e3f4a5b", "name": "ROG Zephyrus G14", "slug": "rog-zephyrus-g14", "is_featured": true, "price_min": "185000.00", "price_max": "185000.00", "deal": null }
    ]
  }
]
```

`POST /api/v1/content/admin/home-sections/` `{ "category": "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a", "heading": "Laptops for every budget", "is_published": true }` → 201, **HomeSectionAdmin** (as `data`; `message` is `""`, as on every section read and write except a delete, which answers `"Deleted."`):

```json
{
  "id": "7b1f0e2d-4c3a-4b5e-9d8f-1a2b3c4d5e6f",
  "category": { "id": "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a", "name": "Laptops", "slug": "laptops", "is_active": true },
  "is_visible": true,
  "heading": "Laptops for every budget",
  "position": 0,
  "is_published": true,
  "created_at": "2026-12-11T05:00:00Z",
  "updated_at": "2026-12-11T05:00:00Z"
}
```

`POST /api/v1/content/admin/home-sections/` with a category that is already pinned → 409 (the other two codes have the same shape: `CONTENT_HOME_SECTION_CATEGORY_INVALID` 400 `"No such category."` with `details.category: ["Unknown category."]`, and `CONTENT_HOME_SECTIONS_FULL` 400 `"The home page holds at most 12 Browse sections."` with `details.category: ["At most 12 sections."]`):

```json
{ "success": false, "error": { "code": "CONTENT_HOME_SECTION_CATEGORY_TAKEN", "message": "This category is already pinned to the home page.", "details": { "category": ["Already pinned."] } }, "meta": {} }
```

## 5. Enums

- `CollectionItem.product.status`: `draft | published | archived` — the inventory module's product status, shown so staff can see why an item is hidden.
- Collection image `kind` (path segment): `header | card`.
- FAQ `topic` is free text, not an enum: the storefront shows whatever labels staff type.
- `HeroSlideAdmin.product.status`: `draft | published | archived` — the inventory product status, as on CollectionItem.
- Browse section `heading` and the category names are free text, not enums.

## 6. Dependency order

- A page needs nothing else: create it with a staff token.
- A public page read needs a **published** page.
- A collection needs nothing else. A collection item needs a collection and an inventory product `(external module: inventory)`.
- A public collection read and the collection grid need a **live** collection; a home card also needs at least one visible product in it.
- An FAQ item needs nothing else; the public FAQ shows **published** items.
- A blog post needs nothing else; the public list and read show **published** posts. A cover needs the post to exist (send it on create or in a later PATCH).
- A hero slide needs an inventory product `(external module: inventory)`; the public hero shows it while it is **live** and the product is shown by the storefront.
- A Browse section needs an inventory category `(external module: inventory)`; the public Browse read shows it while it is **published**, the storefront shows the category, and at least one product in it (or a subcategory) is listed.

**Start here:** staff, `POST /api/v1/content/admin/pages/`, `…/admin/collections/`, `…/admin/faq/`, `…/admin/blog/`, `…/admin/hero/` or `…/admin/home-sections/`; storefront, `GET /api/v1/content/public/pages/`, `…/public/collections/`, `…/public/faq/`, `…/public/blog/`, `…/public/hero/` and `…/public/home-sections/`.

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

### Collections — `/api/v1/content/admin/collections/`

**Use it when:** the admin collections screen — the list with state and order, and the form for texts, colours, images and schedule.
**Methods:**
- `GET /api/v1/content/admin/collections/` — paginated list, by position (permission: `content.collection.list`, risk: low)
- `POST /api/v1/content/admin/collections/` — create (permission: `content.collection.create`, risk: medium)
- `GET /api/v1/content/admin/collections/<id>/` — one collection, live or not (permission: `content.collection.read`, risk: low)
- `PATCH /api/v1/content/admin/collections/<id>/` — partial update, including publishing, the window and the images (permission: `content.collection.update`, risk: medium)
- `DELETE /api/v1/content/admin/collections/<id>/` — delete (permission: `content.collection.delete`, risk: medium)
**Send (create/update):**
- create: `slug`, `label`, `card_title`, `page_title` (required); `tagline`, `description`, `text_color`, `action_color` (default `""`); `is_published` (default `false`); `shows_from`, `shows_until` (default `null`); `position` (default 0); `header_image` or `card_image` (a file, multipart, one per request)
- update: any subset of the same fields; `null` clears `shows_from`, `shows_until` or an image
**Returns:** CollectionAdmin (list: list[CollectionAdmin]; delete: `data: {}`).
**Requires state:** an administrator token. Read, update and delete need the collection to exist.
**Side effects:**
- Every write records one audit event `(audit module)`.
- A live collection with a visible product appears at once in `public/collections/`, at `public/collections/<slug>/` and as the inventory listing's `?collection=<slug>` `(cross-module: inventory)`; unpublishing, an ended window or deleting takes it off at once (cached copies for up to a minute). A slug change moves all three.
- A replaced or cleared image file is deleted from storage; deleting a collection deletes its items and image files. Products are never touched.
- Any saved change to the collection's own fields (including `position` and publishing) changes both image URLs (`?v=`); adding, removing or reordering items does not.
- A public image is cached for a day (`max-age=86400`), so a copy may stay in a browser or CDN that long after the collection stops being live; the URL itself answers `NOT_FOUND` at once.
**Notes:**
- A PATCH that changes nothing saves nothing and records no audit event. Fields this module does not accept (`id`, `is_live`, the counts, the `_url` fields) are ignored. `null` clears only `shows_from`, `shows_until`, `header_image` and `card_image`; on any other field (the texts, the colours, `is_published`, `position`) it is a `VALIDATION_ERROR` — send `""` to clear `tagline`, `description` or a colour.
- Delete is permanent.
- Order among collections is set per collection through `position`; there is no bulk reorder of collections.
- Field validation runs first; the window check (`CONTENT_COLLECTION_WINDOW_INVALID`) compares the stored and sent values together, so moving `shows_until` before an existing `shows_from` is refused.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or blank required text, a `slug` not matching the pattern, a field over its length, a colour not `#RRGGBB`, a malformed datetime, a negative `position`, `null` on a field that cannot be cleared, or an image of the wrong type, too large or not an image; per field in `error.details`, keyed by the field sent (`header_image`, `card_image`, never the `_url` names).
- `BAD_REQUEST` (400) — more than one file in one request; nothing is saved.
- `CONTENT_COLLECTION_WINDOW_INVALID` (400) — `shows_until` is not later than `shows_from`.
- `CONTENT_COLLECTION_SLUG_TAKEN` (409) — another collection has this slug.
- `NOT_FOUND` (404) — no collection with this id, or a malformed id.

### Collection items — `/api/v1/content/admin/collections/<id>/items/`

**Use it when:** the collection form's products tab: the product picker and the drag-to-reorder list.
**Methods:**
- `GET /api/v1/content/admin/collections/<id>/items/` — the items in order, unpaginated (permission: `content.collection.list_items`, risk: low)
- `POST /api/v1/content/admin/collections/<id>/items/` — append a product (permission: `content.collection.add_item`, risk: medium)
- `DELETE /api/v1/content/admin/collections/<id>/items/<item_id>/` — take one item out (permission: `content.collection.remove_item`, risk: medium)
**Send (create/update):**
- add: `product` (required) — an inventory product id, any status
**Returns:** list[CollectionItem]; add: CollectionItem (201); remove: `data: {}`.
**Requires state:** an administrator token and the collection. Add needs the product to exist (find it with the inventory module's staff product list); remove needs the item to belong to this collection.
**Side effects:**
- One audit event per add or remove `(audit module)`.
- On a live collection the public card, header count and the inventory listing's `?collection=` change at once `(cross-module: inventory)`.
**Notes:**
- An added item goes to the end. A draft or archived product may be added: it stays hidden (`is_visible: false`) until the storefront shows it.
- A collection holds at most 200 products.
- Removing an item leaves a gap in `position`; order is unaffected. Deleting the product in the inventory module removes it from every collection.
**Errors:**
- `VALIDATION_ERROR` (400) — `product` missing or not a UUID.
- `CONTENT_COLLECTION_ITEM_PRODUCT_INVALID` (400) — no product with this id.
- `CONTENT_COLLECTION_ITEMS_FULL` (400) — the collection already holds 200 products; `error.details.product`.
- `CONTENT_COLLECTION_ITEM_DUPLICATE` (409) — the product is already in this collection.
- `NOT_FOUND` (404) — no such collection, or (remove) no such item in it; malformed ids too.

### Reorder collection items — `/api/v1/content/admin/collections/<id>/items/order/`

**Use it when:** the admin drops a dragged product: save the whole new order.
**Methods:**
- `PUT /api/v1/content/admin/collections/<id>/items/order/` — set the order (permission: `content.collection.order_items`, risk: medium)
**Send (create/update):**
- `items` (required) — every item `id` of this collection, each exactly once, in the new order (`[]` for an empty collection)
**Returns:** list[CollectionItem], in the new order, positions 0, 1, 2, ….
**Requires state:** an administrator token and the collection; `items` must match its current items exactly — re-read the list if another admin added or removed one.
**Side effects:**
- One audit event when the order changed `(audit module)`; none when it did not.
- On a live collection the inventory listing's curated order changes at once `(cross-module: inventory)`.
**Errors:**
- `VALIDATION_ERROR` (400) — `items` missing, not a list, or holding a non-UUID.
- `CONTENT_COLLECTION_ORDER_INVALID` (400) — an item missing, repeated or not in this collection; `error.details.items` is the one fixed string `"Must list every item of this collection exactly once."` and does not say which case — re-read the items and resend.
- `NOT_FOUND` (404) — no such collection.

### Live collections — `/api/v1/content/public/collections/` — **PUBLIC**

**Use it when:** the storefront home's featured cards, and any menu that lists collections.
**Methods:**
- `GET /api/v1/content/public/collections/` — the live collections that have at least one visible product, by position (permission: `content.storefront.collections`, risk: low)
**Send (create/update):** none.
**Returns:** list[CollectionCard] — unpaginated; `[]` when none is live.
**Requires state:** none.
**Side effects:** none.
**Notes:**
- Link each card to the storefront's `/featured/<slug>` route. Use `text_color` / `action_color` when set, else the storefront's defaults.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — wait for `Retry-After`; keep the last list.

### Live collection — `/api/v1/content/public/collections/<slug>/` — **PUBLIC**

**Use it when:** the storefront collection page's header: header image, page title, tagline and description in the collection's colours.
**Methods:**
- `GET /api/v1/content/public/collections/<slug>/` — one live collection (permission: `content.storefront.collection`, risk: low)
**Send (create/update):** none.
**Returns:** CollectionPublic.
**Requires state:** the collection exists and is live.
**Side effects:** none.
**Notes:**
- Load the grid in parallel from the inventory listing with `?collection=<slug>` (next block).
**Errors:**
- `NOT_FOUND` (404) — unknown slug, or the collection is not live: show the not-found page.
- `RATE_LIMIT_EXCEEDED` (429) — retry after `Retry-After`.

### Collection grid — `/api/v1/inventory/public/products/?collection=<slug>` — **PUBLIC** `(external module: inventory)`

**Use it when:** the products on a collection page, with the catalogue's filter sidebar and sort menu.
**Methods:**
- `GET /api/v1/inventory/public/products/?collection=<slug>` — the inventory listing scoped to the collection (permission: `inventory.storefront.browse`, risk: low)
**Send (create/update):** none.
**Returns:** the inventory listing's paginated list of ProductCard, with Facets under `meta.facets` when `include_facets=true`. These shapes, every filter parameter, the full `ordering` set, page size (default 20, max 100) and the parameter errors are the inventory module's: `inventory/docs/INTEGRATION.md` §3 (List/search/filter/order params), §4 (ProductCard, Facets, worked examples) and §7 (Storefront product listing). Read them before building the grid.
**Requires state:** the collection is live.
**Side effects:** none.
**Notes:**
- Only the collection's products the storefront shows; every other listing filter and `?q=` narrows within them, and facets count within them. Without other filters `meta.count` equals the collection's `product_count`, give or take a minute of caching on either side.
- Default order is the admin's (`ordering=curated`, "Featured order"); any other `ordering` value (`newest`, `price_asc`, `price_desc`, `featured`, `name`, `rating`, `popular`, `discount`) sorts the collection's products that way. `curated` without `collection` is a `VALIDATION_ERROR` on `ordering`.
- `collection` is matched ignoring case. Throttled like any listing: `storefront_read`, plus `storefront_search` when `q` is sent.
- The header (`public/collections/<slug>/`) and the grid are cached separately for up to a minute each, so around the moment a collection ends one can still answer while the other already refuses. Treat either refusal as "the collection has ended".
**Errors:**
- `VALIDATION_ERROR` (400) — `error.details.collection` is `["Unknown collection."]` for an unknown, malformed or not-live slug (they are not told apart); other keys are the other listing parameters' errors.
- `RATE_LIMIT_EXCEEDED` (429) — retry after `Retry-After`.

### Collection image — `/api/v1/content/collections/<id>/images/<kind>/` — **PUBLIC**

**Use it when:** the `<img src>` of a card or header; always use the `_url` field from a response, which carries `?v=`.
**Methods:**
- `GET /api/v1/content/collections/<id>/images/<kind>/` — the image bytes, `kind` `header` or `card` (permission: `content.storefront.collection_image`, risk: low)
**Send (create/update):** none.
**Returns:** the raw image (`image/jpeg`, `image/png` or `image/webp`), not an envelope.
**Requires state:** the collection is live and has that image. A staff Bearer token may fetch it from a collection that is not live (the admin preview). An `<img>` tag cannot send that header, so the admin fetches the bytes with its token and shows them through an object URL (`URL.createObjectURL`); a plain `<img src>` works only while the collection is live.
**Side effects:** none.
**Notes:**
- The answer carries `Cache-Control: public, max-age=86400` whenever the collection is live, for staff too; a staff preview of a not-live collection carries `private, no-store`.
**Errors:**
- `NOT_FOUND` (404, JSON envelope) — unknown or malformed id, an unknown `kind`, no such image, or the collection is not live and the caller is not staff.
- `RATE_LIMIT_EXCEEDED` (429) — the `storefront_media` budget.

### FAQ items — `/api/v1/content/admin/faq/`

**Use it when:** the admin FAQ screen — the list in display order with published state, and the form for a question, its answer, topic and position.
**Methods:**
- `GET /api/v1/content/admin/faq/` — paginated list, in display order (permission: `content.faq_item.list`, risk: low)
- `POST /api/v1/content/admin/faq/` — create (permission: `content.faq_item.create`, risk: medium)
- `GET /api/v1/content/admin/faq/<id>/` — one item, published or not (permission: `content.faq_item.read`, risk: low)
- `PATCH /api/v1/content/admin/faq/<id>/` — partial update, including `position` and `is_published` (permission: `content.faq_item.update`, risk: medium)
- `DELETE /api/v1/content/admin/faq/<id>/` — delete (permission: `content.faq_item.delete`, risk: medium)
**Send (create/update):**
- create: `question` (required), `answer` (required), `topic`, `position` (default: last), `is_published` (default `false`)
- update: any subset of the same fields
**Returns:** FaqAdmin (list: list[FaqAdmin]; delete: `data: {}`).
**Requires state:** an administrator token. Create needs fewer than 200 items; read, update and delete need the item to exist.
**Side effects:**
- Every write records one audit event `(audit module)`.
- A published item appears in `public/faq/` at once; unpublishing or deleting removes it (cached copies may show it for up to a minute).
**Notes:**
- Reordering is one PATCH per moved item (`{ position }`); there is no bulk reorder. After a drag, PATCH each item whose position changed, or renumber all of them.
- A PATCH that changes nothing saves nothing and records no audit event. Fields this module does not accept (`id`, `created_at`, …) are ignored. `null` is refused for every field; send `""` to clear `topic`. Field validation runs first; the answer's safety and the 200-item cap are checked once the fields are valid. `is_published` takes a boolean or the strings `"true"`/`"false"`.
- Delete is permanent.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or blank `question` or `answer`, a field over its length, a `position` that is not a whole number from 0 to 1,000,000, or `?q=` over 100 characters; per field in `error.details`.
- `CONTENT_FAQ_ANSWER_UNSAFE` (400) — the answer has an HTML tag or an unsafe link target; `error.details.answer` says which. Nothing is saved.
- `CONTENT_FAQ_FULL` (400) — 200 items already exist; delete one first.
- `NOT_FOUND` (404) — no item with this id, or a malformed id.

### Storefront FAQ — `/api/v1/content/public/faq/` — **PUBLIC**

**Use it when:** the storefront FAQ page, and short "questions" blocks elsewhere (filter the list by `topic` on the client).
**Methods:**
- `GET /api/v1/content/public/faq/` — every published item in display order (permission: `content.storefront.faq`, risk: low)
**Send (create/update):** none.
**Returns:** list[FaqPublic] — unpaginated, at most 200; `[]` when nothing is published.
**Requires state:** none.
**Side effects:** none.
**Notes:**
- Render `answer` as Markdown with raw HTML off; `question` and `topic` are plain text.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — wait for `Retry-After`; keep the last list.

### Blog posts — `/api/v1/content/admin/blog/`

**Use it when:** the admin blog screen — the list with published state and date, and the editor with its Markdown preview, cover upload and publish toggle.
**Methods:**
- `GET /api/v1/content/admin/blog/` — paginated list without bodies, drafts first, then newest published (permission: `content.blog_post.list`, risk: low)
- `POST /api/v1/content/admin/blog/` — create, JSON or multipart with the cover (permission: `content.blog_post.create`, risk: medium)
- `GET /api/v1/content/admin/blog/<id>/` — one post with its body, published or not (permission: `content.blog_post.read`, risk: low)
- `PATCH /api/v1/content/admin/blog/<id>/` — partial update, including `is_published` and the cover (permission: `content.blog_post.update`, risk: medium)
- `DELETE /api/v1/content/admin/blog/<id>/` — delete the post and its cover (permission: `content.blog_post.delete`, risk: medium)
**Send (create/update):**
- create: `slug` (required), `title` (required), `body` (required), `excerpt`, `cover_image` (a file), `author_name`, `seo_title`, `seo_description`, `is_published` (default `false`)
- update: any subset of the same fields; `cover_image: null` (JSON) or an empty multipart value clears the cover
**Returns:** BlogAdmin (list: list[BlogAdminRow]; delete: `data: {}`).
**Requires state:** an administrator token. Read, update and delete need the post to exist.
**Side effects:**
- Every write records one audit event `(audit module)`.
- The first time a post is published (on create or by PATCH), `published_at` is set to now and never changes after.
- A published post is public at once in `public/blog/` and at `public/blog/<slug>/`; unpublishing or deleting takes it off at once (cached copies may show it for up to a minute). A slug change moves its public address: the old one answers `NOT_FOUND`.
- A replaced or cleared cover file, and a deleted post's cover, are deleted from storage.
**Notes:**
- Preview an unpublished post from this module's read; show its cover through the staff preview of the cover stream.
- A PATCH that changes nothing saves nothing and records no audit event. Fields this module does not accept — `published_at`, `id`, `created_at`, … — are ignored: `published_at` cannot be set by hand. `null` is refused for every field except `cover_image`; send `""` to clear a text field. Field validation runs first; the body's safety and the slug's uniqueness are checked once the fields are valid. `is_published` takes a boolean or the strings `"true"`/`"false"`.
- A deleted post's slug can be used again. A slug change to a slug another post holds is `CONTENT_BLOG_SLUG_TAKEN`.
- Delete is permanent.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or blank `title` or `body`, a `slug` not matching the pattern, a field over its length, a cover that is not a JPEG, PNG or WEBP up to 5 MB and 40 megapixels, or `?q=` over 100 characters; per field in `error.details`.
- `BAD_REQUEST` (400) — more than one file in the request.
- `CONTENT_BLOG_BODY_UNSAFE` (400) — the body has an HTML tag or an unsafe link target; `error.details.body` says which. Nothing is saved.
- `CONTENT_BLOG_SLUG_TAKEN` (409) — another post has this slug (on create or a slug change); `error.details.slug` is `["Already in use."]`.
- `NOT_FOUND` (404) — no post with this id, or a malformed id.

### Published blog posts — `/api/v1/content/public/blog/` — **PUBLIC**

**Use it when:** the storefront blog index and a "latest posts" strip (`?page_size=3`; with no posts it answers 200 with `[]`, so hide the strip).
**Methods:**
- `GET /api/v1/content/public/blog/` — published posts, newest first (permission: `content.storefront.blog_posts`, risk: low)
**Send (create/update):** none.
**Returns:** list[BlogCard] — paginated (`?page=`, `?page_size=`, default 20, max 100).
**Requires state:** none.
**Side effects:** none.
**Errors:**
- `NOT_FOUND` (404) — a `page` past the end.
- `RATE_LIMIT_EXCEEDED` (429) — retry after `Retry-After`.

### Published blog post — `/api/v1/content/public/blog/<slug>/` — **PUBLIC**

**Use it when:** the storefront post page: cover, title, byline, date with its BS twin, and the Markdown body.
**Methods:**
- `GET /api/v1/content/public/blog/<slug>/` — one published post (permission: `content.storefront.blog_post`, risk: low)
**Send (create/update):** none.
**Returns:** BlogPostPublic.
**Requires state:** the post exists and is published.
**Side effects:** none.
**Notes:**
- Render `body` as Markdown with raw HTML off; use `seo_title` and `seo_description` for the document head when set.
**Errors:**
- `NOT_FOUND` (404) — unknown slug, or the post is unpublished: show the storefront's not-found page.
- `RATE_LIMIT_EXCEEDED` (429) — retry after `Retry-After`.

### Blog cover — `/api/v1/content/blog/<id>/cover/` — **PUBLIC**

**Use it when:** the `<img src>` of a post's cover; always use `cover_image_url` from a response, which carries `?v=`.
**Methods:**
- `GET /api/v1/content/blog/<id>/cover/` — the image bytes (permission: `content.storefront.blog_cover`, risk: low)
**Send (create/update):** none.
**Returns:** the raw image (`image/jpeg`, `image/png` or `image/webp`), not an envelope.
**Requires state:** the post is published and has a cover. A staff Bearer token may fetch an unpublished post's cover (the admin preview), through an object URL as for collection images.
**Side effects:** none.
**Notes:**
- `Cache-Control: public, max-age=86400` while the post is published, for staff too; `private, no-store` for a staff preview of an unpublished post.
**Errors:**
- `NOT_FOUND` (404, JSON envelope) — unknown or malformed id, no cover, or the post is unpublished and the caller is not staff. A staff token that has expired, been revoked or is held at a credential gate counts as no token here, so an admin preview that 404s on a draft may mean the token needs refreshing: refresh it and retry once.
- `RATE_LIMIT_EXCEEDED` (429) — the `storefront_media` budget.

### Hero slides — `/api/v1/content/admin/hero/`

**Use it when:** the admin home hero screen — the slides in order with their state, and the form for a product, video, quote, display price, window and position.
**Methods:**
- `GET /api/v1/content/admin/hero/` — paginated list, in display order (permission: `content.hero_slide.list`, risk: low)
- `POST /api/v1/content/admin/hero/` — create (permission: `content.hero_slide.create`, risk: medium)
- `GET /api/v1/content/admin/hero/<id>/` — one slide, live or not (permission: `content.hero_slide.read`, risk: low)
- `PATCH /api/v1/content/admin/hero/<id>/` — partial update, including the product, `is_published`, the window and `position` (permission: `content.hero_slide.update`, risk: medium)
- `DELETE /api/v1/content/admin/hero/<id>/` — delete (permission: `content.hero_slide.delete`, risk: medium)
**Send (create/update):**
- create: `product` (an inventory product id, required), `youtube_url` (required), `quote` (required), `display_price`, `is_published` (default `false`), `shows_from`, `shows_until`, `position` (default: last)
- update: any subset of the same fields; `null` clears `display_price`, `shows_from` or `shows_until`
**Returns:** HeroSlideAdmin (list: list[HeroSlideAdmin]; delete: `data: {}`).
**Requires state:** an administrator token. Create needs fewer than 20 slides and an existing product (any status); read, update and delete need the slide to exist.
**Side effects:**
- Every write records one audit event `(audit module)`.
- A live slide whose product the storefront shows appears in `public/hero/` at once; unpublishing, ending its window or deleting removes it (cached copies may show it for up to a minute).
- Nothing about the product changes: `display_price` is never charged and creates no deal.
- Deleting the product in the inventory module deletes its slides `(external module: inventory)`.
**Notes:**
- Pick the product with the inventory staff product list; a slide may be staged for a draft product and shows once the product is published.
- Reordering is one PATCH per moved slide (`{ position }`).
- A PATCH that changes nothing saves nothing and records no audit event. Fields this module does not accept are ignored. Field validation runs first; the product, the window and the 20-slide cap are checked once the fields are valid. A PATCH of one window end is checked against the stored other end.
- Send JSON. `null` on `product`, `youtube_url`, `quote`, `is_published` or `position` is a `VALIDATION_ERROR`; `is_published` also accepts `"true"` / `"false"`.
- The list takes no `?q=` or other filter; unknown params are ignored. With at most 20 slides, `?page_size=20` returns them all.
- Deleting the product deletes its slides without an audit event of this module; the inventory product delete is audited there.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing field on create, a `youtube_url` that is not a YouTube video link, a blank `quote`, a `display_price` that is not a positive amount with at most 2 decimals, a malformed `product` id or datetime, a `position` outside 0–1,000,000; per field in `error.details`.
- `CONTENT_HERO_PRODUCT_INVALID` (400) — no product with this id; `error.details.product`.
- `CONTENT_HERO_WINDOW_INVALID` (400) — `shows_until` is not later than `shows_from`.
- `CONTENT_HERO_FULL` (400) — 20 slides already exist; delete one first.
- `NOT_FOUND` (404) — no slide with this id, or a malformed id.

### Home hero — `/api/v1/content/public/hero/` — **PUBLIC**

**Use it when:** the storefront home page's rotating hero.
**Methods:**
- `GET /api/v1/content/public/hero/` — the live slides with their product cards (permission: `content.storefront.hero`, risk: low)
**Send (create/update):** none.
**Returns:** list[HeroSlidePublic] — unpaginated, at most 20, in display order; `[]` when nothing is live (hide the hero).
**Requires state:** none.
**Side effects:** none.
**Notes:**
- Embed the video by `youtube_video_id` (e.g. `https://www.youtube-nocookie.com/embed/<id>`); `youtube_url` is the link as staff entered it.
- Link the slide to the product page by `product.slug`. Show `display_price` only as a figure beside the card's price; never pre-fill a cart or a WhatsApp message with it as the price.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — wait for `Retry-After`; keep the last slides.

### Browse sections — `/api/v1/content/admin/home-sections/`

**Use it when:** the admin home page screen's "Browse" panel — the pinned categories in order with their state, and the form to pin a category with an optional heading, publish it and move it.
**Methods:**
- `GET /api/v1/content/admin/home-sections/` — paginated list, in display order (permission: `content.home_section.list`, risk: low)
- `POST /api/v1/content/admin/home-sections/` — pin a category (permission: `content.home_section.create`, risk: medium)
- `GET /api/v1/content/admin/home-sections/<id>/` — one section, published or not (permission: `content.home_section.read`, risk: low)
- `PATCH /api/v1/content/admin/home-sections/<id>/` — partial update, including the category, `heading`, `is_published` and `position` (permission: `content.home_section.update`, risk: medium)
- `DELETE /api/v1/content/admin/home-sections/<id>/` — unpin (permission: `content.home_section.delete`, risk: medium)
**Send (create/update):**
- create: `category` (an inventory category id, required), `heading` (default `""`), `is_published` (default `false`), `position` (default: last)
- update: any subset of the same fields
**Returns:** HomeSectionAdmin (list: list[HomeSectionAdmin]; delete: `data: {}`).
**Requires state:** an administrator token. Create needs fewer than 12 sections and an existing category (active or not) that no other section pins; read, update and delete need the section to exist. An update that changes `category` needs a category no other section pins (else `CONTENT_HOME_SECTION_CATEGORY_TAKEN`, 409).
**Side effects:**
- Every write records one audit event `(audit module)`.
- A published section on a visible category with listed products appears in `public/home-sections/` at once; unpublishing or deleting removes it (cached copies may show it for up to a minute).
- Nothing about the category or its products changes. Which products a row shows is decided by the inventory module at read time: featuring a product or a rise in its page views moves it up.
- Deleting the category in the inventory module deletes its section `(external module: inventory)`.
**Notes:**
- Pick the category from the inventory staff category list; a section may be staged for an inactive category and shows once the category (and its department) is active.
- Reordering is one PATCH per moved section (`{ position }`). Setting a position never shifts the other sections: two sections may share a position (ties go by creation time), so send each moved section its new number.
- A PATCH that changes nothing saves nothing and records no audit event. Fields this module does not accept are ignored. Field validation runs first; the category and the 12-section cap are checked once the fields are valid.
- Send JSON. `null` on `category`, `heading`, `is_published` or `position` is a `VALIDATION_ERROR`; send `""` to clear `heading`.
- The list takes no `?q=` or other filter; unknown params are ignored. With at most 12 sections, `?page_size=12` returns them all.
**Errors:**
- `VALIDATION_ERROR` (400) — a missing or malformed `category` on create, a `heading` over 80 characters, a `position` outside 0–1,000,000.
- `CONTENT_HOME_SECTION_CATEGORY_INVALID` (400) — no category with this id; `error.details.category`.
- `CONTENT_HOME_SECTION_CATEGORY_TAKEN` (409) — another section already pins this category; `error.details.category`.
- `CONTENT_HOME_SECTIONS_FULL` (400) — 12 sections already exist; unpin one first.
- `NOT_FOUND` (404) — no section with this id, or a malformed id.

### Home Browse — `/api/v1/content/public/home-sections/` — **PUBLIC**

**Use it when:** the storefront home page's Browse section: one row per pinned category, each a strip of up to 16 product cards with a "see all" link to the category.
**Methods:**
- `GET /api/v1/content/public/home-sections/` — the published sections with their categories and top products (permission: `content.storefront.home_sections`, risk: low)
**Send (create/update):** none.
**Returns:** list[HomeSectionPublic] — unpaginated, at most 12, in display order; `[]` when nothing is pinned or shown (hide the section).
**Requires state:** none.
**Side effects:** none.
**Notes:**
- Sections whose category is hidden (inactive, or its department is) or has no listed product are left out silently; the row count may be lower than the pins staff see.
- Each row holds at most 16 cards. For the full list, open the inventory listing with `?category=<category.slug>` `(external module: inventory)`.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — wait for `Retry-After`; keep the last rows.

## 8. Flows

**Publish a policy page (staff)**
1. `POST /api/v1/content/admin/pages/` `{ slug: "return-policy", title: "Return policy", body: "# Returns…" }` → 201 PageAdmin, `is_published: false`; keep `id`.
   - `CONTENT_PAGE_BODY_UNSAFE` → remove the HTML or the link named in `error.details.body`.
   - `CONTENT_PAGE_SLUG_TAKEN` → edit the existing page instead, or choose another slug.
2. Preview: `GET /api/v1/content/admin/pages/<id>/` → render `body` as the storefront would.
3. `PATCH /api/v1/content/admin/pages/<id>/` `{ is_published: true }` → 200; the page is live at `public/pages/return-policy/` and in the footer list.

**Build a collection (staff)**
1. `POST /api/v1/content/admin/collections/` `{ slug: "gaming-rigs", label: "Gaming", card_title: "Gaming Rigs", page_title: "Gaming rigs for every budget", text_color: "#FFFFFF", action_color: "#FF5500" }` → 201 CollectionAdmin; keep `id`.
   - `CONTENT_COLLECTION_SLUG_TAKEN` → edit the existing collection or choose another slug.
   - `VALIDATION_ERROR` on a colour → use `#RRGGBB`.
2. `PATCH /api/v1/content/admin/collections/<id>/` multipart `header_image=<file>`, then again with `card_image=<file>` → 200 each.
   - `VALIDATION_ERROR` on the image → JPEG, PNG or WEBP up to 5 MB. `BAD_REQUEST` → one file per request.
3. For each product: `POST /api/v1/content/admin/collections/<id>/items/` `{ product: <product id> }` → 201 CollectionItem.
   - `CONTENT_COLLECTION_ITEM_DUPLICATE` → already in; skip.
4. After a drag: `PUT /api/v1/content/admin/collections/<id>/items/order/` `{ items: [<item ids in the new order>] }` → 200.
   - `CONTENT_COLLECTION_ORDER_INVALID` → re-read the items and retry.
5. `PATCH /api/v1/content/admin/collections/<id>/` `{ is_published: true, shows_from: "2026-12-10T09:00:00", shows_until: "2026-12-31T23:59:59" }` → 200; live from 09:00 Nepal time.
   - `CONTENT_COLLECTION_WINDOW_INVALID` → the end must follow the start.

**Browse a collection (visitor)**
1. Home: `GET /api/v1/content/public/collections/` → one card per live collection; link by `slug`.
2. `/featured/gaming-rigs`: `GET /api/v1/content/public/collections/gaming-rigs/` → CollectionPublic for the header, and in parallel `GET /api/v1/inventory/public/products/?collection=gaming-rigs&include_facets=true` → the grid in the admin's order with facets.
   - `NOT_FOUND` on the header or `VALIDATION_ERROR` on `collection` → the collection ended or was unpublished; show the not-found page.
3. Filters and sorts: add the listing's own params (`brands=`, `price_max=`, `ordering=price_asc`, …) with `collection=gaming-rigs` kept.

**Read a policy before buying (visitor)**
1. Footer: `GET /api/v1/content/public/pages/` → links by `slug`.
2. `GET /api/v1/content/public/pages/return-policy/` → PagePublic; show `title`, the rendered `body` and "Last updated `last_updated_at_bs.display`".
   - `NOT_FOUND` → the page was unpublished or renamed; show the not-found page and reload the footer list.

**Set up the home hero (staff)**
1. Find the product with the inventory staff product list `(external module: inventory)`; keep its `id`.
2. `POST /api/v1/content/admin/hero/` `{ product: <id>, youtube_url: "https://youtu.be/dQw4w9WgXcQ", quote: "The laptop that keeps up with you.", display_price: "199999.00", is_published: true, shows_from: "2026-12-10T09:00:00" }` → 201 HeroSlideAdmin, `is_live: false` until 09:00 Nepal time.
   - `VALIDATION_ERROR` on `youtube_url` → paste an https YouTube watch, shorts, embed, live or youtu.be link.
   - `CONTENT_HERO_PRODUCT_INVALID` → the product was deleted; pick another.
   - `CONTENT_HERO_FULL` → delete an old slide first.
3. Check `is_visible`: `false` means the product is a draft or archived, or its brand, category or department is inactive; the slide will not show until the storefront shows the product. The slide is on the public hero exactly when `is_live && is_visible`.
4. Reorder: `PATCH /api/v1/content/admin/hero/<id>/` `{ position: <n> }` per moved slide.

**Write and publish a blog post (staff)**
1. `POST /api/v1/content/admin/blog/` `{ slug: "choosing-a-laptop", title: "Choosing a laptop for college", body: "# Choosing a laptop…", excerpt: "Start with what you run." }` → 201 BlogAdmin, `is_published: false`, `published_at: null`; keep `id`.
   - `CONTENT_BLOG_BODY_UNSAFE` → remove the HTML or the link named in `error.details.body`.
   - `CONTENT_BLOG_SLUG_TAKEN` → choose another slug.
2. `PATCH /api/v1/content/admin/blog/<id>/` multipart `cover_image=<file>` → 200 with `cover_image_url`.
   - `VALIDATION_ERROR` on `cover_image` → JPEG, PNG or WEBP up to 5 MB.
3. `PATCH /api/v1/content/admin/blog/<id>/` `{ is_published: true }` → 200, `published_at` set; on this first publish the post leads `public/blog/`. (Republishing a post unpublished later keeps its first date and its old place.)

**See the home hero (visitor)**
1. Home: `GET /api/v1/content/public/hero/` → rotate the slides in order; embed each video by `youtube_video_id`; show `quote`, the card, and `display_price` when set.
   - `[]` → hide the hero.
2. Click: open `product.slug`'s product page (inventory's product detail).

**Pin categories to the home Browse section (staff)**
1. Pick a category from the inventory staff category list `(external module: inventory)`; keep its `id`.
2. `POST /api/v1/content/admin/home-sections/` `{ category: <id>, heading: "Laptops for every budget", is_published: true }` → 201 HomeSectionAdmin; keep `id`.
   - `CONTENT_HOME_SECTION_CATEGORY_TAKEN` → the category is already pinned; edit that section instead.
   - `CONTENT_HOME_SECTION_CATEGORY_INVALID` → the category was deleted; pick another.
   - `CONTENT_HOME_SECTIONS_FULL` → unpin a section first.
3. Check `is_visible`: `false` means the category or its department is inactive; the row will not show until both are active.
4. Reorder: `PATCH /api/v1/content/admin/home-sections/<id>/` `{ position: <n> }` per moved section. Unpin: `DELETE /api/v1/content/admin/home-sections/<id>/`.

**Browse from the home page (visitor)**
1. Home: `GET /api/v1/content/public/home-sections/` → one row per section, in order: `heading`, then the `products` cards.
   - `[]` → hide the Browse section.
2. Card click: open `product.slug`'s product page (inventory's product detail).
3. "See all": open the category listing, `GET /api/v1/inventory/public/products/?category=<category.slug>` `(external module: inventory)`.

**Read the FAQ and the blog (visitor)**
1. FAQ page: `GET /api/v1/content/public/faq/` → group by `topic` in first-appearance order; render each `answer` as Markdown.
2. Blog index: `GET /api/v1/content/public/blog/?page=1` → BlogCards; follow `meta.next` for more.
   - `NOT_FOUND` on a page → past the end; stop paging.
3. Post: `GET /api/v1/content/public/blog/<slug>/` → BlogPostPublic; the cover from `cover_image_url`.
   - `NOT_FOUND` → the post was unpublished or renamed; show the not-found page.

## 9. Gaps

- **No saved-filter collections.** A collection is hand-picked (owner decision, 2026-12-08); "every laptop under 100,000" must be picked product by product, or linked as a plain listing URL.
- **No bulk add.** Products are added one request at a time.
- **No bulk reorder of collections.** Each collection's `position` is set by its own PATCH.
- **No SEO fields or end date on the public collection.** CollectionPublic has no `seo_title` / `seo_description` (use `page_title` and `tagline` in the document head) and no `shows_until`, so a "featured until" label is not possible.
- **Thin item rows.** CollectionItem's product is `{ id, name, slug, status }`; images, prices and SKUs come from the inventory staff product list.
- **No image size guidance.** The server neither crops nor resizes; the storefront's own layout decides the header and card proportions.
- **No "difference" tiles or megamenu columns.** Of storefront CON-3 only the home hero is built; the rest waits for the storefront's field lists.
- **Hero slides carry no image of their own and no link other than the product.** The picture is the product card's; a slide cannot point at a collection or a page.
- **No hero video check.** The server checks the URL's form, not that the video exists or is embeddable.
- **No hero rotation hints.** The interval, autoplay and sound are the storefront's choice; the server sends only the order.
- **No price guard on `display_price`.** It is not compared with the product's price; the storefront decides whether to show it struck through.
- **No `start_seconds` on a slide.** A start time lives only inside `youtube_url` (`&t=`).
- **No page order.** Both lists are by title; the footer cannot choose its own order.
- **No edit history or scheduled publishing.** The audit log records who changed a page and when, not the old text; publishing is immediate (`concepts/content.txt` Out of scope).
- **No redirect after a slug change.** The old slug answers `NOT_FOUND`.
- **Not-found is the generic `NOT_FOUND`.** This module declares no per-resource not-found code.
- **No blog categories, tags, comments, related products or scheduled publishing** (`concepts/content.txt`, revision 2026-12-09). Publishing is immediate; `published_at` cannot be set by hand.
- **No blog search or filter on the public list.** It is newest first only.
- **No FAQ topic order.** Topics appear in the order of their first item; to move a topic, move its items.
- **No bulk FAQ reorder.** Positions are set one item at a time: a drag is several PATCHes, each audited and each counted against the staff rate budget, and a failure partway leaves a mixed order (re-read the list and retry).
- **No topic list.** There is no endpoint listing the topics in use; collect them from the staff list.
- **No cover alt text or image size.** A post has no alt-text field (use `title`), and no width or height is returned; the full-size image is served (no thumbnails).
- **No images inside a post body.** This module stores no inline images; a relative image path in the body resolves against the storefront's own origin.
- **No public `updated_at` or post id.** A storefront cannot show "updated on"; public posts are addressed by `slug` only.
- **No hand-picked products in a Browse row.** The row is ranked automatically (featured, then page views, then newest); to choose products by hand, use a collection. Staff steer a row by featuring products in the inventory module.
- **No bulk reorder of Browse sections.** Positions are set one section at a time: a drag is several PATCHes, each audited, and a failure partway leaves a mixed order (re-read the list and retry).
- **No signal for an empty row.** HomeSectionAdmin does not say whether the category has listed products; a published, visible section with none is silently absent from the public read.
- **No per-row product count.** Every Browse row holds up to 16 cards; the storefront may show fewer.
- **No Browse row image or colour.** A row carries the category's own image only.
- **No concurrency control on edits.** Two editors saving the same item or post overwrite each other field by field; the last save wins.
