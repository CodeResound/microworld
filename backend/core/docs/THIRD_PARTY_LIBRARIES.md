# Third-Party Libraries — Core

## Django

| Field | Value |
|-------|-------|
| **Name** | Django |
| **Purpose** | Web framework |
| **Package** | `Django==6.1.4` (6.1 → 6.1.4 on 2026-12-08, release 0.2.0: `pip-audit` reported PYSEC-2026-3717, fixed in 6.1.1) |
| **Docs** | https://docs.djangoproject.com/en/6.1/ |
| **Files used** | All |
| **Alternatives considered** | FastAPI (rejected: less mature ORM + admin ecosystem for this use case) |
| **Redundancy check** | None — foundational dependency |
| **Security concerns** | Keep up-to-date; subscribe to Django security advisories |
| **Maintenance status** | Active. **Note the support-window trade-off made on 2026-08-18:** the project moved 5.2 LTS → 6.1 (current feature release). 6.1 gets fixes for roughly eight months, whereas 5.2 LTS is patched until April 2028. 6.1 was chosen because the whole test suite (537 tests) and `check --deploy` pass on it with **zero deprecation warnings**, so the codebase is already 6.x-clean. Reverting to LTS is a one-line pin change (`Django==5.2.*`) if a longer window is preferred; the next LTS is 6.2. |
| **Email transport (2026-09-26)** | The `notifications` app sends mail with Django's built-in SMTP backend (`MAILERS`, new in 6.1) over the standard-library `smtplib`, and queues it in a PostgreSQL outbox drained by a management command. **No new package:** Celery, Redis, django-anymail and provider SDKs were considered and not needed (ROADMAP.md §17, owner decision). |
| **Final decision** | Approved — explicitly in architecture spec |

---

## Django REST Framework

| Field | Value |
|-------|-------|
| **Name** | Django REST Framework |
| **Purpose** | API layer — serializers, views, authentication, throttling |
| **Package** | `djangorestframework==3.18.3` (3.18.0 → 3.18.3 on 2026-12-08, release 0.2.0: `pip-audit` reported CVE-2026-114136/114137/114138, fixed in 3.18.2) |
| **Docs** | https://www.django-rest-framework.org/ |
| **Files used** | `core/exceptions.py`, `core/pagination.py`, `core/responses.py`, `core/views.py`, all app views/serializers |
| **Alternatives considered** | None — standard Django API library |
| **Redundancy check** | None |
| **Security concerns** | Monitor DRF releases for security patches |
| **Maintenance status** | Active |
| **Final decision** | Approved — explicitly in architecture spec |

---

## djangorestframework-simplejwt

| Field | Value |
|-------|-------|
| **Name** | Simple JWT |
| **Purpose** | JWT authentication for DRF |
| **Package** | `djangorestframework-simplejwt==5.5.1` |
| **Docs** | https://django-rest-framework-simplejwt.readthedocs.io/ |
| **Files used** | `core/settings/base.py`, future `auth` app |
| **Alternatives considered** | `djoser` (rejected: heavier, includes user management we want to own) |
| **Redundancy check** | None |
| **Security concerns** | Use short-lived access tokens (60 min). Rotate refresh tokens. Never store tokens in localStorage. |
| **Maintenance status** | Active |
| **Final decision** | Approved — explicitly in architecture spec |

---

## psycopg (psycopg3)

| Field | Value |
|-------|-------|
| **Name** | psycopg |
| **Purpose** | PostgreSQL database adapter for Python |
| **Package** | `psycopg[binary]==3.3.10` (3.3.4 → 3.3.10 on 2026-12-09: patch releases, no known vulnerability; deferred by the 0.4.0 audit, owner asked to stay current) |
| **Docs** | https://www.psycopg.org/psycopg3/docs/ |
| **Files used** | Used by Django's database backend |
| **Alternatives considered** | `psycopg2-binary` (rejected: no pre-built wheel for Python 3.14 on ARM Mac) |
| **Redundancy check** | None |
| **Security concerns** | Keep updated; use connection pooling in production |
| **Maintenance status** | Active — psycopg3 is the current maintained version |
| **Final decision** | Approved — psycopg2 was the original choice; psycopg3 is the direct successor, fully supported by Django 5.x |

---

## python-decouple

| Field | Value |
|-------|-------|
| **Name** | python-decouple |
| **Purpose** | Environment variable and `.env` file management |
| **Package** | `python-decouple==3.8` |
| **Docs** | https://github.com/HBNetwork/python-decouple |
| **Files used** | `core/settings/` |
| **Alternatives considered** | `django-environ` (comparable; decouple chosen for simplicity and no Django coupling) |
| **Redundancy check** | None |
| **Security concerns** | Never commit `.env.production`. Validate all required vars at startup. |
| **Maintenance status** | Active |
| **Final decision** | Approved |

---

## ruff

| Field | Value |
|-------|-------|
| **Name** | ruff |
| **Purpose** | Fast Python linter and formatter (dev-only) |
| **Package** | `ruff==0.17.6` (dev dependency; 0.16.3 → 0.17.6 on 2026-12-09) |
| **Docs** | https://docs.astral.sh/ruff/ |
| **Files used** | All Python files via CI and pre-commit |
| **Alternatives considered** | `black` + `flake8` + `isort` (replaced by ruff which does all three) |
| **Redundancy check** | None — replaces multiple tools |
| **Security concerns** | None (dev-only tool) |
| **Maintenance status** | Active |
| **Final decision** | Approved — explicitly required by CLAUDE.md |

---

## pytest + pytest-django

| Field | Value |
|-------|-------|
| **Name** | pytest / pytest-django |
| **Purpose** | Test runner (dev-only) |
| **Package** | `pytest==9.2.0`, `pytest-django==4.14.0` (dev dependency; pytest 9.1.1 → 9.2.0 on 2026-12-09) |
| **Docs** | https://docs.pytest.org / https://pytest-django.readthedocs.io/ |
| **Files used** | All test files |
| **Alternatives considered** | Django's built-in test runner (pytest-django extends it, no conflict) |
| **Redundancy check** | None |
| **Security concerns** | None (dev-only) |
| **Maintenance status** | Active |
| **Final decision** | Approved |

---

## pip-audit

| Field | Value |
|-------|-------|
| **Name** | pip-audit |
| **Purpose** | Checks the pinned requirements against known-vulnerability databases (PyPI / OSV advisories); the CVE pass of the release readiness audit (`/release` Step 1, item 7) (dev-only) |
| **Package** | `pip-audit==2.10.1` (dev dependency) |
| **Docs** | https://pypi.org/project/pip-audit/ |
| **Files used** | None at runtime. Run by hand or before a release: `pip-audit -r requirements/base.txt -r requirements/production.txt` (see `requirements/README.md`) |
| **Alternatives considered** | `safety` (its vulnerability database needs an account and API key for current data); GitHub Dependabot alerts (hosted, off by default under CLAUDE.md §37, and does not run locally before a release) |
| **Redundancy check** | None — no other dependency scans for vulnerabilities |
| **Security concerns** | Sends the names and versions of the audited packages to the PyPI/OSV vulnerability APIs; no source code or secrets. Maintained by the Python Packaging Authority (pypa). Dev-only: never installed on servers |
| **Maintenance status** | Active (pypa) |
| **Final decision** | Approved by the owner 2026-09-27 |

---

## gunicorn

| Field | Value |
|-------|-------|
| **Name** | gunicorn |
| **Purpose** | Production WSGI server (production-only) |
| **Package** | `gunicorn==26.0.0` (prod dependency) |
| **Docs** | https://gunicorn.org/ |
| **Files used** | `core/wsgi.py` (via deployment config) |
| **Alternatives considered** | `uvicorn` (async; preferred if ASGI is adopted later) |
| **Redundancy check** | None |
| **Security concerns** | Run behind a reverse proxy (nginx). Do not expose directly. |
| **Maintenance status** | Active |
| **Final decision** | Approved |

---

## argon2-cffi

| Field | Value |
|-------|-------|
| **Name** | argon2-cffi |
| **Purpose** | Enables Django's `Argon2PasswordHasher` — a memory-hard password hashing algorithm, used as the primary hasher for the `authenticate` app's ministry-grade security target |
| **Package** | `argon2-cffi==25.1.0` |
| **Docs** | https://argon2-cffi.readthedocs.io/ |
| **Files used** | `core/settings/base.py` (`PASSWORD_HASHERS`) |
| **Alternatives considered** | PBKDF2 alone (rejected as primary — not memory-hard, weaker against GPU/ASIC cracking); bcrypt alone (rejected as primary — Argon2 is the current OWASP-recommended default). Both are kept in `PASSWORD_HASHERS` as fallback/legacy verification hashers. |
| **Redundancy check** | None — Django has no built-in Argon2 support without this binding |
| **Security concerns** | Tune memory/time cost parameters for production hardware; monitor CVEs in the `cffi` binding layer |
| **Maintenance status** | Active |
| **Final decision** | Approved — human-approved for the `authenticate` app build (2026-06-22) |

---

## django-axes

| Field | Value |
|-------|-------|
| **Name** | django-axes |
| **Purpose** | Failed-login attempt tracking and automatic brute-force lockout at the Django authentication-backend layer — the sole engine for this in the project, covering every `django.contrib.auth.authenticate()` entry point including `/admin/login/`, which the `authenticate` app's own service-layer login flow does not pass through |
| **Package** | `django-axes==9.1.0` (8.3.1 → 9.1.0 on 2026-12-09. 9.0's breaking changes do not touch this project: it needs Python ≥ 3.11 and Django ≥ 5.2, adds no migration (0010 has been applied since 8.1), and truncates over-long usernames before lockout lookups, which cannot happen here: the login API and the admin login form both cap a username at 150 characters, under axes' 255. 8.3.2 fixed a race in the cache backend) |
| **Docs** | https://django-axes.readthedocs.io/ |
| **Files used** | `core/settings/base.py` (`INSTALLED_APPS`, `AUTHENTICATION_BACKENDS`, `MIDDLEWARE`, `AXES_*` settings); `authenticate/services.py` (calls `django.contrib.auth.authenticate()` so axes can observe the attempt) |
| **Alternatives considered** | A custom counter on `authenticate.UserSecurityState` (rejected — does not cover `/admin/login/`, and would duplicate counting logic axes already does correctly) |
| **Redundancy check** | Deliberately the *only* failed-attempt counter in the system. `authenticate.UserSecurityState` does not store a parallel `failed_login_count`/auto-lockout state — see `authenticate/docs/SECURITY.md` |
| **Security concerns** | `AxesMiddleware` must be the last entry in `MIDDLEWARE`; `AXES_LOCKOUT_PARAMETERS` set to `[["username", "ip_address"], "ip_address"]` — per (username, IP) pair and per IP, never per username alone (balances DoS-lockout risk against distributed credential stuffing) |
| **Maintenance status** | Active |
| **Final decision** | Approved — human-approved for the `authenticate` app build (2026-06-22) |

---

## django-cors-headers

| Field | Value |
|-------|-------|
| **Name** | django-cors-headers |
| **Purpose** | Adds CORS (Cross-Origin Resource Sharing) response headers and preflight (`OPTIONS`) handling, so a frontend served from a different origin/port than the Django API can call it from a browser |
| **Package** | `django-cors-headers==4.9.0` |
| **Docs** | https://github.com/adamchainz/django-cors-headers |
| **Files used** | `core/settings/base.py` (`INSTALLED_APPS`, `MIDDLEWARE`), `core/settings/development.py`, `core/settings/staging.py`, `core/settings/production.py` (`CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOW_CREDENTIALS`) |
| **Alternatives considered** | Hand-rolled middleware adding `Access-Control-Allow-*` headers manually (rejected — reinvents preflight/credentials/Vary-header handling that this library already gets right; would be the only hand-rolled security-relevant middleware in the project) |
| **Redundancy check** | None — no existing CORS handling anywhere in the project |
| **Security concerns** | `CorsMiddleware` must sit high in `MIDDLEWARE` (before `CommonMiddleware`). Development uses an explicit allowlist for `localhost`, `127.0.0.1`, and `192.168.110.58:3000`, plus `CSRF_TRUSTED_ORIGINS` for browser sessions. Staging and production read `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` from required environment values (no default, so a missing value fails at startup) and set `CORS_ALLOW_CREDENTIALS = True`; `CORS_ALLOW_ALL_ORIGINS` is never set. |
| **Maintenance status** | Active |
| **Final decision** | Approved — human-approved for the development-environment CORS fix (2026-06-29) |

---

## django-otp

| Field | Value |
|-------|-------|
| **Name** | django-otp |
| **Purpose** | TOTP-based multi-factor authentication (`otp_totp.TOTPDevice`) for the `authenticate` app's MFA endpoints. `otp_static` is **not** installed. Backup codes (revision 2026-09-26) live in the app's own `MfaBackupCode` model as HMAC-SHA256 under a dedicated `MFA_BACKUP_CODE_KEY`, because `otp_static` stores codes in plain text and its device would satisfy the OTP-gated Django admin (`authenticate/docs/SECURITY.md` §9). No new package |
| **Package** | `django-otp==1.8.0` (1.7.0 → 1.8.0 on 2026-12-09: the TOTP and HOTP admin no longer filter by `key`; unconfirmed devices revoke the session; `match_token` is deprecated, and this project uses `verify_token` only) |
| **Docs** | https://django-otp-official.readthedocs.io/ |
| **Files used** | `core/settings/base.py` (`INSTALLED_APPS`); `authenticate/services.py` and `authenticate/selectors.py` (`TOTPDevice` calls) |
| **Alternatives considered** | A custom TOTP/OTP implementation — rejected; the project rulebook explicitly forbids inventing custom OTP generation |
| **Redundancy check** | No custom `MFADevice` model was created — django-otp's `TOTPDevice` is the single source of truth for the MFA secret. MFA-enrolled state is deliberately *not* stored on `authenticate`'s own models; it is derived live from `TOTPDevice.confirmed` to avoid drift |
| **Security concerns** | The TOTP secret is stored by django-otp's own model (DB-level protection); never log the secret or codes, and never return the secret after enrollment confirmation. No app-level field encryption is added — the concept's "or otherwise strongly protected at rest" is met by database protection |
| **Maintenance status** | Active, long-established |
| **Final decision** | Approved — human-approved for the `authenticate` app build (2026-06-22) |

---

## nepali

| Field | Value |
|-------|-------|
| **Name** | nepali |
| **Purpose** | Bikram Sambat (BS) ↔ Gregorian date conversion. Nepal's official calendar is BS; all date display and input in the system uses BS while storage stays Gregorian UTC. |
| **Package** | `nepali==1.2.0` |
| **Docs** | https://github.com/opensource-nepal/py-nepali |
| **Files used** | `core/nepal/calendar.py` |
| **Alternatives considered** | `nepali-datetime` (older, archived); hand-rolled lookup table (rejected — BS month lengths vary year-to-year by traditional rules; maintaining the table is error-prone and this package is actively maintained by opensource-nepal) |
| **Redundancy check** | No existing BS/AD conversion anywhere in the project |
| **Security concerns** | No network calls; pure date arithmetic against a bundled lookup table. No secrets or PII processed. |
| **Maintenance status** | Active (opensource-nepal organization) |
| **Final decision** | Approved — human-approved as part of Nepal localization foundation (2026-07-02) |

---

## Pillow

| Field | Value |
|-------|-------|
| **Name** | Pillow |
| **Purpose** | Image handling for the catalogue: Django `ImageField` hard-requires it, and `core.media.validate_image_upload` (moved from `inventory.validators` 2026-12-08; shared by inventory, content and company) decodes uploads with it to validate content (never filename extension — the legacy system's extension-only check accepted PDFs on ImageFields, LEGACY_ANALYSIS.md §1.7). |
| **Package** | `Pillow==13.0.0` (12.3.0 → 13.0.0 on 2026-12-08, release 0.2.0: `pip-audit` reported 42 decoder advisories — out-of-bounds reads/writes, use-after-free, decompression-bomb bypasses — all fixed in 13.0.0. A major version; the full suite, including upload validation, re-encoding and WebP derivatives, passed on it unchanged) |
| **Docs** | https://pillow.readthedocs.io/ |
| **Files used** | `core/media.py` (validation and the metadata-stripping re-encode), `inventory/services.py` (WebP derivatives), `inventory/models.py`, `content/models.py`, `company/models.py` (ImageFields) |
| **Alternatives considered** | None viable — Django ImageField requires Pillow specifically; `python-magic` (MIME sniffing only, no decode verification, adds a libmagic system dependency) |
| **Redundancy check** | No existing imaging library in the project |
| **Security concerns** | Image parsers are a classic attack surface; mitigated by pinning a current release, a 5 MB size cap before decode, and `Image.verify()` restricted to JPEG/PNG/WEBP. No network calls. |
| **Maintenance status** | Active (python-pillow organization, frequent CVE-responsive releases) |
| **Final decision** | Adopted with the inventory rebuild (2026-08-18) — required by ImageField, was already a legacy microworld dependency. Flagged for owner ratification in the session completion report (§28 item 1). |

---

## indic-transliteration (REMOVED 2026-07-25)

Removed when the project moved to English-only names (see `CLAUDE.md` §39). It
existed solely to auto-populate the `name` search fields from
Devanagari input; those fields and the whole bilingual name pattern are gone, so
there is nothing left to transliterate. Dropped from `requirements/base.txt` and
from `core/nepal/text.py` in the same change. Kept here as a tombstone rather
than deleted outright, so a future reader who finds the package name in git
history sees why it left.

| Field | Value |
|-------|-------|
| **Name** | indic-transliteration |
| **Purpose** | (former) Devanagari → romanized ASCII transliteration for the `name` search fields |
| **Package** | `indic-transliteration==2.3.82` — no longer installed |
| **Files used** | (former) `core/nepal/text.py` |
| **Final decision** | Removed — the feature it served no longer exists |
