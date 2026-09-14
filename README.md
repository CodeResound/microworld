# Microworld

Single-vendor tech-store ecommerce backend — Django + Django REST Framework + PostgreSQL, built on
the governed platform template (`.claude/` rulebook + `core` infrastructure + Core Policy Engine).

Two portals consume this API:

- **Admin portal** — store staff (superadmin / admin / staff tiers): catalogue, stock, orders,
  customers, company profile, audit history.
- **Public storefront** — customers: browse/search the catalogue, accounts, wishlists, reviews,
  orders. (No accounting and no payment-gateway integration — orders are tracked with status logs;
  payment is settled out-of-band.)

> The pre-remake codebase (MySQL, hand-rolled JWT, no permission layer) is preserved in git history
> on `main` prior to the platform port. `LEGACY_ANALYSIS.md` records the full review that motivated
> the rebuild. The rebuild ships six apps, 130 registered endpoints, and 500+ tests; every endpoint
> is policy-registered, contract-documented, and CI-gated.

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
