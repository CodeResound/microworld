# FLOWS — Content

**Owner app:** `content`
**Updated:** 2026-12-11
**Purpose:** The user-flow binding layer for the content app — connects the product intent in
`concepts/content.txt` to the callable endpoints in `backend/content/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **Pages and collections (ROADMAP.md §20 Phases 3–4).** Policy pages and curated collections
> (`concepts/content.txt` flows 1–4) are live. A collection page's product grid is the inventory
> listing with `?collection=<slug>`, bound here as a cross-app step.
>
> **FAQ and blog (ROADMAP.md §21 Phase 5).** The FAQ and the blog (`concepts/content.txt`,
> revision 2026-12-09) are live: two staff flows and one visitor flow below.
>
> **Home hero (ROADMAP.md §21 Phase 6).** Rotating hero slides (`concepts/content.txt`, revision
> 2026-12-09, home hero) are live: one staff flow and one visitor flow below.
>
> **Home Browse sections (owner request 2026-12-11).** Categories pinned to the home page
> (`concepts/content.txt`, revision 2026-12-11) are live: one staff flow and one visitor flow below.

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

## Flow: Build a collection

- **Actor:** Admin
- **Goal:** Put a hand-picked, ordered set of products on the storefront as a featured page and home card, optionally for a set period.
- **Entry point:** Admin / Collections

**Steps:**

1. **Admin / Collections** — load the list →
   `GET /api/v1/content/admin/collections/?q=<term>` (`content.collection.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Each row shows `is_live`, `position`, `item_count` and `visible_item_count`.
2. **Admin / Collections (form)** — create it unpublished with its texts and colours →
   `POST /api/v1/content/admin/collections/` (`content.collection.create`)
   - **Requires state:** an administrator token.
   - **Side effects:** the collection exists, not live; one audit event **(cross-app: audit)**.
   - *Failure — `CONTENT_COLLECTION_SLUG_TAKEN` (409):* inline on the slug — open the existing collection instead.
   - *Failure — `VALIDATION_ERROR`:* per-field errors (a colour not `#RRGGBB`, a blank title, a text over its length).
3. **Admin / Collections (form)** — upload the header image, then the card image, one request each →
   `PATCH /api/v1/content/admin/collections/<id>/` (`content.collection.update`), multipart
   - **Requires state:** the collection exists.
   - **Side effects:** the image URL changes (`?v=`); a replaced file is deleted. One audit event **(cross-app: audit)**.
   - *Failure — `VALIDATION_ERROR` on the image field:* not JPEG/PNG/WEBP, over 5 MB or 40 megapixels.
   - *Failure — `BAD_REQUEST`:* two files in one request — send them separately.
4. **Admin / Collections (products tab)** — pick products →
   `POST /api/v1/content/admin/collections/<id>/items/` (`content.collection.add_item`) per product; the picker searches the inventory staff product list **(cross-app: inventory)**
   - **Requires state:** the collection and the product exist.
   - **Side effects:** the product is appended; one audit event **(cross-app: audit)**. A draft shows `is_visible: false` until published.
   - *Failure — `CONTENT_COLLECTION_ITEM_DUPLICATE` (409):* already in — skip it.
   - *Failure — `CONTENT_COLLECTION_ITEM_PRODUCT_INVALID`:* the product was deleted — refresh the picker.
   - *Failure — `CONTENT_COLLECTION_ITEMS_FULL`:* 200 already — remove one first.
5. **Admin / Collections (products tab)** — drag to reorder, or remove one →
   `PUT /api/v1/content/admin/collections/<id>/items/order/` (`content.collection.order_items`) with every item id in the new order;
   `DELETE /api/v1/content/admin/collections/<id>/items/<item_id>/` (`content.collection.remove_item`);
   `GET /api/v1/content/admin/collections/<id>/items/` (`content.collection.list_items`) to reload
   - **Requires state:** the items sent are exactly the collection's.
   - **Side effects:** the storefront grid's default order follows at once **(cross-app: inventory)**; one audit event **(cross-app: audit)**.
   - *Failure — `CONTENT_COLLECTION_ORDER_INVALID`:* another admin changed the items — reload and retry.
6. **Admin / Collections (form)** — publish, with an optional window in Nepal time →
   `PATCH /api/v1/content/admin/collections/<id>/` with `{ is_published: true, shows_from, shows_until }`; `GET /api/v1/content/admin/collections/<id>/` (`content.collection.read`) to check `is_live`
   - **Requires state:** the collection exists.
   - **Side effects:** once live with a visible product, it appears among the home cards, at its page and as the listing's `?collection=` (cached copies catch up within a minute). Unpublishing, the window ending or `DELETE` (`content.collection.delete`) take it off.
   - *Failure — `CONTENT_COLLECTION_WINDOW_INVALID`:* the end must follow the start.
   - Staff preview the images of a not-live collection through `GET /api/v1/content/collections/<id>/images/<kind>/` (`content.storefront.collection_image`) with their token.

## Flow: Browse a collection

- **Actor:** Anonymous visitor / Customer
- **Goal:** Go from a home featured card to the collection's products, filtered and sorted like any listing.
- **Entry point:** Store / Home featured cards

**Steps:**

1. **Store / Home featured cards** — one card per live collection →
   `GET /api/v1/content/public/collections/` (`content.storefront.collections`), card images from `card_image_url` (`content.storefront.collection_image`)
   - **Requires state:** none (public; a sent token is ignored).
   - **Side effects:** none. `[]` → hide the featured row.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* keep the last list.
2. **Store / Collection page (header)** — open `/featured/<slug>` →
   `GET /api/v1/content/public/collections/<slug>/` (`content.storefront.collection`)
   - **Requires state:** the collection is live.
   - **Side effects:** none. Show the header image, `page_title`, `tagline` and `description` in the collection's colours.
   - *Failure — `NOT_FOUND`:* ended or unpublished — show the not-found page.
3. **Store / Collection page (grid)** — in parallel with step 2, the products with the filter sidebar and sort menu ("Featured order" first) →
   `GET /api/v1/inventory/public/products/?collection=<slug>&include_facets=true` (`inventory.storefront.browse`) **(cross-app: inventory)**
   - **Requires state:** the collection is live.
   - **Side effects:** none. Default order is the admin's (`ordering=curated`); keep `collection` on every filter or sort change.
   - *Failure — `VALIDATION_ERROR` on `collection`:* the collection ended — show the not-found page.

## Flow: Maintain the FAQ

- **Actor:** Admin
- **Goal:** Answer the questions shoppers ask on WhatsApp once, on the storefront, grouped by topic.
- **Entry point:** Admin / FAQ

**Steps:**

1. **Admin / FAQ** — load the list in display order →
   `GET /api/v1/content/admin/faq/?q=<term>` (`content.faq_item.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Each row shows `topic`, `position` and `is_published`.
   - *Failure — `VALIDATION_ERROR`:* a search over 100 characters.
2. **Admin / FAQ (form)** — add a question with its Markdown answer and topic →
   `POST /api/v1/content/admin/faq/` (`content.faq_item.create`)
   - **Requires state:** fewer than 200 items exist.
   - **Side effects:** the item exists (last in order unless a `position` was sent); public at once if sent with `is_published: true`. One audit event **(cross-app: audit)**.
   - *Failure — `CONTENT_FAQ_ANSWER_UNSAFE`:* show `error.details.answer` under the editor.
   - *Failure — `CONTENT_FAQ_FULL`:* delete an old item first.
   - *Failure — `VALIDATION_ERROR`:* per-field errors (a blank question or answer, a negative position).
3. **Admin / FAQ** — publish, edit or move an item →
   `GET /api/v1/content/admin/faq/<id>/` (`content.faq_item.read`), then
   `PATCH /api/v1/content/admin/faq/<id>/` (`content.faq_item.update`) with `{ is_published: true }` or `{ position: <n> }`
   - **Requires state:** the item exists.
   - **Side effects:** the storefront FAQ shows the change at once (cached copies within a minute). A drag is one PATCH per moved item. One audit event per write **(cross-app: audit)**.
   - *Failure — `NOT_FOUND`:* deleted meanwhile; reload the list.
4. **Admin / FAQ** — remove an item →
   `DELETE /api/v1/content/admin/faq/<id>/` (`content.faq_item.delete`)
   - **Requires state:** the item exists.
   - **Side effects:** it leaves the storefront at once. One audit event **(cross-app: audit)**.

## Flow: Write and publish a blog post

- **Actor:** Admin
- **Goal:** Publish a buying guide or store news with a cover image.
- **Entry point:** Admin / Blog

**Steps:**

1. **Admin / Blog** — load the list: drafts first, then newest published →
   `GET /api/v1/content/admin/blog/?q=<term>` (`content.blog_post.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none.
2. **Admin / Blog (editor)** — create the post unpublished: slug, title, excerpt, Markdown body, byline →
   `POST /api/v1/content/admin/blog/` (`content.blog_post.create`)
   - **Requires state:** an administrator token.
   - **Side effects:** the post exists, not public, `published_at: null`. One audit event **(cross-app: audit)**.
   - *Failure — `CONTENT_BLOG_BODY_UNSAFE`:* show `error.details.body` under the editor.
   - *Failure — `CONTENT_BLOG_SLUG_TAKEN` (409):* inline on the slug.
   - *Failure — `VALIDATION_ERROR`:* per-field errors.
3. **Admin / Blog (editor)** — upload the cover, preview, then publish →
   `PATCH /api/v1/content/admin/blog/<id>/` (`content.blog_post.update`) multipart `cover_image=<file>`;
   `GET /api/v1/content/admin/blog/<id>/` (`content.blog_post.read`) and the cover preview
   `GET /api/v1/content/blog/<id>/cover/` (`content.storefront.blog_cover`, with the staff token, shown through an object URL);
   then `PATCH /api/v1/content/admin/blog/<id>/` with `{ is_published: true }`
   - **Requires state:** the post exists.
   - **Side effects:** the first publish sets `published_at` for good; the post leads the public list. A replaced cover's old file is deleted. One audit event per write **(cross-app: audit)**.
   - *Failure — `VALIDATION_ERROR` on `cover_image`:* JPEG, PNG or WEBP up to 5 MB; `BAD_REQUEST`: one file per request.
4. **Admin / Blog** — take a post down →
   `PATCH /api/v1/content/admin/blog/<id>/` with `{ is_published: false }` (keeps its date for a later republish), or `DELETE /api/v1/content/admin/blog/<id>/` (`content.blog_post.delete`)
   - **Requires state:** the post exists.
   - **Side effects:** it leaves the storefront at once; delete also removes its cover file. One audit event **(cross-app: audit)**.

## Flow: Read the FAQ and the blog

- **Actor:** Anonymous visitor / Customer
- **Goal:** Find an answer or a buying guide before messaging the store on WhatsApp.
- **Entry point:** Store / Footer or Home

**Steps:**

1. **Store / FAQ** — render every published item, grouped by topic in first-appearance order →
   `GET /api/v1/content/public/faq/` (`content.storefront.faq`)
   - **Requires state:** none (public; a sent token is ignored).
   - **Side effects:** none. `[]` → hide the FAQ link.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* keep the last list; retry after `Retry-After`.
2. **Store / Blog index** — newest posts first, paged →
   `GET /api/v1/content/public/blog/?page=<n>` (`content.storefront.blog_posts`); covers from each `cover_image_url` (`content.storefront.blog_cover`)
   - **Requires state:** none.
   - **Side effects:** none. Follow `meta.next`; a "latest posts" strip uses `?page_size=3`.
   - *Failure — `NOT_FOUND`:* a page past the end; stop paging.
3. **Store / Blog post** — open a post →
   `GET /api/v1/content/public/blog/<slug>/` (`content.storefront.blog_post`)
   - **Requires state:** the post is published.
   - **Side effects:** none. Show the cover, title, byline, `published_at_bs.display`, and the Markdown body with raw HTML off.
   - *Failure — `NOT_FOUND`:* unpublished or renamed — show the not-found page.

## Flow: Set up the home hero

- **Actor:** Admin
- **Goal:** Put a few products on the home page as rotating slides, each with a video and a quote, some for a limited time.
- **Entry point:** Admin / Home hero

**Steps:**

1. **Admin / Home hero** — load the slides in order →
   `GET /api/v1/content/admin/hero/` (`content.hero_slide.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Each row shows `is_live` and `is_visible`.
2. **Admin / Home hero (form)** — pick the product **(cross-app: inventory — the staff product list)**, paste the YouTube link, write the quote, optionally a display price and a Nepal-time window →
   `POST /api/v1/content/admin/hero/` (`content.hero_slide.create`)
   - **Requires state:** fewer than 20 slides; the product exists (any status).
   - **Side effects:** the slide exists, last in order unless a `position` was sent; live at once if published with no future start. One audit event **(cross-app: audit)**. The product and its prices are untouched: the display price is never charged.
   - *Failure — `VALIDATION_ERROR` on `youtube_url`:* not a YouTube video link.
   - *Failure — `CONTENT_HERO_PRODUCT_INVALID`:* the product was deleted; pick again.
   - *Failure — `CONTENT_HERO_WINDOW_INVALID`:* the end must follow the start.
   - *Failure — `CONTENT_HERO_FULL`:* delete an old slide first.
3. **Admin / Home hero** — publish, edit, move or end a slide →
   `GET /api/v1/content/admin/hero/<id>/` (`content.hero_slide.read`), then
   `PATCH /api/v1/content/admin/hero/<id>/` (`content.hero_slide.update`)
   - **Requires state:** the slide exists.
   - **Side effects:** the public hero follows at once (cached copies within a minute). `is_visible: false` means the product is hidden, so the slide waits for it. One audit event per write **(cross-app: audit)**.
   - *Failure — `NOT_FOUND`:* deleted meanwhile, or its product was deleted (slides go with their product).
4. **Admin / Home hero** — remove a slide →
   `DELETE /api/v1/content/admin/hero/<id>/` (`content.hero_slide.delete`)
   - **Requires state:** the slide exists.
   - **Side effects:** it leaves the hero at once. One audit event **(cross-app: audit)**.

## Flow: See the home hero

- **Actor:** Anonymous visitor / Customer
- **Goal:** See featured products with a video and a quote, and open one.
- **Entry point:** Store / Home

**Steps:**

1. **Store / Home hero** — rotate the live slides in order →
   `GET /api/v1/content/public/hero/` (`content.storefront.hero`)
   - **Requires state:** none (public; a sent token is ignored).
   - **Side effects:** none. Embed each video by `youtube_video_id`; show the quote, the ProductCard and, when set, `display_price` beside the card's price. `[]` → hide the hero.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* keep the last slides.
2. **Store / Product page** — open the slide's product by `product.slug` →
   the inventory product detail `(cross-app: inventory)`.

## Flow: Pin categories to the home Browse section

- **Actor:** Admin
- **Goal:** Choose which categories appear as rows in the home page's Browse section, in what order and under what heading.
- **Entry point:** Admin / Home page / Browse

**Steps:**

1. **Admin / Home page / Browse** — load the pinned categories in order →
   `GET /api/v1/content/admin/home-sections/` (`content.home_section.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Each row shows `is_published` and `is_visible`.
2. **Admin / Home page / Browse (form)** — pick a category **(cross-app: inventory — the staff category list)**, optionally type a heading, publish →
   `POST /api/v1/content/admin/home-sections/` (`content.home_section.create`)
   - **Requires state:** fewer than 12 sections; the category exists (active or not) and is not pinned yet.
   - **Side effects:** the section exists, last in order unless a `position` was sent; on the home page at once if published, the category shows and it has a listed product. One audit event **(cross-app: audit)**. The category and its products are untouched; the row's products are ranked by inventory at read time.
   - *Failure — `CONTENT_HOME_SECTION_CATEGORY_TAKEN`:* already pinned; edit that section.
   - *Failure — `CONTENT_HOME_SECTION_CATEGORY_INVALID`:* the category was deleted; pick again.
   - *Failure — `CONTENT_HOME_SECTIONS_FULL`:* unpin one first.
3. **Admin / Home page / Browse** — publish, rename, move or switch a section's category →
   `GET /api/v1/content/admin/home-sections/<id>/` (`content.home_section.read`), then
   `PATCH /api/v1/content/admin/home-sections/<id>/` (`content.home_section.update`)
   - **Requires state:** the section exists.
   - **Side effects:** the public Browse rows follow at once (cached copies within a minute). `is_visible: false` means the category or its department is inactive, so the row waits for it. One audit event per write **(cross-app: audit)**.
   - *Failure — `NOT_FOUND`:* deleted meanwhile, or its category was deleted (sections go with their category).
4. **Admin / Home page / Browse** — unpin →
   `DELETE /api/v1/content/admin/home-sections/<id>/` (`content.home_section.delete`)
   - **Requires state:** the section exists.
   - **Side effects:** the row leaves the home page at once. One audit event **(cross-app: audit)**.

## Flow: Browse categories from the home page

- **Actor:** Anonymous visitor / Customer
- **Goal:** See the store's main categories with their top products, and open a product or the whole category.
- **Entry point:** Store / Home

**Steps:**

1. **Store / Home Browse** — render one row per section, in order →
   `GET /api/v1/content/public/home-sections/` (`content.storefront.home_sections`)
   - **Requires state:** none (public; a sent token is ignored).
   - **Side effects:** none. Each row: `heading`, then up to 16 ProductCards (featured, then popular, then newest; subcategories included). `[]` → hide the section.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* keep the last rows.
2. **Store / Product page** — open a card by `product.slug` →
   the inventory product detail `(cross-app: inventory)`.
3. **Store / Category listing** — "see all" by `category.slug` →
   `GET /api/v1/inventory/public/products/?category=<slug>` (`inventory.storefront.browse`) `(cross-app: inventory)`.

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
| `content.collection.list` | `GET /api/v1/content/admin/collections/` | Build a collection | Staff; `?q=`; paginated |
| `content.collection.create` | `POST /api/v1/content/admin/collections/` | Build a collection | One image per request |
| `content.collection.read` | `GET /api/v1/content/admin/collections/<id>/` | Build a collection | `is_live` and counts |
| `content.collection.update` | `PATCH /api/v1/content/admin/collections/<id>/` | Build a collection | Publishing, window, images |
| `content.collection.delete` | `DELETE /api/v1/content/admin/collections/<id>/` | Build a collection | Items and images go too; products stay |
| `content.collection.list_items` | `GET /api/v1/content/admin/collections/<id>/items/` | Build a collection | In order, with `is_visible` |
| `content.collection.add_item` | `POST /api/v1/content/admin/collections/<id>/items/` | Build a collection | Appends; at most 200 |
| `content.collection.order_items` | `PUT /api/v1/content/admin/collections/<id>/items/order/` | Build a collection | Every item exactly once |
| `content.collection.remove_item` | `DELETE /api/v1/content/admin/collections/<id>/items/<item_id>/` | Build a collection | The product stays |
| `content.storefront.collections` | `GET /api/v1/content/public/collections/` | Browse a collection | PUBLIC; live with a visible product |
| `content.storefront.collection` | `GET /api/v1/content/public/collections/<slug>/` | Browse a collection | PUBLIC; 404 unless live |
| `content.storefront.collection_image` | `GET /api/v1/content/collections/<id>/images/<kind>/` | Build a collection; Browse a collection | PUBLIC while live; staff preview |
| `content.faq_item.list` | `GET /api/v1/content/admin/faq/` | Maintain the FAQ | Staff; `?q=`; paginated |
| `content.faq_item.create` | `POST /api/v1/content/admin/faq/` | Maintain the FAQ | At most 200 items; answer is safe Markdown |
| `content.faq_item.read` | `GET /api/v1/content/admin/faq/<id>/` | Maintain the FAQ | Published or not |
| `content.faq_item.update` | `PATCH /api/v1/content/admin/faq/<id>/` | Maintain the FAQ | Publishing; one PATCH per moved item |
| `content.faq_item.delete` | `DELETE /api/v1/content/admin/faq/<id>/` | Maintain the FAQ | Immediate |
| `content.storefront.faq` | `GET /api/v1/content/public/faq/` | Read the FAQ and the blog | PUBLIC; unpaginated, display order |
| `content.blog_post.list` | `GET /api/v1/content/admin/blog/` | Write and publish a blog post | Staff; drafts first |
| `content.blog_post.create` | `POST /api/v1/content/admin/blog/` | Write and publish a blog post | JSON or multipart with the cover |
| `content.blog_post.read` | `GET /api/v1/content/admin/blog/<id>/` | Write and publish a blog post | The editor and preview |
| `content.blog_post.update` | `PATCH /api/v1/content/admin/blog/<id>/` | Write and publish a blog post | First publish sets `published_at` for good |
| `content.blog_post.delete` | `DELETE /api/v1/content/admin/blog/<id>/` | Write and publish a blog post | The cover file goes too |
| `content.storefront.blog_posts` | `GET /api/v1/content/public/blog/` | Read the FAQ and the blog | PUBLIC; paginated, newest first |
| `content.storefront.blog_post` | `GET /api/v1/content/public/blog/<slug>/` | Read the FAQ and the blog | PUBLIC; 404 unless published |
| `content.hero_slide.list` | `GET /api/v1/content/admin/hero/` | Set up the home hero | Staff; paginated; `is_live`, `is_visible` |
| `content.hero_slide.create` | `POST /api/v1/content/admin/hero/` | Set up the home hero | At most 20; YouTube links only |
| `content.hero_slide.read` | `GET /api/v1/content/admin/hero/<id>/` | Set up the home hero | Live or not |
| `content.hero_slide.update` | `PATCH /api/v1/content/admin/hero/<id>/` | Set up the home hero | Product, window, position, publishing |
| `content.hero_slide.delete` | `DELETE /api/v1/content/admin/hero/<id>/` | Set up the home hero | Immediate |
| `content.storefront.hero` | `GET /api/v1/content/public/hero/` | See the home hero | PUBLIC; live slides with ProductCards |
| `content.home_section.list` | `GET /api/v1/content/admin/home-sections/` | Pin categories to the home Browse section | Staff; paginated; `is_visible` |
| `content.home_section.create` | `POST /api/v1/content/admin/home-sections/` | Pin categories to the home Browse section | At most 12; one per category |
| `content.home_section.read` | `GET /api/v1/content/admin/home-sections/<id>/` | Pin categories to the home Browse section | Published or not |
| `content.home_section.update` | `PATCH /api/v1/content/admin/home-sections/<id>/` | Pin categories to the home Browse section | Category, heading, position, publishing |
| `content.home_section.delete` | `DELETE /api/v1/content/admin/home-sections/<id>/` | Pin categories to the home Browse section | Immediate |
| `content.storefront.home_sections` | `GET /api/v1/content/public/home-sections/` | Browse categories from the home page | PUBLIC; rows with up to 16 ProductCards |
| `content.storefront.blog_cover` | `GET /api/v1/content/blog/<id>/cover/` | Write and publish a blog post; Read the FAQ and the blog | PUBLIC while published; staff preview |

## Cross-app dependencies

- **This app references (outbound):** every staff write emits a central audit event **(cross-app: audit)**.
  "Browse a collection" calls the inventory listing (`inventory.storefront.browse`) with `?collection=`;
  "Build a collection" and "Set up the home hero" use the inventory staff product list for their pickers, and
  "See the home hero" links to the inventory product page **(cross-app: inventory)**. "Pin categories to the
  home Browse section" uses the inventory staff category list for its picker, and "Browse categories from the
  home page" links to the inventory product page and the category listing (`inventory.storefront.browse`).
- **Referenced by other apps (inbound):** `concepts/inventory_flows.md` names the collection grid under its
  listing flow; no other flow file calls a content endpoint.

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- A collection is hand-picked only; a saved-filter collection would be a new decision.
- No bulk add: products are added one request at a time.
- The footer lists pages by title; if the storefront needs its own order, a display position would be added.
- Sitemap.xml and an edit history of policy text stay open (`concepts/content.txt` Open questions).
