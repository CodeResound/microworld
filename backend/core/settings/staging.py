from pathlib import Path

import decouple
from decouple import Csv

# Same env-file rule as production.py, pointed at .env.staging: read the file
# when present, otherwise OS environment only — never decouple's default
# search, which could consume a stray dev-valued `.env`.
_env_file = Path(__file__).resolve().parents[3] / ".env.staging"
if _env_file.exists():
    decouple.config = decouple.Config(decouple.RepositoryEnv(str(_env_file)))
else:
    decouple.config = decouple.Config(decouple.RepositoryEmpty())
config = decouple.config

from .base import *  # noqa: E402, F401, F403

DEBUG = False

# Refresh token is an HttpOnly cookie in staging; never the dev "body" mode.
#
# This line previously read `AUTH_COOKIE_STRATEGY = "cookie"`, which no code has
# ever read — authenticate/views.py branches on AUTH_REFRESH_COOKIE_ENABLED, and
# base.py leaves that False. So staging asserted the cookie transport in a
# comment while actually returning the refresh token in the JSON response body,
# where any script on the page can read it. Staging holds real enough data to
# make that matter, and it is the environment where the cookie path gets
# exercised before production depends on it.
AUTH_REFRESH_COOKIE_ENABLED = True

# See production.py for why each of these is required rather than defaulted:
# without SECURE_PROXY_SSL_HEADER, SECURE_SSL_REDIRECT below is a redirect loop
# behind a TLS-terminating proxy; without the origin lists the browser cannot
# call the API or send the refresh cookie at all.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CORS_ALLOWED_ORIGINS = config("CORS_ALLOWED_ORIGINS", cast=Csv())
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", cast=Csv())

SECURE_SSL_REDIRECT = True

# ---------------------------------------------------------------------------
# Probes (deploy.md §15 (Health endpoints)). A load balancer or systemd check often calls
# /health/ and /ready/ over plain HTTP, straight at gunicorn, with no
# X-Forwarded-Proto. Without this exemption SECURE_SSL_REDIRECT answers every
# such probe with a 301 and the instance never reports healthy. The probe
# paths carry no data, so serving them over HTTP exposes nothing.
# ---------------------------------------------------------------------------
SECURE_REDIRECT_EXEMPT = [r"^health/$", r"^ready/$"]

# ---------------------------------------------------------------------------
# Logging goes to stdout only (deploy.md §10 (Process model)). base.py also writes a
# RotatingFileHandler, which is not safe with several processes: every
# gunicorn worker and the email worker would rotate the same file on their own
# schedule and lose or interleave lines. systemd's journal collects stdout per
# unit, with timestamps and rotation, and can forward to an aggregator.
# ---------------------------------------------------------------------------
LOGGING["handlers"].pop("rotating_file", None)  # noqa: F405
LOGGING["root"]["handlers"] = ["console"]  # noqa: F405
for _logger in LOGGING["loggers"].values():  # noqa: F405
    _logger["handlers"] = ["console"]
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# ---------------------------------------------------------------------------
# Outbound email (ROADMAP.md §17, §21.1). SMTP is optional: the MVP sells over
# WhatsApp and has no mail relay (owner decision 2026-12-09). With EMAIL_HOST
# unset or blank, email delivery is off: messages are still written to the
# outbox but stay queued, and the worker never claims them, so nothing is
# printed to a log or marked sent. Setting EMAIL_HOST turns delivery on, and
# DEFAULT_FROM_EMAIL is then required. The link bases are always required and
# must be https, because a reset link sent over plain http is readable on the
# wire.
# ---------------------------------------------------------------------------
_EMAIL_HOST = config("EMAIL_HOST", default="").strip()  # noqa: F405
EMAIL_DELIVERY_ENABLED = bool(_EMAIL_HOST)
if EMAIL_DELIVERY_ENABLED:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {**SMTP_MAILER_OPTIONS, "host": _EMAIL_HOST},  # noqa: F405
        }
    }
    DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL")  # noqa: F405 — required once delivery is on
    require_non_empty(DEFAULT_FROM_EMAIL=DEFAULT_FROM_EMAIL)  # noqa: F405
else:
    # Never used while delivery is off (claim_due returns nothing); a dummy
    # backend means a stray send can never reach a real server either.
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.dummy.EmailBackend", "OPTIONS": {}}}
    # Django flags a dummy mailer as mail.E001, which would fail the deploy gate
    # `check --deploy --fail-level WARNING` (deploy.md §11 (Deploy sequence)) for a
    # deliberate, documented state. Silenced only while delivery is off; with
    # EMAIL_HOST set the check runs as usual (owner approval 2026-12-12).
    SILENCED_SYSTEM_CHECKS = [*globals().get("SILENCED_SYSTEM_CHECKS", []), "mail.E001"]
STOREFRONT_BASE_URL = config("STOREFRONT_BASE_URL").rstrip("/")
ADMIN_PORTAL_BASE_URL = config("ADMIN_PORTAL_BASE_URL").rstrip("/")
PUBLIC_API_BASE_URL = config("PUBLIC_API_BASE_URL").rstrip("/")
for _name, _url in (
    ("STOREFRONT_BASE_URL", STOREFRONT_BASE_URL),
    ("ADMIN_PORTAL_BASE_URL", ADMIN_PORTAL_BASE_URL),
    ("PUBLIC_API_BASE_URL", PUBLIC_API_BASE_URL),
):
    if not _url.startswith("https://"):
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured(f"{_name} must be an https:// URL; email links are built from it.")

# A dedicated, required key for MFA backup codes (see base.py).
MFA_BACKUP_CODE_KEY = config("MFA_BACKUP_CODE_KEY")  # noqa: F405 — required, no default

# Every required value must be non-empty, not merely present (deploy.md §7 (Environment contract)).
require_non_empty(  # noqa: F405
    SECRET_KEY=SECRET_KEY,  # noqa: F405
    ALLOWED_HOSTS=ALLOWED_HOSTS,  # noqa: F405
    DB_NAME=DATABASES["default"]["NAME"],  # noqa: F405
    DB_USER=DATABASES["default"]["USER"],  # noqa: F405
    DB_PASSWORD=DATABASES["default"]["PASSWORD"],  # noqa: F405
    CACHE_BACKEND=CACHES["default"]["BACKEND"],  # noqa: F405
    CORS_ALLOWED_ORIGINS=CORS_ALLOWED_ORIGINS,
    CSRF_TRUSTED_ORIGINS=CSRF_TRUSTED_ORIGINS,
    MFA_BACKUP_CODE_KEY=MFA_BACKUP_CODE_KEY,
)
