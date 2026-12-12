# Changelog

All notable changes to Microworld are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) on the deployed
application (`CLAUDE.md` §41.1) — which moves independently of the `/api/v1/`
prefix (§22).

This file is exempt from the §19.2 metadata-header and `Change History` rules: a
changelog *is* a change history (§41.9).

The release heading (`## [N.M.P]`) is one of the four places the version lives
and must agree with `VERSION`, `core.__version__`, and the annotated `vN.M.P`
tag (§41.2).

## [Unreleased]

### Deferred

<!--
The §41.8 deferral registry. Every `/release` readiness-audit finding triaged as
non-blocking is recorded here — one bullet per finding: what, why it was
deferred, and the suggested bump type. A later release either ships the item,
leaves it, or retires it with a reason. Silent deletion is forbidden.
-->

- **Staff authentication loads the user twice per request** (performance
  pass 2026-12-11). SimpleJWT's `get_user` reads the user, then the session
  check reads it again through its join: one avoidable query on every staff
  request. Deferred: taking the user from the session changes which error
  code a few failed authentications answer (an auth behaviour change,
  `CLAUDE.md` §28 item 4). **(PATCH; MAJOR under `CLAUDE.md` §41.1 if an error code changes)**
- **The audit log counts the whole table on every page** (performance pass
  2026-12-11). Offset pagination's `COUNT(*)` grows with the append-only log;
  the facets' three `DISTINCT` reads do too. Deferred: cursor pagination
  changes the `meta` shape (§29); cache the facets first if the log grows
  slow. **(MAJOR for cursor pagination; PATCH for facet caching)**
- **Product cards load every image when they show one** (performance pass
  2026-12-11). A sliced prefetch (`[:1]`) would cut rows, but
  `primary_image_ref` is shared with the orders app. **(PATCH)**
- **A substring search runs its filter twice on PostgreSQL** (performance
  pass 2026-12-11): `public_search_is_fuzzy`'s `EXISTS`, then the listing.
  Deferred: the facets reuse the fuzzy decision, so it needs care for one
  query. **(PATCH)**
- **Production boots with `ALLOWED_HOSTS` unset** (1.0.0 readiness audit,
  2026-12-12). It inherits the base `localhost,127.0.0.1` default, so the
  process starts and every real request answers 400, which is what deploy.md
  §7 documents; the §11 step 4 gate catches a blank value. Deferred: making it
  refuse to boot is a production-settings change (`CLAUDE.md` §28 item 11)
  that this release did not need. **(PATCH)**
- **`django-otp` 1.8.1 is out** (1.0.0 readiness audit, 2026-12-12). A
  patch release over the pinned 1.8.0; `pip-audit` over `requirements/base.txt`
  and `requirements/production.txt` reports no known vulnerability. Deferred:
  nothing in it is needed here, and an upgrade gets its own test pass. **(PATCH)**
- ~~Unknown-host requests log an ERROR traceback~~ — **retired 2026-12-08:**
  fixed in the nginx sample (ROADMAP.md §21 Phase 3; see `### Fixed`).
- ~~**Three runtime dependencies are behind upstream, with no known
  vulnerability**~~ — **retired 2026-12-09:** updated at the owner's request;
  see `### Changed` above. Original text (found by the 0.4.0 audit; `pip-audit` over
  `requirements/base.txt` and `requirements/production.txt` reports none):
  `psycopg` 3.3.4 → 3.3.10, `django-otp` 1.7.0 → 1.8.0 and `django-axes`
  8.3.1 → 9.1.0 (a major release, whose lockout settings need checking
  against `AXES_LOCKOUT_PARAMETERS`). Deferred: nothing is fixed by them that
  this project relies on, and each upgrade needs its own test pass. **(PATCH)**
- ~~**`to_status` as a choice list**~~ — **retired 2026-12-09:** built on
  `dev` after the v0.4.0 release; see `### Changed` above. Original text
  (ROADMAP.md §3.13 item 4, approved by the
  owner 2026-12-09, with no payment amount cap). An unknown status in
  `POST /api/v1/orders/admin/<id>/transition/` would answer `VALIDATION_ERROR`
  instead of `ORDERS_ORDER_TRANSITION_INVALID`: a changed error code, so it
  was kept out of 0.4.0 and lands on `dev` afterwards (ROADMAP.md §21.2
  Phase 9). **(MAJOR under `CLAUDE.md` §41.1)**
- ~~**Production and staging still require SMTP settings, though the MVP sends
  no email**~~ — **retired 2026-12-09:** SMTP is optional (owner approval
  2026-12-09; see `[0.4.0]` → `### Changed`). Original text (found by the 0.3.0 audit): The owner decided on 2026-12-08 that
  the MVP sells over WhatsApp and sends no email (ROADMAP.md §21.1), but
  `EMAIL_HOST` and `DEFAULT_FROM_EMAIL` are still mandatory, and `deploy.md`
  §11 step 11 and §12 steps 2–4 assume a working relay. Nothing breaks: the
  outbox only queues, and the worker that sends is off until step 11. Until it
  is fixed, a deployer sets both variables (e.g. `EMAIL_HOST=localhost`), skips
  §11 step 11 and §12 steps 3–4, and a superadmin resets staff passwords from
  the admin portal (`deploy.md` §22). Deferred: no deployment is scheduled and
  the fix is a settings change that needs its own approval (§28 items 9, 11).
  **(MINOR)**
- ~~Repo-root `deploy.md` and the `deploy/` configs do not exist yet~~ —
  **retired 2026-09-26:** authored ahead of the first release (ROADMAP §17,
  Phase 8), with `backend/core/docs/templates/DEPLOYMENT_TEMPLATE.md`. The first
  `/release` refreshes them (title version and date, §7, §16) rather than
  creating them.
- ~~`dev` does not contain `main`~~ — **retired 2026-09-26:** the merge-back
  landed in pull request #5 on 2026-09-14 (merge commit `c148d44`), and
  `git rev-list --count dev..main` is now `0`.
- ~~Admin-portal request 1.1, self-service password reset~~ — **retired
  2026-09-26:** shipped for staff (ROADMAP §17, Phase 2). The customer reset
  follows in Phase 3.
- ~~Admin-portal request 1.5, MFA backup codes~~ — **retired 2026-09-26:**
  shipped (ROADMAP §17, Phase 2), in the app's own model rather than
  `otp_static`, which stores codes in plain text and would open the Django
  admin.
- ~~The trading report's day-over-day "stock at risk" comparison~~ —
  **retired 2026-09-26:** shipped as a daily snapshot (ROADMAP §17, Phase 6).
  Product views from anonymous visitors, the related §16.3 item, shipped with
  it.

- ~~2026-09-27 code audit, **Batch B** (auth hardening)~~ — **retired
  2026-09-27:** shipped with owner approval (§28 items 4–5); see `### Security`
  above.
- ~~2026-09-27 code audit, **Batch C** (migrations)~~ — **retired 2026-09-27:** shipped; see `### Fixed`.
- ~~2026-09-27 code audit, **Batch D** (refactor)~~ — **retired 2026-09-27:**
  shipped. The shared token and session primitives live once in
  `core.security` (and the request-body guard in `core.network`);
  `notifications` reads product cards through an inventory service and the
  newsletter audience through a provider `customers` registers at start-up, so
  it no longer imports `customers` or another app's serializer. The emailed-link
  token flows stay per app: their rules differ (deleted accounts, revert
  lifetime, verified-email requirement). No behaviour change.
- ~~2026-09-27 code audit, other open items and owner decisions~~ — **retired 2026-09-27:** shipped with the owner's decisions (7-day return window, revert link lapses after verification and a password change, `expected_total` required, refunds capped); see `### Changed` and `### Fixed`. The concurrent-refresh reuse rule was kept as designed.

## [1.0.0] - 2026-12-12

### Highlights

- **First stable release.** From 1.0.0 the deployed application follows
  semantic versioning strictly (`CLAUDE.md` §41.1): a breaking API change
  means a 2.0.0. This release itself changes no released contract; everything
  below is additive or internal. Owner decision 2026-12-12: the unreleased
  `to_status` choice-list change was withdrawn so that 1.0.0 carries no
  breaking change (an unknown `to_status` still answers
  `ORDERS_ORDER_TRANSITION_INVALID`, as in 0.4.0).

### Added

- **Campaign description and image** (owner request 2026-12-12). A promotions
  campaign gains a plain-text `description` (at most 2000 characters) and an
  optional banner `image` (JPEG, PNG or WEBP, at most 5 MB, sent as multipart
  on create or PATCH; `null` clears it, and a replaced or cleared file is
  deleted). Both appear on the admin and public campaign shapes, the image as
  `image_url`. New public stream `GET /api/v1/promotions/campaigns/<id>/image/`
  (`storefront_media` throttle): public while the campaign is live, staff
  preview otherwise. Five campaign endpoints move to version 1.1.0 and one is
  new in the policy registry; migration `promotions 0004` adds two columns
  (reversible). Operators: `migrate` and `sync_policy_registry`; campaign
  images are written under `MEDIA_ROOT/promotions/campaigns/`.
- **Home Browse sections** (owner request 2026-12-11). Staff pin categories
  to the storefront home's Browse section (`/api/v1/content/admin/home-sections/`:
  a category, an optional heading, a position, publishing; one per category,
  at most 12). The public read, `GET /api/v1/content/public/home-sections/`,
  returns every published row in one call, each with the category's top 16
  product cards: featured first, then product-page views over the last 30
  days, then newest, subcategories included. Rows whose category is hidden or
  empty are left out. Six new endpoints in the policy registry; migration
  `content 0006` adds one table (reversible). Operators: `migrate` and
  `sync_policy_registry` as usual (deploy.md §14).

### Changed

- **Dependencies updated** (owner request 2026-12-09): `django-axes` 8.3.1 →
  9.1.0, `django-otp` 1.7.0 → 1.8.0, `psycopg[binary]` 3.3.4 → 3.3.10; dev
  tooling `ruff` 0.16.3 → 0.17.6 and `pytest` 9.1.1 → 9.2.0. No known
  vulnerability prompted them (`pip-audit` was clean before and after). The
  axes 9 breaking changes do not apply here: Python 3.12 and Django 6.1 meet
  its minimums and it adds no migration. Operators: `pip install -r
  requirements/production.txt` as usual (deploy.md §14 step 5).

- **Faster queries on busy paths, no API change** (owner request
  2026-12-11). The storefront listing, its count and every product-card lookup
  no longer aggregate variant prices over a join or de-duplicate with
  `DISTINCT` (only the price orderings compute the lowest price, as a
  subquery), and a faceted category listing no longer re-reads the category's
  subtree per facet group. The email log drops an unused count and the message
  bodies; an announcement chunk is one read and one insert instead of about
  six queries per recipient; the policy app detail and changelog no longer
  query per row; order write actions skip a full detail load before the write;
  reorder, list item counts, the review rating summary, the trading report and
  the store's "open now" each cost fewer queries; image streams cost one
  query. Every response is unchanged; new tests pin the query counts.

- **Fewer, better-aimed database indexes; no API change.** 32 single-column
  indexes are dropped: 31 on foreign keys that already lead a composite or
  unique index, and `AuthEvent.subject`, which a new (`subject`,
  `created_at`) index replaces. Two indexes are added for the expiry purges:
  `UserToken.expires_at` and `EmailChallenge.expires_at`. Migrations
  `authenticate 0008`, `content 0005`, `customers 0009`, `inventory 0008`,
  `orders 0007` and `promotions 0003` only drop and create indexes, by name.
  They change no constraint and no data, and every one is reversible.
  Operators: run `migrate` as usual (deploy.md §14). Each drop takes a brief
  lock on its table, so run the migrations outside peak hours on a large
  database.

### Fixed

- The policy registry now records the v0.4.0 change to
  `orders.order.set_fee` (a fee change writes no timeline row) as revision
  1.4.0; the v0.4.0 registry export still shows 1.3.0.
- **The deploy settings check failed with SMTP left blank** (found by the
  1.0.0 smoke boot; v0.4.0 is affected). With `EMAIL_HOST` blank,
  `check --deploy --fail-level WARNING` (deploy.md §11 step 5) failed on
  Django's `mail.E001` for the deliberate dummy mail backend. Production and
  staging now silence that one check, and only while email delivery is off
  (owner approval 2026-12-12).

## [0.4.0] - 2026-12-09

### Added

- **FAQ and blog** in `content` (owner decision 2026-12-08, ROADMAP.md §21
  Phase 5). Staff write FAQ items (a question, a Markdown answer, an optional
  topic, a position) and blog posts (a Markdown body, an excerpt, an optional
  cover image, a byline); the storefront reads the published FAQ in one call
  and the blog as a paginated list plus one post by slug, with the cover
  streamed like collection images. Migration `content.0003` adds two tables.
- **Home hero slides** in `content` (ROADMAP.md §21 Phase 6). Each slide is a
  product, a YouTube video, a quote, an optional display-only price (never
  charged) and an optional Nepal-time window; the storefront reads the live
  slides with their product cards in one call. Migration `content.0004` adds
  one table.
- **On-demand database backups**, a new `backups` app (ROADMAP.md §21 Phase 7).
  The superadmin queues a backup from the admin portal; the new
  `microworld-run-backups` timer runs `run_backups` every minute, which takes a
  `pg_dump` into `BACKUP_DIR` as the service user and records the run's file
  name, size and SHA-256; the newest `BACKUP_KEEP` (14) dumps are kept. The API
  never downloads, locates or restores a dump. New environment variables
  `BACKUP_DIR` (set it to `/var/lib/microworld/backups`) and `BACKUP_KEEP`
  (default 14); new timer; migration `backups.0001` adds one table. Operators:
  run `deploy/install-units.sh` and enable the new timer (deploy.md §14 step 7
  does both).

### Changed

- **Returns: 3 days.** A shopper may request a return only within 3 days of
  delivery, not 7 (owner decision 2026-12-08, ROADMAP.md §21).
  `ORDERS_RETURN_WINDOW_CLOSED` now answers after 3 days; staff can still
  record a later request. No shape change.
- Staff and customer access checks are declared once per view as the
  `IsStaff` / `IsCustomer` permission classes instead of a hand-written first
  line in every handler (ROADMAP.md §4 item 4). Responses are unchanged; an
  anonymous call to a customer endpoint is now refused before it counts
  against the endpoint's rate limit.
- Internal clean-up from the engineering-hygiene re-check (ROADMAP.md §11),
  with no API change: Unicode normalization and the image-upload checks each
  live once in `core`, so the store profile no longer depends on the catalogue
  app. The storefront listing's query parameters are validated in the
  serializer layer, and an ordering the listing accepts but does not implement
  now fails loudly in tests instead of silently sorting by newest. Unused
  validators were removed. New `orders/docs/SECURITY.md`.

- **SMTP is optional in staging and production** (owner decision 2026-12-09,
  §28 items 9 and 11). With `EMAIL_HOST` blank or unset, email delivery is
  off: messages are still written to the outbox but stay `queued`, and the
  worker claims and sends nothing (it logs `Email delivery is off`).
  `DEFAULT_FROM_EMAIL` is required only when `EMAIL_HOST` is set. Operators
  running the WhatsApp MVP leave both blank (deploy.md §7, §22).
- **A delivery-fee change no longer appears on the order timeline**
  (ROADMAP.md §3.13 item 3, owner decision 2026-12-09). It wrote a status-log
  row whose `from_status` equalled `to_status`; now every timeline row is a
  status change. The fee change is recorded in the audit log (old and new fee,
  note) and the shopper is still emailed. No shape change.

### Fixed

- **Checkout no longer queues behind an unrelated order.** Placement locked
  the year's order counter before the stock rows, so one checkout waiting for
  a busy item held up every other checkout. It now locks the items first and
  numbers the order last (ROADMAP.md §3.5).
- **Storefront facets cost a bounded number of queries.** Attribute facets
  ran one aggregate per filterable attribute; every attribute the request
  does not filter on is now counted in one grouped query (ROADMAP.md §3.6).
- **Indexes** for the storefront's default `newest` order
  (`inventory.0007`) and for the staff search over customer email and phone
  (`customers.0008`, trigram) (ROADMAP.md §3.12). Both migrations only add
  indexes.
- **Requests for an unknown host name no longer log an ERROR traceback.**
  The nginx sample gains a `default_server` on 443 that refuses the TLS
  handshake for any name but the API host, so scanners hitting the bare IP
  never reach Django (`deploy.md` §8). Reinstall it with
  `deploy/install-nginx.sh` on upgrade, as usual.
- Store-profile images (logos, hero) are stored without their metadata
  (EXIF GPS position, camera serial) under a server-generated name, like the
  catalogue's and the collections' images.
- Development only: `reset_dev_data --force` clears a populated database
  completely or rolls back whole. It used to stop at the first protected
  reference and leave the database half-wiped (ROADMAP.md §3.13 item 6).

## [0.3.0] - 2026-12-08

### Added

- **Promotions: deals with a countdown** (ROADMAP.md §20 Phase 1, storefront
  PRO-1). New `promotions` app: time-boxed campaigns with hand-picked deal
  prices per variant, staff CRUD under `/api/v1/promotions/admin/campaigns/`
  (11 endpoints in all), and two public reads — the live campaigns
  (`public/campaigns/`) and a live campaign's products as ProductCards
  (`public/campaigns/<code>/products/`).
- Inventory ProductCard and VariantPublic gain `deal` (`{ campaign, code,
  price, ends_at, ends_at_bs }` or null); so do the cards embedded in the
  wishlist, recently viewed and new announcement snapshots.
- Orders: cart lines gain `regular_price` and `deal`; order lines gain
  `regular_unit_price`, `campaign_name` and `campaign_code` (migration
  `orders.0005`, backfilled from `unit_price`).
- **Promotions: coupons** (ROADMAP.md §20 Phase 2, storefront PRO-2). Staff
  CRUD under `/api/v1/promotions/admin/coupons/` and a redemption ledger
  (`admin/coupons/<id>/redemptions/`), 6 endpoints in all: a percentage
  (with an optional cap) or a fixed amount, a minimum spend, total and
  per-customer use limits, and an optional window. Migration
  `promotions.0002`.
- Orders: `POST` / `DELETE /api/v1/orders/cart/coupon/` apply or remove a
  code on the cart (refusals are `PROMOTIONS_COUPON_*`, 400). The Cart gains
  `coupon`, `discount` and `payable_total`; orders gain `coupon_code` and
  `discount_amount`, order lines `discount_amount` (each line's share); the
  trading report gains `discount`. Migration `orders.0006`. A coupon takes
  nothing off a deal-priced line; checkout records the use, and cancelling the
  order gives it back.
- **Content: policy pages** (ROADMAP.md §20 Phase 3, storefront CON-2). New
  `content` app: staff CRUD under `/api/v1/content/admin/pages/` and two
  public reads — the published pages for the footer (`public/pages/`) and one
  page by slug (`public/pages/<slug>/`), 7 endpoints in all. Bodies are
  Markdown; HTML tags and link schemes other than http, https, mailto and tel
  are refused. Migration `content.0001`.
- **Content: curated collections** (ROADMAP.md §20 Phase 4, storefront
  CON-1). Staff CRUD under `/api/v1/content/admin/collections/` with header
  and card images, colours, an optional window and hand-picked, ordered
  products (`…/items/`, `…/items/order/`), 9 endpoints; public reads of the
  live collections (`public/collections/`) and one collection's header
  (`public/collections/<slug>/`); a public image stream
  (`collections/<id>/images/<kind>/`). Migration `content.0002`.
- Inventory's public listing takes `?collection=<slug>` (a live collection's
  products, with every filter, sort and facet) and `ordering=curated` (the
  collection's own order, the default with `collection`).

### Changed

- A cart line's `unit_price` (and so `line_total`, `total`,
  `orderable_total` and checkout's `expected_total` guard) is now the price
  charged: the live deal price while the variant is in a live campaign and the
  deal is below the regular price. Checkout and staff placement charge it.
  Without a live campaign nothing changes.
- Checkout's `expected_total` is the cart's new `payable_total`
  (`orderable_total` less the coupon discount); without a coupon the two are
  equal, so existing clients keep working. `grand_total` is now
  `subtotal − discount_amount + delivery_fee`, and `vat_amount` is taken from
  `subtotal − discount_amount`. A line already short of stock is refused
  with `ORDERS_CHECKOUT_STOCK_INSUFFICIENT` before the total is compared, so
  sending `payable_total` (which leaves such a line out) never misreports it
  as a price change.
- Sales reports (trading, top sellers, product and brand sales, product and
  customer stats, the public bestsellers' tie-break) count revenue **net of
  coupon discounts**: `line_total − discount_amount`. Without coupons the
  figures are unchanged.

### Fixed

- A request carrying more than one uploaded file (or over Django's body or
  field limits) is refused with `BAD_REQUEST` (400); inside an API view it
  answered 500 before.

## [0.2.0] - 2026-12-08

The first release. Everything built since the remake (2026-08-18).

### Added

- Colour swatches (ROADMAP §19 Phase 1, storefront INV-3). An attribute can
  be shown as swatches (`display_as: swatch`) and each value carries a
  `swatch_hex` (`#RRGGBB`). Product cards carry `swatches` (at most 6, each with
  the value's `id` and the axis `code`), listing facets carry `display_as` and
  each value's `swatch_hex`, and each variant coordinate carries `unit`,
  `display_as` and `swatch_hex`, so the picker can read "16 GB". Migration `inventory.0006`.
- The public listing takes `?ordering=discount` (largest percentage off on the
  card first) and `?release_years=2024,2025` (any of the years, at most 10),
  and its facets gain `release_years` (ROADMAP §19 Phase 1, storefront INV-5,
  INV-9).
- A customer can open their own order by its number:
  `GET /api/v1/orders/mine/by-number/<order_number>/` (ROADMAP §19 Phase 2,
  storefront ORD-5).
- `GET /api/v1/orders/public/bestsellers/`, the first public endpoint in
  orders: storefront products ranked by units sold over the last N days (the
  staff sales rule), returned as product cards with no sales figures
  (ROADMAP §19 Phase 2, storefront INV-7).

- `pip-audit==2.10.1` as dev tooling (owner-approved 2026-09-27): the CVE pass
  for releases, `pip-audit -r requirements/base.txt -r requirements/production.txt`
  (`requirements/README.md`). First run: no known vulnerabilities in the
  runtime, production or development pins.

- The store profile carries `whatsapp_number` (international form),
  `map_url` (https) and `vat_registered`, and the public profile now shows
  `pan_number` and `vat_registered` (owner decision; ROADMAP §18 Phase 7,
  storefront 7.1, 7.3, 7.4). Migration `company.0002`.

- Landing content, video and image widths (ROADMAP §18 Phase 7, storefront
  2.12–2.14): categories take an `image` (streamed at
  `GET /api/v1/inventory/categories/<id>/image/`) and `meta_title` /
  `meta_description`, brands take `meta_title` / `meta_description`, products
  take `video_url` (https only); all appear on the storefront reads. Product
  images take `?w=320|640|1024` for WebP copies written at upload. Migration
  `inventory.0005`. **Operators:** run `python manage.py
  build_image_derivatives` once after upgrading, to write copies for existing
  images.

- Back-in-stock alerts (ROADMAP §18 Phase 6, storefront 6.7):
  `GET/POST /api/v1/customers/me/stock-alerts/` and `DELETE …/<id>/` (verified
  email, out-of-stock variants only), the `send_stock_alerts` command and its
  30-minute timer `microworld-send-stock-alerts` (enabled with the email
  worker), and the `customer_back_in_stock` email. Migration `customers.0006`.
  Operators: the timer is new; `deploy.md` §11 step 11 and §13 cover it.

- Account, reviews and wishlist (ROADMAP §18 Phase 5, storefront 1.2, 1.6,
  6.1–6.6): `GET /api/v1/customers/me/sessions/`,
  `DELETE …/me/sessions/<id>/` and `POST …/me/sessions/revoke-others/`;
  `CUSTOMERS_ACCOUNT_LOCKED` carries `error.details.locked_until`; public
  reviews take `?ordering=newest|highest|lowest` and `?rating=`, carry
  `is_verified_purchase` (a delivered order holds the product — a checker
  orders registers with customers) and `meta.rating.breakdown`; `?product=`
  on my reviews and my wishlist; a wishlist entry may name a `variant`
  (migration `customers.0005`, new `CUSTOMERS_WISHLIST_VARIANT_INVALID`).

- Cart and my orders (ROADMAP §18 Phase 4, storefront 4.3–4.7, 5.3–5.5,
  5.7): cart lines carry `category_slug`, `primary_image`,
  `unavailable_reason` (`inactive` / `unpublished` / `insufficient_stock`) and
  `available_quantity` (only when stock is short — owner decision 2026-09-27),
  and the cart carries `orderable_total`; add-to-cart takes `mode: increment`
  (row-locked, so two tabs both count); `DELETE /api/v1/orders/cart/items/`
  empties the cart; `POST /api/v1/orders/mine/<id>/reorder/` puts an order's
  still-orderable lines back in the cart; `?status=` filters my orders; order
  lines carry `product_slug` and `primary_image`; a changed delivery fee emails
  the customer the new total.

- Storefront listing (`GET /api/v1/inventory/public/products/`):
  `?department=<slug>`, `?on_sale=true`, `?release_year=` /
  `?release_year_min=`, and `?ordering=rating` / `?ordering=popular` (page
  views over the last 30 Nepal-time days). Numeric attribute facets carry
  `min` / `max`, and a listing without `?category=` gets attribute facets when
  every result shares a product type (ROADMAP §18 Phase 3, storefront 2.4–2.7,
  2.9, 2.15).

- Storefront product cards carry `default_variant` (add to cart from any
  grid, the wishlist or recently viewed), `price_min` / `price_max` across
  active variants (the figures the price sorts use), and `rating_average` /
  `rating_count`. The rating is a copy on `inventory.Product` that customers
  rewrites after every review edit, deletion and moderation, under the product
  row lock (migrations `inventory.0004`, backfill `customers.0004`). Public
  variants carry `is_default`; related products are full cards; categories and
  brands carry `description`; `GET /api/v1/inventory/public/brands/<slug>/`
  returns one brand (ROADMAP §18 Phase 2, storefront 2.1–2.3, 2.11, 2.12).

- `PATCH /api/v1/auth/me/` (`authenticate.user.update_self`): any signed-in user
  can edit their own display name, full name and phone. Changing email also
  needs the current password. Until now nobody could edit their own details:
  nobody manages a superadmin, and an admin manages no one.
- Account-management reads (`users/*`) return `blocked_at` and `blocked_reason`.
- The policy engine's endpoint-detail and permission-tree responses include
  `requires_superadmin`.
- Inventory admin reads for the admin portal:
  - `GET /api/v1/inventory/variants/` (search, `active`, `product_status`,
    `on_offer`) and `GET /api/v1/inventory/variants/<id>/`;
  - a single-record GET on all six taxonomy resources;
  - `product_count` (and `product_count_total`) on categories and brands, and
    `usage_count` on attribute values;
  - `product_id`/`product_name` on every admin variant row;
  - thumbnail, price range and stock total on admin product rows, plus
    `?ordering=`;
  - `reason`/date filters on the stock ledger.
- `balance_after` on every stock-ledger row: the stock on hand right after it.
  Migration `inventory.0002` backfills existing rows.
- Orders admin console:
  - `GET /api/v1/orders/admin/by-number/<order_number>/`;
  - `PATCH /api/v1/orders/admin/<id>/staff-note/`;
  - queue filters by product, variant, placement dates and Nepali fiscal year;
  - `amount_paid`, `balance_due` and `delivered_at` on queue rows;
  - `customer_phone` on the order detail, and each line's `product`;
  - walk-in counter sales without a customer;
  - refunds linked to the payment they reverse, with a note.

  Migration `orders.0002`.
- Staff sales reports under `/api/v1/orders/admin/reports/`:
  - trading: a daily series, today against yesterday, and orders by channel;
  - top sellers;
  - a board summary with money owed;
  - per-product sales, one product's stats, and per-brand sales;
  - a customer's order count and spend.

  Revenue is the sum of line totals of orders not cancelled or returned, by
  Nepal-time placement day.
- Review moderation queue: `?customer=` and `?status=all`, and `edited_at` on
  each review. Migration `customers.0002`.
- The company admin profile includes the weekly `hours`. Company and brand
  image URLs carry `?v=<version>`, so a replaced image is never served stale
  from the one-day cache. The admin brand row gains `logo_url`.
- A full demo dataset for local testing: `python manage.py seed_demo_data`
  (development only) seeds 3 admins, the store profile with a generated logo
  and hero image, a 16-product catalogue with generated product imagery and a
  backdated stock ledger, 10 shoppers with addresses, wishlists and reviews, and
  13 orders covering every status, channel, and payment state. `--remove` deletes
  exactly that data and nothing hand-made; `--reset` rebuilds it. Each app seeds
  its own rows through its own `seed_demo_*` command, which resolves ROADMAP
  §11.4 (commerce seeding living in `core/`). See `requirements/README.md`
  (Management commands).

- The `notifications` app, the store's outbound email channel (ROADMAP §17,
  Phase 1):
  - a database outbox that other apps queue messages into, inside their own
    transaction, so an email exists only if the change behind it committed;
  - `python manage.py run_email_worker`, a new long-running process that sends
    queued mail through SMTP with retry at 1 min, 5 min, 30 min, 2 h and 6 h,
    and records every attempt. Security mail stores no body: its link or code
    is created at send time, and it is capped at 5 per recipient per hour;
  - staff endpoints under `/api/v1/notifications/admin/`: the delivery log
    (list and detail), retry of a failed message, and a superadmin-only test
    email;
  - `python manage.py prune_email_log`, which keeps the log 12 months.

  New environment variables: `EMAIL_*`, `DEFAULT_FROM_EMAIL`, `EMAIL_REPLY_TO`,
  `EMAIL_SEND_RATE_PER_MINUTE`, `STOREFRONT_BASE_URL` and
  `ADMIN_PORTAL_BASE_URL`. Staging and production refuse to start without the
  SMTP host, sender and https base URLs. See `requirements/README.md`. No new
  package. Migration `notifications.0001`. Rotate the legacy SMTP password
  (`LEGACY_ANALYSIS.md` §1) before configuring live credentials.

- Staff account recovery and backup codes (ROADMAP §17, Phase 2):
  - "Forgot password" for staff: `POST /api/v1/auth/password/reset/` always
    answers 202, and a 30-minute single-use link is emailed only to an active
    account with a verified email and an authenticator. The next sign-in
    still needs the authenticator or a backup code. Confirm with
    `POST /api/v1/auth/password/reset/confirm/`.
  - Staff email verification: `POST /api/v1/auth/email/verify/`,
    `POST /api/v1/auth/me/email/verify/resend/`, and "this wasn't me"
    (`POST /api/v1/auth/email/revert/`), which restores the previous address
    and blocks the account for review.
  - Ten single-use MFA backup codes, returned once by `mfa/verify/` and by
    `POST /api/v1/auth/mfa/backup-codes/`; `GET` shows how many remain.
    `login` accepts `backup_code`.
  - Security notices by email: password changed, authenticator added or
    removed, backup code used, new backup codes, account blocked.

  New environment variables `MFA_BACKUP_CODE_KEY` (required in staging and
  production) and `MFA_BACKUP_CODE_KEY_ID`. Migration `authenticate.0007`.

- Customer email security (ROADMAP §17, Phase 3):
  - email verification (`POST /api/v1/customers/verify-email/`,
    `…/me/verify-email/resend/`); checkout needs a verified email;
  - a 6-digit emailed code at login on a device the customer has not trusted
    (`…/login/verify/`, `…/login/resend/`), with "trust this device for 90
    days", a trusted-device list (`…/me/devices/`) and an "always ask for a
    code" setting (`…/me/security/otp/`);
  - password reset (`…/password/reset/`, `…/password/reset/confirm/`);
  - email change confirmed by link (`…/me/email/`), with a 7-day "this
    wasn't me" link to the old address (`…/email/revert/`);
  - account deletion by password and emailed code (`…/me/delete/`,
    `…/me/delete/confirm/`); refused while an order is open or money is owed,
    and anonymizes rather than removes (orders and reviews stay);
  - a staff read of a customer's wishlist (`…/admin/<id>/wishlist/`).

  New command `purge_expired_tokens` (daily): dead links, codes and trusted
  devices, and customer accounts never verified or signed in to after 7 days.
  Migration `customers.0003`. No new environment variable.

- Order lifecycle email to the customer (ROADMAP §17, Phase 4): placed,
  confirmed, shipped, delivered, cancelled, return requested, return approved
  or declined, and a receipt for each payment or refund. Queued in the same
  transaction as the change and sent by the email worker; only to verified,
  non-deleted customers; walk-in sales without a customer send nothing.
- `GET /api/v1/orders/mine/` accepts `?date_from=`, `?date_to=` and
  `?fiscal_year=`.
- Checkout accepts an optional `billing_address` from the customer's address
  book; the order stores a snapshot of it (null still means "same as
  shipping").

- Product announcements (ROADMAP §17, Phase 5): staff pick 1–12 published
  products and `POST /api/v1/notifications/admin/announcements/`; the email
  worker sends them, 200 recipients per cycle, to every verified customer
  opted in to the newsletter. List, detail with delivery counts, and cancel.
  Migration `notifications.0002`.
- One-click newsletter unsubscribe: every announcement carries a signed link
  (`/unsubscribe#token=…` on the storefront) and RFC 8058
  `List-Unsubscribe`/`List-Unsubscribe-Post` headers pointing at the public
  `GET|POST /api/v1/notifications/unsubscribe/<token>/`. GET changes nothing;
  POST turns the newsletter off with the consent recorded. Turning the
  newsletter off in the profile also cancels queued announcement mail.

  New environment variable `PUBLIC_API_BASE_URL` (the API's public origin;
  required and https in staging and production).

- Anonymous product-view counter (ROADMAP §17, Phase 6): the public
  `POST /api/v1/inventory/public/products/<slug>/view/`
  (`inventory.storefront.record_view`, throttle `storefront_view`, 30/minute
  per IP) adds one to the product's count for the Nepal-time day. Nothing about
  the visitor is stored. The storefront calls it once per product-page open.
- Daily stock-at-risk snapshot: the new `snapshot_stock_at_risk` command
  stores the day's closing count of low-stock variants. Schedule it once a day
  around 23:55 NPT. Migration `inventory.0003` adds both tables.

- Numeric attribute ranges on the public product listing (ROADMAP §17,
  Phase 7): `?attr.<code>_min=` and `?attr.<code>_max=` bound an integer or
  decimal attribute, e.g. `?attr.ram_min=16` (`inventory.storefront.browse`
  1.1.0). A product matches through one product-level value or one active
  variant's value. Closes ROADMAP §10's range-filter gap.
- Company images can be cleared: `PATCH /api/v1/company/admin/profile/` with
  `{"hero_image": null}` (or either logo). Clearing already worked, but the
  contract said `null` was rejected, and the file stayed on disk.

- The deployer contract (ROADMAP §17, Phase 8): repo-root `deploy.md` (22
  sections, from the new `DEPLOYMENT_TEMPLATE.md`) and `deploy/`:
  - `env.production.example` and `worker.env.example`: every environment
    variable, with the SMTP password kept to the email worker's own file;
  - systemd units for gunicorn and the email worker, a job template, and timers
    for `purge_expired_tokens`, `prune_email_log`, `prune_activity_events`,
    `snapshot_stock_at_risk` and a nightly backup;
  - an nginx sample, `gunicorn.conf.py`, `manage.sh`, `backup.sh`, and
    `install-units.sh` / `install-nginx.sh`, which deploys, upgrades and
    rollbacks share.

  It names the go-live prerequisite: rotate the legacy SMTP password (and the
  rest of the leaked legacy credentials) before any SMTP credential goes in,
  plus the SPF, DKIM and DMARC records for the sending domain.

  The email worker runs as its own user, `microworld-mail`, so the API process
  cannot read the SMTP password. Upgrades stop the services, record the
  rollback target and backup in a state file, and re-apply units, timers and
  nginx. Restores feed the dump on stdin and bring the schema up to the code.
  The contract was reviewed twice by a reader without source access. The nginx
  sample was validated on nginx 1.24 and run end to end in front of the
  production gunicorn, and the deploy, backup and restore
  sequences were rehearsed against PostgreSQL 16 with a non-superuser owner.
- Staging and production refuse to start when a required value is present but
  blank (`Required setting(s) empty: …`), not only when it is missing, so an
  example line left unfilled cannot boot.
- `GET /health/` also returns the running `version`.
- `SECRET_KEY_FALLBACKS` (previous keys, comma-separated) keeps emailed
  unsubscribe links working through a `SECRET_KEY` rotation, and
  `CACHE_MAX_ENTRIES` (default 10000) sizes the rate-limit cache; Django's
  default of 300 let counters be culled early.

### Changed

- `?on_sale=true` on the public listing means the variant the card shows is
  discounted and in stock, so every card it returns has a strike-through. It
  matched any active variant, which listed cards showing no discount. Owner
  decision 2026-12-08 (ROADMAP §19.1); taken in place on `/api/v1/` because
  nothing is released.

- Remaining findings of the 2026-09-27 code audit, with owner decisions. **Clients
  must adapt** (pre-release, taken in place on `/api/v1/`):
  - Checkout requires `expected_total` (`orders.order.checkout` 2.0.0).
  - A shopper may request a return only within 7 days of delivery
    (`ORDERS_RETURN_WINDOW_CLOSED`).
  - An unlinked refund cannot exceed the net amount paid, and a cancelled or
    returned order takes no positive payment (`ORDERS_PAYMENT_AMOUNT_INVALID`).
  - Review moderation sends the `expected_updated_at` the queue showed; a
    review edited since answers 409 `CUSTOMERS_REVIEW_CHANGED`
    (`customers.review.moderate` 2.0.0).
  - Shopper login and code verification take JSON bodies only (415 otherwise)
    and check `Origin` in staging and production (2.0.0 each).
  - The "this wasn't me" revert link lapses once the new address is verified and
    the password has been changed since.
  - A product under an inactive brand, category or department can no longer be
    ordered, wishlisted, reviewed or tracked.
  - Malformed bodies, unsupported media types and unacceptable `Accept` headers
    answer `MALFORMED_REQUEST`, `UNSUPPORTED_MEDIA_TYPE`, `NOT_ACCEPTABLE`
    (were the undocumented `ERROR`); 400/403 outside DRF answer JSON.
  - `?fiscal_year=` must name consecutive years (`2082/83`).
  - Public media streams have their own `storefront_media` throttle
    (600/minute per IP); listing requests carrying `q` also spend the search
    budget.


- Listing facets are disjunctive: each group is counted under every filter
  except its own, so a ticked brand or attribute value keeps its siblings and
  the price bounds ignore the price filter. The facet shape is unchanged; the
  counts now mean "if this option were added" (storefront 2.8).

- Search autocomplete (`GET /api/v1/inventory/public/search/autocomplete/`)
  returns `data: { products, categories, brands }` instead of a list of
  product names: products carry id, slug, image and price, so a suggestion
  links straight to its page. Taken in place on `/api/v1/`: nothing is
  released (storefront 2.10).
- The public review list's `meta.rating.average` rounds halves up, the same
  rule as the product card, so the two never disagree.

- The customer's order timeline (`GET /api/v1/orders/mine/<id>/`) shows
  `"Store"` as the `actor_label` of a staff step, not the staff username. The
  staff order detail still shows the username. Taken in place on `/api/v1/`:
  nothing is released, and the storefront already displayed "Store"
  (ROADMAP §18, storefront 5.8).
- Public storefront reads ignore any token they are sent. A signed-in
  shopper's customer token used to get `401 AUTHENTICATION_FAILED` from the
  inventory storefront, company profile and public review routes. The product
  image and brand logo streams still recognise a staff session for previews
  (owner-approved, §28 item 4; storefront 0.1).
- Storefront search is typo-tolerant: when `?q=` matches no substring, product
  and brand names within trigram similarity 0.5 match instead, best match
  first unless `ordering` is given. Autocomplete does the same (storefront 0.7).

- **Staging and production log to stdout only** (the systemd journal), not to
  `logs/app.log`: a rotating file shared by several gunicorn workers and the
  email worker loses lines. `/health/` and `/ready/` are exempt from the HTTPS
  redirect there, so a load balancer's plain-HTTP probe gets 200, not 301.
- Successful public storefront reads carry `Cache-Control: public, max-age=60`:
  inventory's navigation, brands, listing, detail and autocomplete, company's
  public profile and customers' public review list. Errors, 429s and
  authenticated responses carry none.
- Every new audit event has a `source`: the dotted path of the function that
  emitted it, e.g. `inventory.services.publish_product`. It was empty for
  every app except authenticate and customers, which wrote only their own name.
- The trading report (`orders.report.trading` 1.1.0): `yesterday.stock_at_risk`
  is the closing snapshot for that day, `null` only when none was taken, and
  `product_views` counts every product-page open, signed in or not (it counted
  signed-in customers only). Same fields and types.

- The notifications test email is superadmin-only in the documented set of
  superadmin-only actions (it always was in the code). Retrying a failed
  announcement email is refused once the customer unsubscribed or the
  announcement was cancelled.

- **Breaking for storefront clients (customers):**
  - `POST /api/v1/customers/register/` always answers **202** with empty
    `data`, whether or not the address already has an account (it used to
    answer 201 with the profile, or 400 `CUSTOMERS_EMAIL_TAKEN`).
  - `POST /api/v1/customers/login/` from a device the customer has not trusted
    answers 401 `CUSTOMERS_OTP_REQUIRED` with `error.details.challenge_id`; the
    login finishes at `…/login/verify/`.
  - In staging and production the customer refresh token and the
    trusted-device secret travel in HttpOnly cookies, never in a response
    body, and `refresh`/`logout` require an allowed `Origin`.
  - `POST /api/v1/orders/checkout/` refuses an unverified customer:
    `ORDERS_CHECKOUT_EMAIL_UNVERIFIED` (403).

  Approved by the owner on 2026-09-26 (§28 item 4); taken in place on
  `/api/v1/` because nothing is released. Existing customers start unverified.
- Every `AUTHENTICATION_FAILED` (401) response carries `error.details.reason`
  naming why (`session_revoked`, `session_stale`, `account_blocked`, …), and
  its message is the sentence rather than a dict. The code is unchanged.
- Customer consent changes record the IP and the consent wording version.
- Recently-viewed and the public review list leave out products that are no
  longer published.

- **Staff email changes are confirmed before they apply.** An email set
  through `PATCH /api/v1/auth/me/`, `POST /api/v1/auth/users/` or
  `PATCH /api/v1/auth/users/<id>/` is held in the new `pending_email` field
  and sent a verification link; `email` changes only when it is opened. Staff
  emails are lowercased and unique (`AUTH_EMAIL_TAKEN`, 409). The User
  object gains `email_verified` and `pending_email`. **Rollout:** every
  existing staff address starts unverified. The migration stops if two
  accounts share an address in any case. After deploying, the superadmin
  verifies their own address first (`me/email/verify/resend/`), then each
  admin does. Until then nobody can reset by email.
- Wrong authenticator or backup codes share one limit: five within 15
  minutes lock the second-factor step for 15 minutes (`AUTH_MFA_LOCKED`,
  429).
- The superadmin test email (`notifications`) needs a verified address.
- `reset_superadmin_password` also restores a blocked superadmin, and
  `reset_superadmin_mfa` also removes backup codes.

- **Breaking for admin sessions:** every `/api/v1/auth/users/*` endpoint now
  answers an admin with `403 PERMISSION_DENIED` before any lookup. It used to
  answer `404 AUTH_USER_NOT_FOUND` on `users/<id>/*`. All eleven endpoints
  declare `requires_superadmin` (registry version 1.1.0). Superadmin behavior
  is unchanged. Approved by the owner on 2026-09-26 (§28 item 5); taken in place
  on `/api/v1/` because an admin was already refused on every one of these
  routes, and only the error code changed.

### Fixed

- Remaining findings of the 2026-09-27 code audit (each app's
  `DEBUG_HISTORY.md`, 2026-09-27): races that answered 500 or broke invariants
  (MFA lock, device limit, same-device sign-ins, addresses, first variant and
  image, SKU and coordinates, company singleton and hours, cart writes during
  checkout, account deletion during checkout); a backup code spent on a refused
  login; the revoke-other-sessions cookie; weak supplied passwords on account
  creation; category moves past the depth limit; variant deletes orphaning
  image files; files deleted before their rows committed; tag search matching
  JSON punctuation; attribute edits that broke existing links; the Django admin
  editing around the services; the audit log is append-only in the database
  too; the email worker could overwrite another worker's outcome; stale refresh
  tokens were reported as reuse; exception messages (and email addresses) no
  longer reach the logs. **Operators:** new indexes (customers, orders,
  notifications), a company singleton migration that refuses to run if two
  company rows both hold data, a Postgres trigger on the audit table, and an
  optional `DB_STATEMENT_TIMEOUT_MS` set on the web unit only (`deploy.md` §7).
  Customer sessions are purged 90 days after expiry; uploads are stripped of
  metadata (existing files are not rewritten).


- Security and correctness batch from the 2026-09-27 code audit (each app's
  `DEBUG_HISTORY.md`, 2026-09-27):
  - A shopper session refreshed at least every 12 hours never expired: each
    refresh restarted the 7-day absolute limit. It now counts from sign-in.
  - The email worker sent oldest-first and kept expanding announcements, so
    login codes and resets could expire behind marketing mail. Security mail
    now goes first, transactional second; fan-out pauses on a backlog; one
    bad address no longer stops all mail; a mail cancelled mid-send stays
    cancelled; a stopping worker returns its unsent claims to the queue.
  - The public listing's `values` filter multiplied joins per attribute (a
    database-load risk); it is one `EXISTS` per attribute, capped at 50 ids.
  - Products under an inactive department stayed public (listing, detail,
    image stream, wishlist, recently viewed); they are hidden now.
  - `reset_dev_data` passed its guard when `ENVIRONMENT` was unset, even under
    production settings; it now refuses unless `DEBUG` is on.
  - Cancelling or returning an order while a checkout ran over the same
    variants could deadlock on PostgreSQL.
  - Expired staff sessions filled `AUTH_MAX_ACTIVE_DEVICES`, eventually
    refusing every new device; a refused staff refresh rolled back its own
    revocation.
  - The append-only audit log accepted `update()` and `save()` on existing rows.
  - Uploads over 40 megapixels are refused before decoding.
  - Malformed input that answered 500 now answers the documented 400: login
    and reset bodies that are not objects, NUL bytes and out-of-range numbers
    in storefront filters, SKU case collisions, malformed staff UUID filters,
    racing duplicate wishlist saves and reviews. Unrouted URLs and errors
    outside DRF answer the JSON error envelope instead of HTML.

- `sync_policy_registry` no longer slows to minutes on a database without
  planner statistics (a test run or a first sync): the dependency walk uses
  flat, join-free queries. The PostgreSQL CI job returns from 27 minutes to
  about 5.

- The public listing, product detail, related products, view beacon and
  autocomplete showed products under an inactive brand or category. The
  customer wishlist and recently-viewed reads now also hide products the
  storefront no longer shows; hidden wishlist items are kept and return with
  the product (storefront 0.2, 0.4).
- Before the store profile is first saved, the public profile returns every
  field with its default; it used to return only `hours` and `is_open_now`
  (storefront 0.5).
- An empty cart's `total` is `"0.00"`, not `"0"` (storefront 0.6).

- A cleared or replaced company logo or hero image is now deleted from
  storage after the change commits; it used to stay behind for good.
- Stale documentation: the "staff tier" notes left from before 2026-08-18 in
  the audit, inventory and company contracts and the README; inventory's §9
  claim that declared error codes never fire (none such exist); the audit
  count of emitting apps. The three authenticate error codes that were
  declared but never raised or documented (`AUTH_PASSWORD_CHANGE_REQUIRED`,
  `AUTH_SESSION_REVOKED`, `AUTH_FORBIDDEN_HIERARCHY`) are removed.

- Customer sessions: a refresh that raced a password change could produce a
  session that survived it; sessions now carry `auth_time` through rotation,
  as the staff sessions do since Phase 2. See
  `backend/customers/docs/DEBUG_HISTORY.md` (2026-09-26).
- A refresh that raced a password change could produce a session that
  survived it. Sessions now carry the time of the login behind them
  (`auth_time`) through every refresh. See
  `backend/authenticate/docs/DEBUG_HISTORY.md` (2026-09-26).
- `sync_policy_registry` adds a dependency on a later-declared endpoint in the
  same run. It used to take a second sync, which wrote changelog rows for an
  unchanged registry.
- Deleting a brand also deletes its logo file (it used to be left on disk).
- Order numbers take their year in Nepal time. An order placed between 00:00
  and 05:45 NPT on 1 January used to carry the previous year. Orders also gain
  a `created_at` index for the report and queue date windows (migration
  `orders.0003`).
- `rebuild_stock_cache` no longer overwrites a stock movement recorded while
  it runs. Each variant is now repaired under the stock row lock
  (ROADMAP §3.7).
- Removing a brand logo (`logo: null`) or uploading a replacement now deletes
  the old file from storage. It used to be left orphaned. The low-stock list
  also no longer issues three queries per row. See
  `backend/inventory/docs/DEBUG_HISTORY.md` (2026-09-26).
- `core.settings.development` raised `FileNotFoundError` when `.env.development`
  was absent, instead of falling back to the process environment the way
  `production.py` and `staging.py` already did. This broke the `policy-engine`
  CI job on every run since 2026-08-18. The `test` and `test-postgres` jobs
  failed for the same underlying reason — `test_settings_selection.py` asserted
  a repo-root `.env` fallback that cannot exist in CI, since §10 keeps every
  `.env` out of git. The test is now split on the fixture, so CI verifies the
  fail-closed half of the property rather than failing on the convenience half.
  See `backend/core/docs/DEBUG_HISTORY.md` (2026-09-14).
- `?fiscal_year=` filters now cover the whole Nepali fiscal year. The range
  helper returned Ashadh 31 as an exclusive end, which dropped the last day of
  every year, and the last two in a 32-day Ashadh (including the current FY
  2082/83). The audit log also compared the fiscal-year bounds against UTC
  midnight rather than NPT midnight, which moved both edges by 5h45m. See
  `backend/core/docs/DEBUG_HISTORY.md` and `backend/audit/docs/DEBUG_HISTORY.md`
  (2026-09-26).

### Security

- Runtime dependencies upgraded for known vulnerabilities found by the release
  audit's `pip-audit` pass: Django 6.1 → 6.1.4 (PYSEC-2026-3717),
  djangorestframework 3.18.0 → 3.18.3 (CVE-2026-114136, -114137, -114138) and
  Pillow 12.3.0 → 13.0.0 (42 advisories in its image decoders, which every
  uploaded image passes through). No code change; the full suite passes on the
  new set. Deployers reinstall `requirements/production.txt` (`deploy.md` §14).
- Auth hardening from the 2026-09-27 code audit (owner-approved, §28 items 4–5;
  each app's `DEBUG_HISTORY.md`, 2026-09-27). **Staff clients must adapt:**
  - The API now enforces what it used to only report. While an account holds a
    temporary password, every staff call except `me/` (GET), `logout/` and
    `password/change/` answers 403 `AUTH_PASSWORD_CHANGE_REQUIRED`; then, while
    a superadmin has no confirmed authenticator, everything except those and
    `mfa/enroll/`, `mfa/verify/` answers 403 `AUTH_MFA_ENROLLMENT_REQUIRED`.
  - `POST /api/v1/auth/mfa/enroll/` requires `current_password` (new required
    field; endpoint 2.0.0). Confirming enrolment signs out the other sessions.
  - Password re-checks after login are throttled per account (10/hour): staff
    password change, email change, MFA enrol/disable, backup-code regeneration;
    shopper password change, email change (also 5/hour on its own) and account
    deletion.
  - Staff lockout counts per (username, client IP) pair and per client IP,
    never per username alone, so nobody can keep an account locked from
    elsewhere.
  - Shopper login no longer reveals whether an email has an account: unknown
    emails lock after the same failures with the same 429, and cost the same
    single hash.
  - A login code can be resent at most 3 times, and resends count against the
    5 codes an hour.

[Unreleased]: https://github.com/CodeResound/microworld/compare/v1.0.0...dev
[1.0.0]: https://github.com/CodeResound/microworld/compare/v0.4.0...v1.0.0
[0.4.0]: https://github.com/CodeResound/microworld/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/CodeResound/microworld/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/CodeResound/microworld/releases/tag/v0.2.0
