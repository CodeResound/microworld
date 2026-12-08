# FLOWS — Content

**Owner app:** `content`
**Updated:** 2026-12-08
**Purpose:** The user-flow binding layer for the content app — connects the product intent in
`concepts/content.txt` to the callable endpoints in `backend/content/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **Pages and collections (ROADMAP.md §20 Phases 3–4).** Policy pages and curated collections
> (`concepts/content.txt` flows 1–4) are live. A collection page's product grid is the inventory
> listing with `?collection=<slug>`, bound here as a cross-app step.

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

## Cross-app dependencies

- **This app references (outbound):** every staff write emits a central audit event **(cross-app: audit)**.
  "Browse a collection" calls the inventory listing (`inventory.storefront.browse`) with `?collection=`;
  "Build a collection" uses the inventory staff product list for its picker **(cross-app: inventory)**.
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
