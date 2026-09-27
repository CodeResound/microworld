# Debug History — Core

## 2026-09-27 — Unrouted URLs and errors outside DRF returned Django's HTML pages

**Endpoint/module:** `core/urls.py` (`handler404`, `handler500`), `core/views.py` (`not_found`, `server_error`)
**Problem:** `GET /api/v1/does-not-exist/` (any unrouted path) returned Django's HTML "Not Found" page, and an exception raised in middleware or a non-DRF view returned the HTML "Server Error" page. A client branching on `error.code` got a body it could not parse (CLAUDE.md §7).
**Root cause:** `core.exceptions.global_exception_handler` only runs for exceptions raised inside a DRF view. Requests that never reach one fall through to Django's own error handlers, and `core/urls.py` named none, so Django's HTML defaults applied.
**Changed files:** `core/urls.py`, `core/views.py`, `core/tests/test_error_handlers.py`, `core/docs/API.md`, `core/docs/INTEGRATION.md`
**Fix summary:** `core/urls.py` names `handler404 = "core.views.not_found"` and `handler500 = "core.views.server_error"`. Both return a plain `JsonResponse` with the envelope the DRF handler builds: `NOT_FOUND` / `Not found.` and `INTERNAL_SERVER_ERROR` / `An unexpected error occurred.`, `details: {}`, `meta: {}`. No new error code. The body never carries exception text; Django logs the exception itself.
**Contract impact:** Error bodies for unrouted URLs and non-DRF 500s change from HTML to the documented JSON envelope. The status codes are unchanged. `API.md` 1.3.0 and `INTEGRATION.md` 1.21.0 §3 describe it. Django applies these handlers only when `DEBUG` is False, so development still shows the technical pages.
**Tests added/updated:** `core/tests/test_error_handlers.py`: an unrouted `/api/v1/` path and a non-API path return the 404 envelope with `X-Request-ID`, and a view raising `RuntimeError` returns the 500 envelope with no exception text or traceback. All three failed against the old code (`text/html; charset=utf-8`).
**Notes for future AI:** `handler400` and `handler403` are still Django's defaults. A `DisallowedHost` or `SuspiciousOperation` outside DRF still returns an HTML 400. The DRF exception map (`ParseError` etc.) is a separate path. `handler404` never fires in a DRF view: DRF turns `Http404` into `NOT_FOUND` itself.

---

## 2026-09-27 — `reset_dev_data --force` ran against production settings when `ENVIRONMENT` was unset

**Endpoint/module:** `core/management/commands/reset_dev_data.py`
**Problem:** With `DJANGO_SETTINGS_MODULE=core.settings.production` exported and no `ENVIRONMENT` variable, `reset_dev_data --force` passed its guard and deleted every non-append-only row in the database, every `User` included.
**Root cause:** The guard read `os.environ.get("ENVIRONMENT", "development")`. An unset variable defaulted to `development`, even though the settings package had not been selected through it. Naming a settings module directly bypasses the `ENVIRONMENT` switch in `core/settings/__init__.py`, which is how deploy tooling usually runs it. The docstring said the check matched the settings selector's, but the selector no longer falls back to development and fails closed instead.
**Changed files:** `core/management/commands/reset_dev_data.py`, `core/tests/test_reset_dev_data.py`
**Fix summary:** The guard is now `core.demo_seed.require_development("reset_dev_data")`, which refuses unless `settings.DEBUG` is True. That is the loaded settings, the same check the `seed_demo_*` commands use. The `ENVIRONMENT` variable is no longer read. The docstring now states the real guard, names the real apps (it listed a non-existent `organization` app), and records the `PROTECT` known gap (ROADMAP.md §3.13 item 6) instead of claiming there is none.
**Contract impact:** None to the API. The command's refusal condition changed from `ENVIRONMENT != development` to `settings.DEBUG is False`. `development.py` sets DEBUG True, and staging and production set it False.
**Tests added/updated:** `core/tests/test_reset_dev_data.py`: with DEBUG False, the command refuses (`CommandError`) and deletes nothing, both when `ENVIRONMENT` is unset and when `ENVIRONMENT=development` is stale in the shell. With DEBUG True it still runs (`--dry-run`). The two refusal tests failed against the old code, and the command wiped the test database.
**Notes for future AI:** Never gate a destructive command on an environment variable with a permissive default. Gate on the settings that are actually loaded, and fail closed. The command still is not dependency-ordered (`ProtectedError` partway on a populated database); that is a separate open item.

---

## 2026-09-27 — Listing tests failed with 429 when the whole suite ran fast

**Endpoint/module:** `core/settings/testing.py` (`REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`)
**Problem:** Two `inventory/tests/test_public.py::NumericRangeFilterTests` tests failed in a full run with 429 `RATE_LIMIT_EXCEEDED`, and passed on their own.
**Root cause:** The storefront scopes `storefront_read` (120/minute/IP) and `storefront_search` (60/minute/IP) were still live in tests. Every test client shares one IP, and the throttle history lives in the process cache, which no test rolls back. The storefront test count grew in ROADMAP.md §18, so a fast full run passed 120 public reads within a minute.
**Changed files:** `core/settings/testing.py`
**Fix summary:** Both scopes are `None` in the test settings, like the auth and beacon scopes already were. The throttle mechanism keeps its own test with patched rates (`inventory/tests/test_report_history.py::test_the_beacon_is_throttled_per_ip`).
**Contract impact:** None: test settings only.
**Tests added/updated:** none. The two tests pass again in the full run.
**Notes for future AI:** A test that fails only in a full run is often shared process state, and the cache is the usual suspect. Adding a public endpoint's tests adds to one shared per-IP budget; keep that scope disabled in the test settings and test throttling with patched rates.

---

## 2026-09-26 — Fiscal-year ranges ended a day or two early

**Endpoint/module:** `core.nepal.calendar.fiscal_year_gregorian_range`, `core.querying.resolve_window`/`narrow_to_window`
**Problem:** Any `?fiscal_year=` filter left out the last day of Ashadh, and the last two days in a year where Ashadh has 32 days. FY 2081/82 and the current FY 2082/83 are both 32-day years.
**Root cause:** The function returned `to_gregorian(end_year, 3, 31)` as the end. Its docstring called that a "safe upper bound", but it is really the first excluded day, because every caller compares `< end`. `resolve_window`'s docstring already stated the end was exclusive, so the helper and its callers disagreed about which day was meant. The `try/except` fallback to Ashadh 30 was never reachable, since Ashadh always has at least 31 days.
**Changed files:** `nepal/calendar.py`, `tests/test_fiscal_year_window.py`
**Fix summary:** The end is now Shrawan 1 of the following fiscal year, which is exclusive by definition and does not depend on how long Ashadh is. The docstring now states that it is exclusive. No caller changed: `core.querying`, `core.validators` and `audit.selectors` already used it as exclusive.
**Contract impact:** None to any response shape. Every `?fiscal_year=` filter now covers the whole year. `audit` is the only endpoint using it today; the planned order reports and date filters will use it through `narrow_to_window`.
**Tests added/updated:** `core/tests/test_fiscal_year_window.py` checks the 31-day and 32-day Ashadh last days, that consecutive years join with no gap, and what `resolve_window` passes through. All four tests failed against the old code.
**Notes for future AI:** A fiscal year is best bounded by the next year's first day. Month lengths in the BS calendar change from year to year, so any "last day" constant is wrong in some year.

---

## 2026-09-14 — `development.py` could not be imported without `.env.development`, breaking CI

**Endpoint/module:** `core.settings.development`, `core.tests.test_settings_selection`
**Problem:** Three of the four CI jobs had failed on every run since 2026-08-18, including on `main`. `policy-engine` died on import with `FileNotFoundError: .../.env.development`; `test` and `test-postgres` failed `test_settings_selection.py::test_unset_environment_falls_back_to_repo_root_dotenv` with `ImproperlyConfigured: ENVIRONMENT is unset or invalid (got None)`.
**Root cause:** One cause with two faces — §10 keeps every `.env` out of git, examples included, so no env file exists in CI, but two places assumed one did. `development.py` called `decouple.Config(decouple.RepositoryEnv(_env_file))` unconditionally, which opens the file eagerly and raises when it is absent; its siblings `production.py` and `staging.py` had already solved this, guarding with `if _env_file.exists()` and falling back to `RepositoryEmpty()` (OS environment only). `development.py` was simply never given the same guard, and nothing caught it because every developer machine has the file. The test, separately, asserted the repo-root `.env` fallback resolves — true locally, impossible in CI.
**Changed files:** `settings/development.py` (env-file guard), `tests/test_settings_selection.py` (split the unset-`ENVIRONMENT` case)
**Fix summary:** `development.py` now uses the same present/absent guard as `production.py` and `staging.py`, so an absent `.env.development` falls back to the process environment instead of raising. The test was split on the fixture rather than skipped: `test_unset_environment_falls_back_to_repo_root_dotenv` runs only where a repo-root `.env` exists, and a new `test_unset_environment_without_dotenv_refuses_to_boot` runs only where it does not, asserting the S4 fail-closed property — so CI now actively verifies the security-relevant half instead of failing on the convenience half.
**Contract impact:** None. No endpoint, model, or envelope changed. Behaviour on a machine that has `.env.development` is byte-identical; only the previously-fatal absent-file path changed.
**Tests added/updated:** `core/tests/test_settings_selection.py` — added `test_unset_environment_without_dotenv_refuses_to_boot`; gated the existing fallback test on the fixture. Verified in a `.env`-free copy of the tree (3 passed, 1 skipped, the fail-closed case passing) and locally with the files present (3 passed, 1 skipped, the fallback case passing).
**Notes for future AI:** When one settings module in a family is missing a guard its siblings have, treat it as a bug rather than a style difference — `production.py` and `staging.py` both carried the comment explaining exactly why the guard is needed. Also: a test that depends on a gitignored file passes forever locally and fails forever in CI, and nobody looking at a green local run will see it.

---

## 2026-08-01 — The standard error envelope discarded `WWW-Authenticate` and `Retry-After`

**Endpoint/module:** `core.exceptions.global_exception_handler`
**Problem:** Every 401 in the project was returned without a `WWW-Authenticate` header (RFC 7235 requires one on every 401), and every 429 without `Retry-After` — so a throttled client had no way to learn when to retry and could only guess, which is what turns a rate limit into a retry storm.
**Root cause:** The handler calls DRF's `exception_handler`, which builds those headers onto the response it returns, then discards that response entirely in favour of a freshly constructed standard-envelope one. The body was carried across; the headers were not. Easy to miss because the headers belong to the HTTP exchange rather than to the envelope this module exists to standardise.
**Changed files:** `exceptions.py` (`_protocol_headers`, `_error_response`)
**Fix summary:** `_protocol_headers` re-derives the two headers from the exception's `auth_header`/`wait` attributes — the same source DRF reads, so the two can never disagree — and `_error_response` accepts and applies them. The envelope is unchanged.
**Contract impact:** `API.md` — additive only. Responses that previously lacked these headers now carry them; no body, status code, or error code changed.
**Tests added/updated:** `core/tests/test_error_headers.py` — a throttled response carries `Retry-After` while keeping the standard envelope, a 401 with an auth scheme carries `WWW-Authenticate`, and an exception with neither adds neither.
**Notes for future AI:** When replacing a framework's response object, check what it attached besides the body. Headers, cookies, and status are all carried on the object being thrown away.

---

## 2026-08-01 — Rate limiting was bypassable and per-process; TLS redirect looped behind a proxy

**Endpoint/module:** `core.settings.base`, `core.settings.production`, `core.settings.staging`
**Problem:** Four independent configuration defects, all invisible to the suite because no test loads the deployment settings modules.
1. `REST_FRAMEWORK["NUM_PROXIES"]` was unset. At DRF's default of `None`, `SimpleRateThrottle.get_ident` falls through to using the whole client-supplied `X-Forwarded-For` header as the throttle identity, so varying it per request yields a fresh bucket every time — voiding `LoginIPThrottle` and `RefreshThrottle`, the two limits in front of credential stuffing.
2. No `CACHES` block existed, so DRF's throttle counters lived in the implicit `LocMemCache` — per-process. Under gunicorn with N workers every configured rate limit was really N×, and all counters reset on each restart.
3. `production.py` set `SECURE_SSL_REDIRECT = True` without `SECURE_PROXY_SSL_HEADER`. Behind a TLS-terminating proxy every request arrives over plain HTTP, so Django would judge all of them insecure and redirect to a URL that arrives over HTTP again — an unconditional redirect loop on the first request after deploy.
4. Neither `production.py` nor `staging.py` set `CORS_ALLOWED_ORIGINS`, `CORS_ALLOW_CREDENTIALS`, or `CSRF_TRUSTED_ORIGINS`; they existed only in `development.py`. django-cors-headers denies all cross-origin requests when unset, so a frontend on its own domain could neither call the API nor send the refresh cookie.
**Root cause:** Each is a Django/DRF default that is safe in development and wrong in deployment, and nothing exercises the deployment settings modules. (3) and (4) in particular only fail once a real proxy and a real browser are in front of the app.
**Changed files:** `settings/base.py` (`_NUM_PROXIES`, `CACHES`, `REST_FRAMEWORK["NUM_PROXIES"]`, `AXES_IPWARE_*`), `settings/production.py`, `settings/staging.py`, `.env.development.example`
**Fix summary:** `_NUM_PROXIES` is read once from the environment (default 0 — no proxies, `X-Forwarded-For` ignored) and feeds both DRF's throttles and django-axes' lockout, so the two can never count different identities. `CACHES` is named explicitly with a comment stating that it *is* the rate limiter's memory and that a multi-worker deployment must point it at a shared backend. `SECURE_PROXY_SSL_HEADER` is set in both deployment modules. The three origin settings are required environment values with no default, so a deployment that forgets them fails loudly at startup rather than silently denying every browser request.
**Contract impact:** Deployment-affecting. `NUM_PROXIES` must be set to the real hop count in any proxied environment, and `CORS_ALLOWED_ORIGINS`/`CSRF_TRUSTED_ORIGINS` are now mandatory in staging and production.
**Tests added/updated:** None — the settings modules are not importable under the test settings. Verified by loading `core.settings.production` and `core.settings.staging` directly with and without the required environment.
**Notes for future AI:** `AXES_IPWARE_META_PRECEDENCE_ORDER` defaults to `("REMOTE_ADDR",)`, so django-axes does *not* trust `X-Forwarded-For` out of the box — the opposite of DRF. The two subsystems had opposite defaults for the same question, which is why the value is now read once and shared.
