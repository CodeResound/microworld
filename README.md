# Microworld

Single-vendor tech-store ecommerce backend — Django + Django REST Framework + PostgreSQL, built on
the governed platform template (`.claude/` rulebook + `core` infrastructure + Core Policy Engine).

Two portals consume this API:

- **Admin portal** — store staff (superadmin and admin tiers): catalogue, stock, orders,
  customers, company profile, audit history.
- **Public storefront** — customers: browse/search the catalogue, accounts, wishlists, reviews,
  orders. (No accounting and no payment-gateway integration — orders are tracked with status logs;
  payment is settled out-of-band.)

> | You are | Start at |
|---|---|
| Deploying or operating the API | [`deploy.md`](deploy.md) — the deployer contract, with `deploy/` (env example, systemd units and timers, nginx sample, `manage.sh`, `backup.sh`) |
| Building a client (storefront, admin portal) | `backend/core/docs/INTEGRATION.md`, then `FRONTEND_README.md` |
| Developing the backend | Quick start below, then `requirements/README.md` |

> The pre-remake codebase (MySQL, hand-rolled JWT, no permission layer) is preserved in git history
> on `main` prior to the platform port. `LEGACY_ANALYSIS.md` records the full review that motivated
> the rebuild. As of v0.4.0 the rebuild ships ten apps, 254 registered endpoints, and 1,400+ tests;
> every endpoint is policy-registered, contract-documented, and CI-gated.

## Layout

```
.claude/                 governance: CLAUDE.md rulebook, hooks, skills (not tracked)
backend/
  core/                  global infra: settings, urls, middleware, pagination, responses,
                         exceptions, logging, BaseModel, nepal utils, policy_engine/
  authenticate/          staff identity: session-bound JWT, device sessions, TOTP MFA
  audit/                 central append-only activity/change history
  inventory/             catalogue + stock: taxonomy, typed attributes, SKU variants,
                         specs, images, append-only stock ledger, public storefront surface
  customers/             shopper identity (own JWT surface), addresses, wishlist,
                         moderated reviews, activity/preference log
  orders/                cart, atomic checkout, enforced status machine + timeline,
                         staff fulfilment, payment facts (no gateway)
  company/               singleton store profile + business hours (public read)
  notifications/         outbound email: DB outbox, worker, delivery log, announcements
  promotions/            deal campaigns (hand-picked variant prices) and coupons
  content/               policy pages, curated collections, FAQ, blog, home hero slides
  backups/               superadmin-queued pg_dump backups, run by a server job
deploy/                  deployer configs: env example, systemd units + timers, nginx, scripts
deploy.md                the deployer contract (provision, deploy, upgrade, back up, operate)
concepts/                per-app concept + flow docs (the frontend handoff, with each
                         app's docs/INTEGRATION.md)
requirements/            base / development / production
scripts/ci.sh            lint | export | docs | test | policy gates
iterations/              per-session change logs
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements/development.txt
cp .env.development.example .env.development   # fill in real values

# Local PostgreSQL (Docker):
docker run -d --name microworld-postgres -e POSTGRES_USER=microworld \
  -e POSTGRES_PASSWORD=<dev password> -e POSTGRES_DB=microworld_dev \
  -p 5434:5432 postgres:16

bash scripts/ci.sh lint export docs test    # no DB needed
python backend/manage.py migrate
python backend/manage.py sync_policy_registry
python backend/manage.py validate_policy_engine --strict
python backend/manage.py bootstrap_superadmin --username <name>
python backend/manage.py runserver
```

## Demo data

To test the admin portal or the storefront against realistic data, seed the demo dataset. It is
development-only: the commands refuse to run unless `DEBUG` is on.

```bash
python backend/manage.py seed_demo_data            # add the demo dataset (safe to re-run)
python backend/manage.py seed_demo_data --remove   # remove it — demo rows only
python backend/manage.py seed_demo_data --reset    # remove, then seed afresh
```

It fills every app with related records, written through each app's own services:

- 3 admins
- the store profile, with logo, hero image and business hours
- a 16-product catalogue, with generated images and a stock history
- 10 shoppers, with addresses, wishlists and reviews
- 13 orders covering every status, channel and payment state
- 3 open carts

| Portal | Login | Password |
|--------|-------|----------|
| Admin | `demo.manager` (also `demo.sales`, `demo.inventory`) | `Demo-Admin-Pass-24` |
| Storefront | `demo.shopper@example.com` (other shoppers are on `@demo.microworld.test`) | `Demo-Shopper-Pass-24` |

`--remove` keeps everything that is not demo data, including your own products and the categories
and brands they use, the superadmin, and the append-only auth and audit logs. It also returns the
stock that deleted orders still held.

Each app seeds its own rows, and they can be run one at a time, in this order:

1. `seed_demo_staff`
2. `seed_demo_company`
3. `seed_demo_catalogue`
4. `seed_demo_customers`
5. `seed_demo_orders`

Every one accepts `--remove`; remove in the reverse order. Flags and what each command creates are
in `requirements/README.md` (Management commands). If the server runs from a different checkout
than the command, set `MEDIA_ROOT` so the generated images land where the server reads them.

## Editor setup

The Django project root is `backend/`, not the repository root — `manage.py` and
`pytest.ini` (`pythonpath = backend`) both put it on `sys.path`, so imports read
`from core.models import ...`. An editor that doesn't know this reports every
first-party *and* third-party import as unresolved.

Two tracked files fix that for a fresh clone, so no per-developer setup is needed:

- `pyrightconfig.json` — points Pylance/pyright at `.venv` and adds `backend` as a
  source root. Type inference is deliberately `off` (Django needs `django-stubs`
  for it to mean anything; without stubs it reported 2242 false positives here),
  while `reportMissingImports` stays at **error** — the one static signal that
  reliably indicates a real problem.
- `.vscode/settings.json` — interpreter path, pytest integration, and ruff as the
  formatter. Personal files (`launch.json`, `tasks.json`) remain gitignored.

Install the recommended extensions when VS Code offers them (`.vscode/extensions.json`),
and select `.venv/bin/python` if the interpreter prompt appears.

## Integrating a client

Start at `backend/core/docs/INTEGRATION.md` (project entry point), then each app's
`docs/INTEGRATION.md`. `FRONTEND_README.md` explains how to use the documentation set. Never
integrate against source code or the maintainer-facing `API.md` / `DATA_CONTRACT.md`.
