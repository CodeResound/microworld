# Requirements

Dependencies are split by environment. All files use `==` pinning for production packages.

## Files

| File | Purpose | Installs |
|------|---------|---------|
| `base.txt` | Core runtime dependencies | Django, DRF, psycopg, auth, etc. |
| `development.txt` | Dev + test tooling | `base.txt` + ruff, pytest, pytest-django, pip-audit |
| `production.txt` | Production server | `base.txt` + gunicorn |

## Install

```bash
# Development
pip install -r requirements/development.txt

# Production
pip install -r requirements/production.txt
```

## Vulnerability scan

`pip-audit` (dev tooling) checks the pinned requirements against the PyPI/OSV advisory databases.
Run it before every release (the CVE pass of `/release` Step 1) and whenever a pin changes:

```bash
pip-audit -r requirements/base.txt -r requirements/production.txt   # what servers run
pip-audit -r requirements/development.txt                           # dev tooling
```

It needs network access and sends only package names and versions. A finding is fixed by moving
the pin to a patched version (same `THIRD_PARTY_LIBRARIES.md` + requirements commit rule as a new
dependency's version). It is not a CI gate on purpose: new advisories appear without any code change, so it would turn
unrelated pull requests red. Run it deliberately instead.

## Continuous integration (CI)

The mechanical gates in this project are enforced in two places:

- **`.claude/hooks/`** — fire during an interactive Claude Code session (on Edit/Write and
  git Bash calls). They guide the AI as it works, but a `git push`, a PR, or any commit made
  outside Claude Code bypasses them entirely.
- **`.github/workflows/ci.yml`** — runs on every push and pull request. CI **mirrors** the hooks
  (it does not replace them) so the same checks apply no matter who or what produced the commit.

Both call the single shared runner **`scripts/ci.sh`** so local and CI enforcement can never drift:

```bash
scripts/ci.sh                  # all stages: lint, export, docs, policy, test, test-postgres
scripts/ci.sh lint             # ruff check + ruff format --check on backend/
scripts/ci.sh export           # export_policy_registry --check (registry + OpenAPI artifacts)
scripts/ci.sh docs             # validate_integration_docs --strict
scripts/ci.sh test             # pytest (core.settings.testing — in-memory SQLite)
scripts/ci.sh test-postgres    # pytest (core.settings.testing_postgres — real PostgreSQL)
scripts/ci.sh policy           # migrate -> sync_policy_registry -> validate_policy_engine --strict
```

**The `policy` and `test-postgres` stages need a database;** `lint`, `export`, `docs`, and `test`
all run without one. Supply `DB_*` + `SECRET_KEY` via the environment or your local
`.env.development`. `test-postgres` creates and drops a `test_`-prefixed database, so your own
`DB_NAME` is never touched. Run `scripts/ci.sh` from the repo root with your `.venv` activated
before opening a PR.

> **The suite runs twice, on two engines, and both runs matter.**
> `pytest.ini` defaults to `core.settings.testing` (in-memory SQLite) — fast, no service, and what
> the `test` stage and the `test` CI job use. But production is PostgreSQL, and the two engines
> differ on things SQLite cannot express: `select_for_update` compiles to nothing there (so a
> row-locking bug and its fix are equally invisible), a failed statement does not abort the
> surrounding transaction (so a missing savepoint looks harmless), and `pg_trgm`, collation, and
> `FOR UPDATE ... OF` have no equivalent at all. An authorization and correctness audit on
> 2026-08-01 found two defects of exactly that shape which a green suite had been reporting as
> healthy — and neither fix could be proven by the suite that missed it.
>
> `core.settings.testing_postgres` closes that. It is the same suite against a real PostgreSQL,
> run by `scripts/ci.sh test-postgres`, the `test-postgres` CI job, and the pre-push hook whenever
> a database is reachable. Tests whose behaviour only exists on PostgreSQL guard themselves with
> `connection.vendor == "postgresql"` and **skip** under the SQLite run rather than passing
> vacuously, so that stage is the only place they execute —
> `backend/authenticate/tests/test_transaction_safety.py` is the worked instance. Write new
> transaction- or lock-sensitive tests the same way, and treat a green SQLite-only run as
> necessary but not sufficient for anything touching locking or transaction state.
>
> *This section previously described the `test` stage as running "against PostgreSQL (via the
> `core.settings.ci` settings module)". No such module ever existed. The correction is kept here
> because the false claim is the reason the gap survived as long as it did.*

## Deployment environment variables

Beyond `SECRET_KEY`, `ALLOWED_HOSTS`, and the `DB_*` set, these variables must be set correctly per
environment or a security control silently degrades. Both are read in `core/settings/base.py`, which
carries the full reasoning.

| Variable | Default | Why it matters |
|---|---|---|
| `NUM_PROXIES` | `0` | How many reverse proxies sit in front of the app. Feeds **both** DRF's rate limiting and django-axes' lockout, so the two can never count different client identities. `0` means `X-Forwarded-For` is ignored in favour of `REMOTE_ADDR` — correct when nothing proxies the app. Set it to the real hop count (1 for a single nginx, 2 behind nginx + a load balancer) when deploying behind one; leaving it at `0` there makes every user share the proxy's address, and because axes locks on `ip_address`, one attacker can lock out everyone. Too low is safe, too high trusts a client-supplied header. |
| `CACHE_BACKEND` / `CACHE_LOCATION` | `LocMemCache` | DRF keeps its throttle counters in Django's cache, so this **is** the rate limiter's memory. `LocMemCache` is per-process: under gunicorn with N workers every configured limit becomes N× and all counters reset on each restart. A multi-worker deployment must point these at a shared backend (Redis/Valkey — a derived, rebuildable store per CLAUDE.md §37) or its rate limits are decorative. |
| `DB_STATEMENT_TIMEOUT_MS` | `0` (off) | Server-side PostgreSQL `statement_timeout` in milliseconds, passed as the connection's `-c statement_timeout` option. Set only on the web process (`deploy/systemd/microworld-web.service`, 25000) so a query cannot outlive the gunicorn worker that started it; never in `.env.production`, or migrations, the email worker and scheduled jobs are cut short too. Negative values refuse to start. |

Staging and production additionally **require** `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`
(comma-separated). They have no defaults on purpose: django-cors-headers denies every cross-origin
request when unset, so a missing value fails loudly at startup rather than silently breaking every
browser call.

### Outbound email (the `notifications` app)

Email is sent by a separate long-running process, `python manage.py run_email_worker`, never by the
web process. Only the worker needs the SMTP credentials. Development defaults to the console
backend (mail is printed, not sent); the test runner swaps every mailer to Django's in-memory
backend. Staging and production use Django's SMTP backend when `EMAIL_HOST` is set, and then
**refuse to start** without `DEFAULT_FROM_EMAIL`. With `EMAIL_HOST` blank or unset, email delivery
is off: messages stay queued in the outbox and the worker sends nothing (the WhatsApp MVP runs this
way, owner decision 2026-12-09). Both always **refuse to start** without `STOREFRONT_BASE_URL`,
`ADMIN_PORTAL_BASE_URL` and `PUBLIC_API_BASE_URL`, or when any of them is not `https://`.

**Before any live credential is configured, rotate the SMTP password leaked in the legacy
repository (`LEGACY_ANALYSIS.md` §1).**

| Variable | Default | Meaning |
|---|---|---|
| `EMAIL_BACKEND` | console (development) | Development only; staging and production use SMTP when `EMAIL_HOST` is set |
| `EMAIL_HOST` | `localhost` (development), empty (staging/production) | SMTP relay host. Blank in staging/production turns delivery off |
| `EMAIL_PORT` | `587` | |
| `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` | empty | Relay credentials — secrets, never committed |
| `EMAIL_USE_TLS` / `EMAIL_USE_SSL` | `True` / `False` | STARTTLS on 587, or implicit TLS on 465; not both |
| `EMAIL_TIMEOUT` | `10` | Seconds per SMTP connection |
| `DEFAULT_FROM_EMAIL` | `Microworld <no-reply@localhost>` | Sender. **Required** in staging/production when `EMAIL_HOST` is set; its domain needs SPF, DKIM and DMARC |
| `EMAIL_REPLY_TO` | empty | Optional Reply-To address |
| `EMAIL_SEND_RATE_PER_MINUTE` | `60` | Worker-wide send cap, to stay inside the relay's quota |
| `STOREFRONT_BASE_URL` | `http://localhost:3000` | Every customer link in an email is built from this, never from a request's Host. **Required, https** in staging/production |
| `ADMIN_PORTAL_BASE_URL` | `http://localhost:3001` | The same, for staff links. **Required, https** in staging/production |
| `PUBLIC_API_BASE_URL` | `http://localhost:8000` | This API's own public origin. Announcement emails carry a one-click `List-Unsubscribe` URL that mail providers POST to directly (RFC 8058), and product images, from here. **Required, https** in staging/production |

### MFA backup codes (the `authenticate` app)

| Variable | Default | Meaning |
|---|---|---|
| `MFA_BACKUP_CODE_KEY` | a development-only throwaway | The HMAC key backup codes are stored under. **Required** in staging/production; a long random secret, never committed, and deliberately separate from `SECRET_KEY` so rotating one does not void the other |
| `MFA_BACKUP_CODE_KEY_ID` | `1` | Stored with every code. Changing it (together with the key) retires every existing set; each user then creates new codes |

## Adding a new dependency

Before adding any package, you must complete all steps below in order. Skipping any step is a violation of the project rules (CLAUDE.md §24 and §28).

1. **Get explicit approval** — present the library name, purpose, alternatives considered, and security concerns to the team. Wait for approval before proceeding (CLAUDE.md §28 item 1).
2. **Document it** — add a full entry to `backend/core/docs/THIRD_PARTY_LIBRARIES.md` using the 10-field template (name, purpose, docs link, package name, files used, alternatives considered, redundancy check, security concerns, maintenance status, final decision).
3. **Pin and add to the correct file** — add the package with an exact version pin (`==`) to the right file:
   - Runtime dependency used in staging/production → `requirements/base.txt`
   - Dev/test tooling only → `requirements/development.txt`
   - Production-server-only tooling → `requirements/production.txt`
4. **Install and verify** — `pip install -r requirements/<env>.txt` and confirm the environment works.
5. **Commit both files together** — the `THIRD_PARTY_LIBRARIES.md` entry and the requirements file change must be in the same commit.

## Upgrading a dependency

1. Update the pinned version in the requirements file.
2. Update the `Package` field in `THIRD_PARTY_LIBRARIES.md`.
3. Note the upgrade in `backend/core/docs/DEBUG_HISTORY.md` if it fixes a bug or closes a CVE.
4. Re-run the full test suite before committing.

## Management commands

After installing dependencies and configuring `.env`/`.env.development`, run these in order to take a fresh **development** database to a usable state. For staging or production, follow `deploy.md` §11 (Deploy sequence) instead: it adds `createcachetable` and `collectstatic`, runs every command as the service user through `deploy/manage.sh`, and never seeds demo data. Recurring commands are scheduled by the systemd timers in `deploy/systemd/` (`deploy.md` §13 (Scheduled jobs)):

```bash
python manage.py migrate
python manage.py bootstrap_superadmin
python manage.py sync_policy_registry --by ai --identifier "claude-fable-5"
python manage.py validate_policy_engine --strict
python manage.py seed_demo_data          # optional, development only: the full demo dataset
```

| Command | App | Purpose |
|---------|-----|---------|
| `bootstrap_superadmin` | `authenticate` | Idempotently creates the platform's first superadmin (`authority_type=superadmin`, `is_superuser`), flagged `must_change_password` so the temporary password must be replaced on first login. Needed before anything else. Safe to re-run — returns the existing superadmin instead of duplicating it. Flags: `--username`, `--email`, `--password`, `--display-name` (each falls back to a `SUPERADMIN_*` env var, then a built-in default; an unset password is auto-generated and printed once). |
| `sync_policy_registry` | `core.policy_engine` | Discovers `POLICY_ENDPOINTS` from every installed app's `registry.py` and registers them in the Core Policy Engine. Re-run any time after adding or changing an endpoint's registry entry — idempotent. Flags: `--dry-run`, `--by {human,ai,system}`, `--identifier`. |
| `validate_policy_engine` | `core.policy_engine` | Validates Policy Engine metadata integrity (duplicate permission keys, endpoints missing categories/dependencies, invalid permission-key format, route drift, etc.). Flag: `--strict` (exit code 1 on any finding — use this in CI). |
| `export_policy_registry` | `core.policy_engine` | Emits machine-readable artifacts derived from the registry declarations (no database): the canonical registry JSON or an OpenAPI 3.1 document. Not part of fresh-init. Flags: `--format {registry,openapi}` (default `registry`), `--output <path>` (default stdout), `--check` (fail if the committed artifact drifted — used in CI). |
| `validate_integration_docs` | `core` | Validates that every app exposing endpoints publishes a consumer-facing `docs/INTEGRATION.md` (`CLAUDE.md` §19.1) whose endpoint inventory matches the registry. Reads registry declarations only — no database — so it runs in the DB-less CI job (`scripts/ci.sh docs`). Not part of fresh-init. Flag: `--strict`. |
| `reset_superadmin_password` | `authenticate` | Resets the password of an existing superadmin who cannot use email recovery (no verified email or no authenticator) — disaster recovery, not part of the fresh-init sequence above. Forces a change at next login, revokes sessions, writes an `admin_password_reset` auth event. A blocked superadmin (for example after its previous address used "this wasn't me") is also restored. Refuses to run against a non-superadmin account. Flags: `--username`, `--password` (env-var fallbacks as for bootstrap). |
| `reset_superadmin_mfa` | `authenticate` | Deployment-level MFA recovery for a superadmin who has lost their authenticator **and** every backup code: removes their TOTP device(s) and backup codes and revokes their sessions so they can log in with password alone and re-enroll. Not part of fresh-init. Flag: `--username`. |
| `seed_demo_data` | `core` | **Development only** (refuses unless `settings.DEBUG`). Thin orchestrator for the demo dataset: runs the five per-app `seed_demo_*` commands below in dependency order (staff → company → catalogue → customers → orders), or in reverse with `--remove`. Every row is written through the owning app's services, so it obeys the same rules as API-created data; product and category photos are real (committed under `backend/inventory/demo_assets/`, credited in its `CREDITS.md`), while brand logos and the store logo/hero are generated with Pillow (no network). Result: 3 admins, the store profile + hours, 22 products (20 published, 1 draft, 1 archived) across 5 departments / 10 categories / 10 brands, 10 shoppers, 13 orders covering every status, channel, and payment state, and 3 open carts, backdated over ~11 weeks. Logins: `demo.manager` / `Demo-Admin-Pass-24` (admin portal), `demo.shopper@example.com` / `Demo-Shopper-Pass-24` (storefront; every demo shopper shares it). **Idempotent.** `--remove` deletes demo rows only — hand-made data, the taxonomy it uses, the bootstrapped superadmin, and the append-only auth/audit logs are kept. Flags: `--remove`, `--reset` (remove, then seed), `--customer-password`, `--staff-password`. Set `MEDIA_ROOT` when running from a different checkout than the server so the images land where it reads them. |
| `seed_demo_staff` | `authenticate` | Development only. Creates the three demo `admin` accounts (`demo.manager`, `demo.sales`, `demo.inventory`), no forced password change; `--remove` deletes exactly those usernames. Flags: `--remove`, `--password`. |
| `seed_demo_company` | `company` | Development only. Fills only the **blank** store-profile fields, generates the logo (light/dark) and hero image, and sets business hours if none exist (Saturday closed); `--remove` blanks only fields still holding a seeded value, deletes only seeded image files, and clears hours only if they are exactly the seeded week. Flag: `--remove`. |
| `reset_dev_data` | `core` | **Development only** (refuses unless `settings.DEBUG`; it does not read `ENVIRONMENT`). Deletes every row outside `policy_engine`, content types, auth permissions and groups, and the append-only logs (detected by their blocked bulk delete), including the superadmin. Not part of fresh-init. Deletion is not dependency-ordered, so a populated database can stop partway on a `PROTECT` relation (ROADMAP.md §3.13 item 6). Flags: `--dry-run` (show counts), `--force` (actually delete; one of the two is required). |
| `seed_demo_catalogue` | `inventory` | Development only. The demo taxonomy (departments; product types with descriptions and typed attributes, colour attributes as swatches with a hex per value; categories with a landing photo, description, and SEO fields; brands with logos and SEO fields) and 22 products (20 published, 1 draft, 1 archived) filling every catalogue field: long descriptions, tags, warranty terms, SEO fields, a product video on six, grouped spec sheets, variants with sale prices, EAN-13 barcodes, shipping weights and one discontinued (inactive) variant, real photos from `backend/inventory/demo_assets/` (colour photos bound to their variant; a missing file falls back to a generated image), a backdated stock ledger (including a sold-out and a low-stock variant), 30 days of page-view counts, and related links. Existing taxonomy rows only get their blank fields filled; an existing product is left as it is (use `seed_demo_data --reset` to rebuild it). `--remove` deletes the seeded products with their ledger rows, view counts, image files and their WebP copies, then each seeded taxonomy row nothing else still uses, reporting any it keeps (and taking back a seeded landing photo or logo from a kept one). Flag: `--remove`. |
| `seed_demo_customers` | `customers` | Development only. Ten shoppers on the reserved `demo.microworld.test` domain (plus `demo.shopper@example.com`), created with their email already verified (so they can check out) and without queueing any email, with addresses, wishlists, browsing/search activity, reviews (published / pending / rejected), and one blocked account. `--remove` deletes every demo shopper; run `seed_demo_orders --remove` first. Flags: `--remove`, `--password`. |
| `seed_demo_orders` | `orders` | Development only. Thirteen orders placed through checkout / staff placement and walked through the status machine, with delivery fees and payment facts, plus three open carts. Queues no order email (the seed runs inside `orders.mail.suppressed()`). `--remove` deletes every order owned by a demo shopper — including ones placed by hand while testing — after returning the stock each still holds through `restore_stock`. Flag: `--remove`. |
| `prune_activity_events` | `customers` | Deletes customer `ActivityEvent` rows older than the retention window (default 365 days; refuses under 30) — the one sanctioned delete path for the otherwise append-only behaviour log (`customers/docs/DATA_CONTRACT.md` §6). Intended to run from cron; idempotent. Not part of fresh-init. Flag: `--days`. Scheduled daily at 03:45 NPT by `deploy/systemd/microworld-prune-activity-events.timer`. |
| `send_stock_alerts` | `customers` | Queues one email per pending back-in-stock alert whose variant is active, in stock and on a product the storefront shows, then marks it notified (`customers/docs/DATA_CONTRACT.md` §10); the notifications worker sends the mail. Skips blocked, deleted and unverified accounts. Safe to repeat: each alert is emailed once. Not part of fresh-init. No flags. Scheduled every 30 minutes by `deploy/systemd/microworld-send-stock-alerts.timer`, which is enabled only together with the email worker. |
| `run_email_worker` | `notifications` | The outbound email worker: resolves pending recovery requests, expands live product announcements into emails (200 recipients per announcement per cycle), requeues messages abandoned by a crashed worker, claims due messages with `SKIP LOCKED` and sends them through SMTP, retrying failures at 1 min, 5 min, 30 min, 2 h and 6 h. **Runs as a long-lived service next to gunicorn in every environment that should send mail**; stops cleanly on SIGTERM/SIGINT. Several copies may run at once. Not part of fresh-init. Flags: `--once` (process what is due and exit, for cron or tests), `--batch` (messages per cycle, default 20), `--idle-sleep` (seconds between empty polls, default 5). Deployed as `deploy/systemd/microworld-email-worker.service`, which alone holds the SMTP password. |
| `prune_email_log` | `notifications` | Deletes sent, failed and cancelled outbound emails with their attempts, and resolved recovery requests, older than the retention window (default 365 days). Queued mail is never touched. Intended to run daily from a timer; idempotent. Not part of fresh-init. Flag: `--days`. Scheduled daily at 03:30 NPT by `deploy/systemd/microworld-prune-email-log.timer`. |
| `purge_expired_tokens` | `core` | Orchestrates the daily security clean-up: expired staff email-link tokens (`authenticate`); expired customer links, code challenges a day past expiry, expired trusted devices, and customer accounts never verified and never signed in to that are older than 7 days and are not kept by an order or an open obligation, plus customer sessions 90 days past expiry (`customers` — a registered address nobody proved). Intended to run daily from a timer; idempotent. Not part of fresh-init. No flags. Scheduled daily at 03:15 NPT by `deploy/systemd/microworld-purge-expired-tokens.timer`. |
| `rebuild_stock_cache` | `inventory` | Recomputes every variant's `stock_cached` and every ledger row's `balance_after` from the `StockMovement` quantities (the source of truth; see `inventory/docs/DATA_CONTRACT.md` "Derived / cached values"). For disaster recovery and post-import correction; the service layer maintains both in normal operation. Each variant is repaired under its stock row lock, so it is safe to run while the store is trading. Idempotent; only drifted values are written. No flags. |
| `build_image_derivatives` | `inventory` | Writes the 320/640/1024-pixel WebP copies of product images that the image stream serves for `?w=` (`inventory/docs/API.md` §13.1), for every image missing them. New uploads get theirs automatically; run it once after upgrading to the release that introduced them, and after restoring media. Images over the 40-megapixel upload limit are skipped and counted, not failed. Safe to repeat; exits 1 if any image failed. Not part of fresh-init. Flag: `--force` (rewrite existing copies). |
| `snapshot_stock_at_risk` | `inventory` | Stores today's (Nepal time) closing count of active, published variants at or below their low-stock threshold; the trading report reads it back as yesterday's stock at risk. Schedule it once a day around 23:55 NPT. A re-run on the same day overwrites that day's figure; a missed day shows as `null` in the report. Not part of fresh-init. No flags. Scheduled daily at 23:55 NPT by `deploy/systemd/microworld-snapshot-stock-at-risk.timer`. |
| `run_backups` | `backups` | Runs the on-demand database backup a superadmin queued (`POST /api/v1/backups/admin/runs/`): fails runs left `running` by a killed job, claims the oldest queued run with `SKIP LOCKED`, has `pg_dump --format=custom --no-owner` write `db-<stamp>-<id8>.dump` (mode 600) into `BACKUP_DIR`, records size and SHA-256, then keeps the newest `BACKUP_KEEP` (default 14) dumps. Exits at once when nothing is queued; exits 1 when the run fails. Needs the PostgreSQL client `pg_dump` on `PATH`. Not part of fresh-init. No flags. Scheduled every minute by `deploy/systemd/microworld-run-backups.timer`. |
