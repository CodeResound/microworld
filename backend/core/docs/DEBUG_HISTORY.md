# Debug History — Core

## 2026-12-12 — The deploy settings gate failed whenever SMTP was left blank

**Endpoint/module:** `core.settings.production`, `core.settings.staging`
**Problem:** With `EMAIL_HOST` blank (SMTP optional since 0.4.0, the WhatsApp-MVP setup), `manage.py check --deploy --fail-level WARNING` failed with `mail.E001` ("development-only email backend"). That command is step 5 of `deploy.md` §11 (Deploy sequence) and a step of §14 (Upgrade sequence), so a deployer following the contract stopped there. v0.4.0 shipped with this defect. Found by the 1.0.0 production smoke boot.
**Root cause:** With delivery off, the settings install Django's dummy mail backend on purpose (a stray send can never reach a server). Django 6.1's `MAILERS` checks report that backend as an error under `--deploy`. The 0.4.0 smoke boot ran with `EMAIL_HOST` set, so it never exercised the blank case.
**Changed files:** `settings/production.py`, `settings/staging.py`, `tests/test_deploy_settings.py`
**Fix summary:** While delivery is off, both modules add `mail.E001` to `SILENCED_SYSTEM_CHECKS`. With `EMAIL_HOST` set, nothing is silenced and the check runs as before. Owner approval 2026-12-12 (`CLAUDE.md` §28 item 11).
**Contract impact:** none for the API. `deploy.md` §11 step 5 now passes as documented with SMTP blank.
**Tests added/updated:** `test_deploy_settings.py::EmptyRequiredValueTests::test_delivery_off_passes_the_deploy_check_for_mail` (production and staging, SMTP blank and set; failed before the fix with `mail.E001`).
**Notes for future AI:** `django.core.checks.run_checks()` returns silenced messages too; only the `check` command filters them (`is_silenced()`). Smoke-boot every optional configuration the deployer contract allows, not only the fully configured one.

---

## 2026-12-08 — `reset_dev_data --force` stopped partway with `ProtectedError`

**Endpoint/module:** `core/management/commands/reset_dev_data.py` (development only)
**Problem:** On a populated database `reset_dev_data --force` raised `ProtectedError` at the first model still referenced through `on_delete=PROTECT` (a department by its categories) and left everything before it deleted: a half-wiped database. ROADMAP.md §3.13 item 6.
**Root cause:** It deleted model by model in app-registry order, with no transaction and no regard for PROTECT references (category → department, product → brand/category/type, review → product, and others).
**Changed files:** `core/management/commands/reset_dev_data.py`, `core/tests/test_reset_dev_data.py`
**Fix summary:** The deletion runs in passes inside one transaction. Each model is deleted in its own savepoint; a model whose rows are still protected waits for the next pass. A pass that clears nothing raises `CommandError` naming the blocked models, and the outer transaction rolls everything back.
**Contract impact:** none (a development command; flags unchanged).
**Tests added/updated:** `test_reset_dev_data.py::TestResetDevDataProtectedRows::test_a_populated_catalogue_is_cleared_completely` (failed before: `ProtectedError` on `Category.department`).
**Notes for future AI:** Append-only models (a `QuerySet.delete` override) are still preserved, never deleted. A new PROTECT reference from such a model to a deletable one would make the run fail cleanly and roll back, not half-wipe.

---

## 2026-12-08 — A second uploaded file answered 500

**Endpoint/module:** `core/exceptions.py` (`global_exception_handler`); every multipart endpoint (company profile, inventory brand/category/image uploads, content collections).
**Problem:** `DATA_UPLOAD_MAX_NUMBER_FILES = 1`, and its settings comment said a request with more files "is rejected by Django before any view runs". A collection create carrying a header and a card image answered 500 `INTERNAL_SERVER_ERROR` instead.
**Root cause:** DRF parses the body lazily, on the first `request.data` read inside the view, so Django's `TooManyFilesSent` (a `SuspiciousOperation`) is raised there and reaches DRF's exception handler, which does not know it. `global_exception_handler` treated it as unhandled. The same held for `RequestDataTooBig` and `TooManyFieldsSent`. Django's own `handler400` only covers exceptions raised outside DRF.
**Changed files:** `core/exceptions.py`, `core/tests/test_error_codes.py`, `core/docs/API.md`, `core/docs/INTEGRATION.md`.
**Fix summary:** a `SuspiciousOperation` reaching the DRF handler answers 400 `BAD_REQUEST` (`Bad request.`, `details: {}`), the same envelope Django's `handler400` gives outside DRF. It is logged as a warning by type name only.
**Contract impact:** a 500 becomes the documented 400 `BAD_REQUEST`. Core `API.md` 1.5.0, `INTEGRATION.md` 1.28.0 §3. The one-file limit is unchanged.
**Tests added/updated:** `test_error_codes.py::test_too_many_files_is_a_400_bad_request_not_a_500`; `content/tests/test_collections.py::CollectionAdminTests::test_images_upload_validate_replace_and_clear` sends two files through the real view.
**Notes for future AI:** the settings comment's "before any view runs" is true only for non-DRF views. Any upload endpoint takes one file per request; a form with two images sends two PATCHes.

---

## 2026-09-27 — Remaining HTML error pages, an undocumented `ERROR` code, and exception text in the log

**Endpoint/module:** `core/urls.py` (`handler400`, `handler403`), `core/views.py` (`bad_request`, `permission_denied`), `core/exceptions.py` (`global_exception_handler`, `_FIXED_MESSAGE_MAP`, `_log_unhandled`), `core/constants.py` (`ErrorCode`)
**Problem:** (1) A request Django refused before routing (a `Host` not in `ALLOWED_HOSTS`, any other `SuspiciousOperation`) and Django's own `PermissionDenied` outside a DRF view returned Django's HTML 400/403 pages. (2) DRF's `ParseError`, `UnsupportedMediaType` and `NotAcceptable` were not in `_EXCEPTION_MAP`, so they fell through to the code `ERROR`, documented nowhere, with DRF's message as the text (`JSON parse error - Expecting value: line 1 column 1 (char 0)`, or the client's own content type echoed back). (3) An unhandled exception was logged with `logger.exception(..., extra={"exception": str(exc)})`: the traceback's last line and the extra both carried the exception text, and a PostgreSQL `IntegrityError` repeats the conflicting row (`DETAIL: Key (email)=(...) already exists`).
**Root cause:** (1) Only `handler404`/`handler500` were named. (2) The map listed the exceptions the project raised itself, not the ones DRF's parsers and content negotiation raise. (3) The log call was written for debugging, not for §17's "never log personal data".
**Changed files:** `core/urls.py`, `core/views.py`, `core/exceptions.py`, `core/constants.py`, `core/tests/test_error_handlers.py`, `core/tests/test_error_codes.py`, `core/docs/API.md`, `core/docs/INTEGRATION.md`
**Fix summary:** (1) `handler400 = "core.views.bad_request"` (`BAD_REQUEST`, `Bad request.`) and `handler403 = "core.views.permission_denied"` (`PERMISSION_DENIED`, `Permission denied.`), the same plain-`JsonResponse` envelope as the 404/500 handlers; neither echoes the exception. (2) `_FIXED_MESSAGE_MAP`: `ParseError` → 400 `MALFORMED_REQUEST` `The request body could not be parsed.`, `UnsupportedMediaType` → 415 `UNSUPPORTED_MEDIA_TYPE` `Unsupported media type.`, `NotAcceptable` → 406 `NOT_ACCEPTABLE` `The requested response format is not available.`; `details` is `{}`; an app subclass's `error_code` still wins. (3) `_log_unhandled` logs `Unhandled server error: <ExceptionType> (message omitted)` plus the stack frames (`traceback.format_tb`), with `extra={"exception_type": <name>}`. The frames keep where it failed; the message never reaches the log.
**Contract impact:** Four new global error codes (API.md 1.4.0, INTEGRATION.md 1.23.0 §3). A client that matched on `ERROR` for these cases must match the new codes; `ERROR` was never documented. Status codes are unchanged (400/406/415 as DRF already returned). Operator-visible: the log line for a 500 names the exception type, not its message.
**Tests added/updated:** `test_error_handlers.py`: `TestBadRequestHandler.test_disallowed_host_returns_the_standard_envelope`, `TestPermissionDeniedHandler.test_permission_denied_outside_drf_returns_the_standard_envelope` (both failed before: `text/html; charset=utf-8`). `test_error_codes.py`: `test_a_parse_error_has_a_named_code_and_a_fixed_message`, `test_an_unsupported_media_type_has_a_named_code_and_a_fixed_message`, `test_not_acceptable_has_a_named_code_and_a_fixed_message` (failed before: code `ERROR`), `test_an_unhandled_exception_logs_its_type_and_frames_but_never_its_message` (failed before: the address was in the formatted record).
**Notes for future AI:** The generic fallback in `global_exception_handler` (code `ERROR`) is now reachable only by a bare `APIException` or a new DRF exception class; none is raised in this codebase. Django's own `django.request` logger still records the full exception for errors *outside* DRF (`handler500` path); that path is Django's and was not changed.

---

## 2026-09-27 — `?fiscal_year=2082/99` was answered as 2082/83; `to_bs` read a naive datetime as Nepal time

**Endpoint/module:** `core/nepal/calendar.py` (`fiscal_year_gregorian_range`, `to_bs`), `core/validators.py` (`validate_fiscal_year_label`) — every `?fiscal_year=` filter (audit, orders, inventory, and any caller of `core.querying.parse_date_window`)
**Problem:** (1) `fiscal_year_gregorian_range` parsed only the part before `/`, so `2082/99`, `2082/82` or `2082/x` were accepted and silently answered as 2082/83. (2) `to_bs` documented "UTC or naive" but attached `Asia/Kathmandu` to a naive datetime, so a naive UTC timestamp between 18:15 and 24:00 UTC got the previous BS day.
**Root cause:** (1) The suffix was never compared with the prefix. (2) `dt.replace(tzinfo=NEPAL_TZ)` where the docstring promised UTC.
**Changed files:** `core/nepal/calendar.py`, `core/validators.py` (docstring), `core/tests/test_fiscal_year_window.py`, `core/docs/INTEGRATION.md`
**Fix summary:** (1) The label must fully match `[0-9]{4}/[0-9]{2}` (ASCII digits, surrounding whitespace ignored) and the two digits must equal `(start + 1) % 100`, zero-padded; otherwise `ValueError`, which `validate_fiscal_year_label` turns into the existing 400 `VALIDATION_ERROR`. (2) A naive datetime is made aware as UTC, then converted to NPT; aware datetimes and dates are unchanged. Every caller in the codebase passes an aware model timestamp or a date, so no rendered value changes.
**Contract impact:** `?fiscal_year=` with a mismatched or non-padded suffix is now 400 `VALIDATION_ERROR` instead of a 200 for the wrong-looking-but-accepted label. Valid labels behave exactly as before.
**Tests added/updated:** `test_fiscal_year_window.py`: `FiscalYearLabelTests` (three tests; the mismatched-suffix and validator tests failed before for `2082/99`, `2082/82`, `2082/3`, `2082/083`, `2082/8a`, `02082/83`), `ToBsNaiveDatetimeTests.test_a_naive_datetime_is_treated_as_utc` (failed before: day 31 instead of 32). `audit/tests/test_audit.py`: `test_a_suffix_that_is_not_the_next_year_is_400`.
**Notes for future AI:** The `nepali` package's table ends in BS 2099, so `2099/00` has the right form but still fails (its end, Shrawan 1 2100, is out of range) — a 400, not a 500.

---

## 2026-09-27 — A query outlived the gunicorn worker that started it

**Endpoint/module:** `core/settings/base.py` (`DB_STATEMENT_TIMEOUT_MS`), `deploy/systemd/microworld-web.service`
**Problem:** gunicorn kills a worker after 30 s, but the statement that worker sent keeps running in PostgreSQL, holding its locks and a connection nobody reads from.
**Root cause:** No server-side limit on statement duration.
**Changed files:** `core/settings/base.py`, `core/tests/test_statement_timeout.py`, `deploy/systemd/microworld-web.service`, `deploy/env.production.example`
**Fix summary:** `DB_STATEMENT_TIMEOUT_MS` (default `0` = off; negative refuses to start). When positive, `DATABASES["default"]["OPTIONS"] = {"options": "-c statement_timeout=<ms>"}`. The web unit sets `25000`, just under gunicorn's 30 s; the email worker, the `microworld-job@` units and `deploy/manage.sh` (migrations, one-off commands) do not, so they are unaffected. The example env file says not to put it there, since every process reads that file.
**Contract impact:** None to the API. A request whose query runs past 25 s now fails as a 500 (`INTERNAL_SERVER_ERROR`) with the statement cancelled, instead of the worker being killed with the query left running. New environment variable for deploy.md §7 (Environment contract).
**Tests added/updated:** `core/tests/test_statement_timeout.py` (subprocess boots of production and staging settings): unset and `0` leave `OPTIONS` absent; `25000` sets `-c statement_timeout=25000`; `-1` refuses to start. The positive and negative tests failed before (`'absent'`, exit 0).
**Notes for future AI:** `core.settings.testing` and `testing_postgres` define their own `DATABASES`, so no test run is ever subject to the timeout.

---

## 2026-09-27 — Unrouted URLs and errors outside DRF returned Django's HTML pages

**Endpoint/module:** `core/urls.py` (`handler404`, `handler500`), `core/views.py` (`not_found`, `server_error`)
**Problem:** `GET /api/v1/does-not-exist/` (any unrouted path) returned Django's HTML "Not Found" page, and an exception raised in middleware or a non-DRF view returned the HTML "Server Error" page. A client branching on `error.code` got a body it could not parse (CLAUDE.md §7).
**Root cause:** `core.exceptions.global_exception_handler` only runs for exceptions raised inside a DRF view. Requests that never reach one fall through to Django's own error handlers, and `core/urls.py` named none, so Django's HTML defaults applied.
**Changed files:** `core/urls.py`, `core/views.py`, `core/tests/test_error_handlers.py`, `core/docs/API.md`, `core/docs/INTEGRATION.md`
**Fix summary:** `core/urls.py` names `handler404 = "core.views.not_found"` and `handler500 = "core.views.server_error"`. Both return a plain `JsonResponse` with the envelope the DRF handler builds: `NOT_FOUND` / `Not found.` and `INTERNAL_SERVER_ERROR` / `An unexpected error occurred.`, `details: {}`, `meta: {}`. No new error code. The body never carries exception text; Django logs the exception itself.
**Contract impact:** Error bodies for unrouted URLs and non-DRF 500s change from HTML to the documented JSON envelope. The status codes are unchanged. `API.md` 1.3.0 and `INTEGRATION.md` 1.21.0 §3 describe it. Django applies these handlers only when `DEBUG` is False, so development still shows the technical pages.
**Tests added/updated:** `core/tests/test_error_handlers.py`: an unrouted `/api/v1/` path and a non-API path return the 404 envelope with `X-Request-ID`, and a view raising `RuntimeError` returns the 500 envelope with no exception text or traceback. All three failed against the old code (`text/html; charset=utf-8`).
**Notes for future AI:** *(Closed 2026-09-27, see the entry above: `handler400`/`handler403` and the DRF `ParseError`/`UnsupportedMediaType`/`NotAcceptable` codes.)* `handler400` and `handler403` were still Django's defaults when this entry was written. `handler404` never fires in a DRF view: DRF turns `Http404` into `NOT_FOUND` itself.

---

## 2026-09-27 — `reset_dev_data --force` ran against production settings when `ENVIRONMENT` was unset

**Endpoint/module:** `core/management/commands/reset_dev_data.py`
**Problem:** With `DJANGO_SETTINGS_MODULE=core.settings.production` exported and no `ENVIRONMENT` variable, `reset_dev_data --force` passed its guard and deleted every non-append-only row in the database, every `User` included.
**Root cause:** The guard read `os.environ.get("ENVIRONMENT", "development")`. An unset variable defaulted to `development`, even though the settings package had not been selected through it. Naming a settings module directly bypasses the `ENVIRONMENT` switch in `core/settings/__init__.py`, which is how deploy tooling usually runs it. The docstring said the check matched the settings selector's, but the selector no longer falls back to development and fails closed instead.
**Changed files:** `core/management/commands/reset_dev_data.py`, `core/tests/test_reset_dev_data.py`
**Fix summary:** The guard is now `core.demo_seed.require_development("reset_dev_data")`, which refuses unless `settings.DEBUG` is True. That is the loaded settings, the same check the `seed_demo_*` commands use. The `ENVIRONMENT` variable is no longer read. The docstring now states the real guard, names the real apps (it listed a non-existent `organization` app), and records the `PROTECT` known gap (ROADMAP.md §3.13 item 6) instead of claiming there is none.
**Contract impact:** None to the API. The command's refusal condition changed from `ENVIRONMENT != development` to `settings.DEBUG is False`. `development.py` sets DEBUG True, and staging and production set it False.
**Tests added/updated:** `core/tests/test_reset_dev_data.py`: with DEBUG False, the command refuses (`CommandError`) and deletes nothing, both when `ENVIRONMENT` is unset and when `ENVIRONMENT=development` is stale in the shell. With DEBUG True it still runs (`--dry-run`). The two refusal tests failed against the old code, and the command wiped the test database.
**Notes for future AI:** Never gate a destructive command on an environment variable with a permissive default. Gate on the settings that are actually loaded, and fail closed. The command was later made to delete in passes inside one transaction (entry 2026-12-08).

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
