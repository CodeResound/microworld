from pathlib import Path

import decouple
from decouple import Csv

# §10: production reads .env.production when the file exists. When it does not,
# fall back to the OS environment ONLY (RepositoryEmpty) — never decouple's
# default search path, which would silently consume a stray dev-valued `.env`
# sitting in the working directory. Must run before `from .base import *` so
# base.py's config() reads the right source.
_env_file = Path(__file__).resolve().parents[3] / ".env.production"
if _env_file.exists():
    decouple.config = decouple.Config(decouple.RepositoryEnv(str(_env_file)))
else:
    decouple.config = decouple.Config(decouple.RepositoryEmpty())
config = decouple.config

from .base import *  # noqa: E402, F401, F403

DEBUG = False

# Refresh token is a Secure HttpOnly cookie in production; never the dev "body" mode.
# AUTH_REFRESH_COOKIE_ENABLED is the setting authenticate/views.py actually reads;
# the *_SECURE/HTTPONLY/SAMESITE flags are inherited from base.py (Secure +
# HttpOnly + Lax).
AUTH_REFRESH_COOKIE_ENABLED = True

# ---------------------------------------------------------------------------
# Throttle-counter store.
#
# base.py defaults CACHES to per-process LocMemCache, which is correct for the
# local-first posture but decorative in a multi-worker deployment: every DRF
# limit silently multiplies by the worker count and resets on restart
# (2026-08-17 security audit, S5). Production therefore refuses to inherit the
# default silently: CACHE_BACKEND is required here. Point it at a shared
# backend (Redis/Valkey — a derived, rebuildable store per §37); choosing
# LocMemCache explicitly is permitted only alongside THROTTLE_SINGLE_WORKER=
# true, which is the operator's signed acknowledgment of a one-worker deploy.
# ---------------------------------------------------------------------------
CACHES["default"]["BACKEND"] = config("CACHE_BACKEND")  # noqa: F405 — required, no default
if "locmem" in CACHES["default"]["BACKEND"] and not config(  # noqa: F405
    "THROTTLE_SINGLE_WORKER", default=False, cast=bool
):
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        "CACHE_BACKEND is LocMemCache: rate limits are per-process and reset on "
        "restart. Set a shared cache backend, or set THROTTLE_SINGLE_WORKER=true "
        "to acknowledge a single-worker deployment."
    )

# ---------------------------------------------------------------------------
# TLS termination.
#
# SECURE_SSL_REDIRECT below sends any request Django considers insecure to https.
# Behind a TLS-terminating proxy every proxied request arrives over plain HTTP on
# the loopback, so without this header Django judges all of them insecure and
# redirects them — to a URL that terminates at the same proxy and arrives over
# HTTP again. That is an unconditional redirect loop: the whole site, down, on
# the first request after deploy.
#
# The proxy MUST strip any client-supplied X-Forwarded-Proto and set it itself.
# If it forwards the client's value, this becomes a way to tell Django a plain
# HTTP request was secure, and the secure-cookie flags stop meaning anything.
# ---------------------------------------------------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ---------------------------------------------------------------------------
# Browser origins.
#
# django-cors-headers denies every cross-origin request when CORS_ALLOWED_ORIGINS
# is unset, and CORS_ALLOW_CREDENTIALS defaults to False — so a frontend served
# from its own domain could neither call the API nor send the refresh cookie.
# There is no safe default to guess here, so these are required environment
# values: a deployment that forgets them fails visibly in the browser rather than
# quietly widening access.
#
# ALLOW_ALL_ORIGINS is never set in this file. With CORS_ALLOW_CREDENTIALS on it
# would let any site on the internet make authenticated calls with the user's
# refresh cookie attached.
# ---------------------------------------------------------------------------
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
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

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
