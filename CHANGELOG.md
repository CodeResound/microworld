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

### Added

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

### Changed

- **Breaking for admin sessions:** every `/api/v1/auth/users/*` endpoint now
  answers an admin with `403 PERMISSION_DENIED` before any lookup. It used to
  answer `404 AUTH_USER_NOT_FOUND` on `users/<id>/*`. All eleven endpoints
  declare `requires_superadmin` (registry version 1.1.0). Superadmin behavior
  is unchanged. Approved by the owner on 2026-09-26 (§28 item 5); taken in place
  on `/api/v1/` because an admin was already refused on every one of these
  routes, and only the error code changed.

### Fixed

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

### Deferred

<!--
The §41.8 deferral registry. Every `/release` readiness-audit finding triaged as
non-blocking is recorded here — one bullet per finding: what, why it was
deferred, and the suggested bump type. A later release either ships the item,
leaves it, or retires it with a reason. Silent deletion is forbidden.
-->

- Repo-root `deploy.md` and the `deploy/` configs do not exist yet, and neither
  does the `backend/core/docs/templates/DEPLOYMENT_TEMPLATE.md` they are
  instantiated from (§41.7). The first `/release` must author both. Until then
  `staging.yml` and `production.yml` upload their release bundles without those
  paths. (MINOR)
- ~~`dev` does not contain `main`~~ — **retired 2026-09-26:** the merge-back
  landed in pull request #5 on 2026-09-14 (merge commit `c148d44`), and
  `git rev-list --count dev..main` is now `0`.
- Admin-portal request 1.1, self-service password reset: deferred because the
  V1 concept rules it out and it needs an email integration that does not exist
  (§28 items 1, 9, 10). See `ROADMAP.md` §16.3. (MINOR)
- Admin-portal request 1.5, MFA backup codes: deferred because the V1 concept
  rules them out. django-otp's bundled `otp_static` plugin can provide them
  later without a new package. See `ROADMAP.md` §16.3. (MINOR)
- The trading report's day-over-day "stock at risk" comparison: yesterday's
  value needs a daily snapshot or a ledger replay, so only today's count ships.
  See `ROADMAP.md` §16.3. (MINOR)

[Unreleased]: https://github.com/CodeResound/microworld/compare/main...dev
