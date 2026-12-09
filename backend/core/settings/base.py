from datetime import timedelta
from pathlib import Path

from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def require_non_empty(**values: object) -> None:
    """Refuse to start when a required deployment value is present but empty.

    decouple rejects a missing variable, but an example env file copied with a
    line left blank yields ``""`` (or ``[]`` for a list), which would otherwise
    boot and fail later, on the first email or the first request. Staging and
    production call this for every value deploy.md §7 (Environment contract)
    marks required.
    """
    empty = sorted(name for name, value in values.items() if not value)
    if empty:
        raise ImproperlyConfigured(
            f"Required setting(s) empty: {', '.join(empty)}. See deploy.md §7 (Environment contract)."
        )


LOG_DIR = BASE_DIR.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

SECRET_KEY = config("SECRET_KEY")
# Previous keys, newest first, still accepted when *verifying* signed values
# (unsubscribe links in mail already sent) during a SECRET_KEY rotation. They
# never sign anything new. JWTs are signed with SECRET_KEY alone, so a rotation
# still signs everyone out (deploy.md §19 (Operations runbook)).
SECRET_KEY_FALLBACKS = config("SECRET_KEY_FALLBACKS", default="", cast=Csv())
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Enables the pg_trgm-backed GIN indexes used for name search (§39.6).
    # Ships with Django; not a third-party dependency.
    "django.contrib.postgres",
    # Third-party
    "rest_framework",
    "rest_framework_simplejwt",
    "corsheaders",
    "axes",
    "django_otp",
    "django_otp.plugins.otp_totp",
    # Internal
    "core",
    "core.policy_engine",
    "authenticate",
    "audit",
    "inventory",
    "customers",
    "orders",
    "company",
    "notifications",
    "promotions",
    "content",
    "backups",
]

# Switch off every app's signal side effects for this process (§11). Set it for
# bulk imports that would otherwise fire one handler per imported row inside the
# import's own transaction; rebuild afterwards with the owning app's command.
DISABLE_SIGNALS = False

# The authenticate app owns the platform's identity layer with a custom user model.
AUTH_USER_MODEL = "authenticate.User"

# How many reverse proxies sit in front of the application, and therefore how far
# from the right of X-Forwarded-For the real client address is. Read once here
# because two separate subsystems need the same answer — DRF's throttles and
# django-axes' lockout — and a deployment where they disagreed would rate-limit
# one identity while locking out another. See REST_FRAMEWORK["NUM_PROXIES"] and
# the AXES_IPWARE_* block for what each does with it.
#
# 0 (the default) means nothing proxies the app: X-Forwarded-For is ignored
# entirely in favour of REMOTE_ADDR. Set it to the real number of hops at deploy
# time — one for a single nginx, two behind nginx + a load balancer. Too low is
# safe (it reads a trusted hop); too high trusts a header the client controls.
_NUM_PROXIES = config("NUM_PROXIES", default=0, cast=int)

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Must be early — before CommonMiddleware — so CORS headers reach every response.
    "corsheaders.middleware.CorsMiddleware",
    "core.middleware.RequestIDMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # django-otp: must sit directly after AuthenticationMiddleware. Provides
    # request.user.is_verified(), which the OTP-gated admin (core.apps) relies
    # on; JWT API requests never carry a session and are unaffected.
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # django-axes: must be the LAST middleware so it observes the final auth outcome.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"
ASGI_APPLICATION = "core.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("DB_NAME"),
        "USER": config("DB_USER"),
        "PASSWORD": config("DB_PASSWORD"),
        "HOST": config("DB_HOST", default="localhost"),
        "PORT": config("DB_PORT", default="5432"),
        "CONN_MAX_AGE": config("DB_CONN_MAX_AGE", default=60, cast=int),
    }
}

# ---------------------------------------------------------------------------
# Server-side statement timeout.
#
# gunicorn kills a worker that runs past its 30-second timeout, but the query
# that worker started keeps running in PostgreSQL, holding locks and a
# connection nobody is waiting for. A positive DB_STATEMENT_TIMEOUT_MS makes
# the server cancel any statement that runs longer (libpq `options`).
#
# Off (0) by default, and set only on the web unit
# (deploy/systemd/microworld-web.service): migrations, the email worker and the
# scheduled jobs legitimately run long statements and never read it. Guarded by
# core/tests/test_statement_timeout.py.
# ---------------------------------------------------------------------------
DB_STATEMENT_TIMEOUT_MS = config("DB_STATEMENT_TIMEOUT_MS", default=0, cast=int)
if DB_STATEMENT_TIMEOUT_MS < 0:
    raise ImproperlyConfigured("DB_STATEMENT_TIMEOUT_MS must be 0 (off) or a positive number of milliseconds.")
if DB_STATEMENT_TIMEOUT_MS:
    DATABASES["default"]["OPTIONS"] = {"options": f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}"}

# ---------------------------------------------------------------------------
# Cache — the store behind DRF's rate limiting.
#
# This is not a performance cache; nothing in this project caches for speed. It
# exists because DRF's throttle classes keep their counters in it, so whatever
# backend is configured here *is* the rate limiter's memory.
#
# Django's implicit default is LocMemCache, which is per-process. Under any real
# deployment (gunicorn with N workers) that silently multiplies every configured
# limit by N and resets all counters on each restart — so `auth_login_ip:
# 20/minute` is really 20 per minute per worker. Naming the backend here makes
# that visible and overridable rather than inherited by accident.
#
# The default stays local: §37 makes local-first the posture, and a single-process
# deployment is correct for it. A multi-worker deployment must point CACHE_URL at
# a shared backend (Redis/Valkey — a derived, rebuildable store per §37) or its
# rate limits are decorative. Guarded by core/tests/test_production_throttle_cache.py.
# ---------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": config(
            "CACHE_BACKEND",
            default="django.core.cache.backends.locmem.LocMemCache",
        ),
        "LOCATION": config("CACHE_LOCATION", default="microworld-default"),
        # Django's default of 300 entries is far too few for rate-limit
        # counters: past it, a third of the keys are culled at random and the
        # limits they held reset early. One key per client IP per scope.
        "OPTIONS": {"MAX_ENTRIES": config("CACHE_MAX_ENTRIES", default=10000, cast=int)},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Argon2id is the primary password hasher (argon2-cffi backend, ID variant), per the
# authenticate app's security target. PBKDF2 variants remain as fallback verifiers so
# any pre-existing PBKDF2 hashes still validate and are upgraded on next login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

# AxesStandaloneBackend must precede ModelBackend so a locked (username, ip) pair is
# denied before credential verification. ModelBackend does the actual auth.
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

# django-axes: brute-force lockout. Sole failed-attempt counter in the system
# (covers /admin/login/ too). Locks on the (username, ip_address) pair, and on
# ip_address alone. Never on username alone: that let anyone keep any account,
# the superadmin's included, locked from anywhere by failing five times every
# cool-off (2026-09-27 audit). A nested list is one combined parameter in axes.
AXES_FAILURE_LIMIT = config("AXES_FAILURE_LIMIT", default=5, cast=int)
AXES_COOLOFF_TIME = timedelta(minutes=config("AXES_COOLOFF_MINUTES", default=15, cast=int))
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"], "ip_address"]
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ACCESS_FAILURE_LOG = True

# How axes resolves "the client's IP", kept in step with DRF's NUM_PROXIES above
# so the lockout and the throttle can never disagree about who they are counting.
#
# axes defaults to REMOTE_ADDR alone, which is the safe default but the wrong
# answer behind a proxy: REMOTE_ADDR is then the proxy for *every* request, so
# all users share one ip_address bucket. Because AXES_LOCKOUT_PARAMETERS locks on
# ip_address alone as well as on the pair, one attacker's failures would lock out every
# legitimate user arriving through the same proxy — a self-inflicted outage.
#
# With proxies declared, axes counts in from the right of X-Forwarded-For exactly
# as DRF does. With none (the default 0), REMOTE_ADDR stays authoritative and the
# client-supplied header is ignored.
if _NUM_PROXIES:
    AXES_IPWARE_PROXY_COUNT = _NUM_PROXIES
    AXES_IPWARE_META_PRECEDENCE_ORDER = ("HTTP_X_FORWARDED_FOR", "REMOTE_ADDR")

# django-otp: TOTP MFA. The issuer label shown in authenticator apps. The API does
# not rely on OTPMiddleware: the authenticate login service verifies TOTP codes
# directly and binds MFA state to the session it issues. OTPMiddleware (see
# MIDDLEWARE) exists only for the OTP-gated Django admin.
OTP_TOTP_ISSUER = config("OTP_TOTP_ISSUER", default="Microworld")

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------------------
# Uploaded file storage (CLAUDE.md §14, §37).
#
# MEDIA_ROOT is the project's only byte store and is deliberately LOCAL: §37
# makes local-first the default posture (legacy microworld pushed media to S3;
# the remake does not).
#
# **Nothing serves MEDIA_ROOT today.** core/urls.py routes exactly four
# prefixes — admin/, health/, ready/, and api/v1/ — and none of them is a
# static file handler, so no URL maps to the storage volume in any environment.
# Guarded by core/tests/test_media_is_not_served.py.
#
# NOTE for the inventory phase: a storefront must expose product images, which
# ARE public data — unlike this default posture's assumption. When the
# inventory app introduces image uploads, how they are served (a dedicated
# public endpoint or a web-server alias onto a public subtree of MEDIA_ROOT)
# is decided in that app's DATA_CONTRACT/API docs, not by quietly wiring
# django.conf.urls.static.static(MEDIA_URL, ...) here — private uploads (e.g.
# customer invoices) must never ride along onto a public prefix.
#
# The default lands inside backend/mediafiles/, which .gitignore already covers,
# so development uploads can never be committed. Deployments override it with a
# path on a real volume.
# ---------------------------------------------------------------------------
MEDIA_ROOT = Path(config("MEDIA_ROOT", default=str(BASE_DIR / "mediafiles")))

# Files land on disk readable by the owner and the group only. Django's default
# (0o644) would make every applicant document world-readable to any account on
# the host.
# ---------------------------------------------------------------------------
# On-demand database backups (backups app; deploy.md §17 (Backup and restore)).
#
# BACKUP_DIR is where the run_backups job writes pg_dump files: a private
# directory on the host, never under MEDIA_ROOT and never served. The default
# lands in backend/backupfiles/, which .gitignore covers; production sets
# /var/lib/microworld/backups. BACKUP_KEEP is how many successful dumps stay on
# disk (owner decision 2026-12-08: the last 14).
# ---------------------------------------------------------------------------
BACKUP_DIR = Path(config("BACKUP_DIR", default=str(BASE_DIR / "backupfiles")))
BACKUP_KEEP = config("BACKUP_KEEP", default=14, cast=int)
if BACKUP_KEEP < 1:
    raise ImproperlyConfigured("BACKUP_KEEP must be 1 or more.")

FILE_UPLOAD_PERMISSIONS = 0o640
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o750

# One file per request — every upload endpoint in this project accepts exactly
# one. A request carrying more is refused with 400 BAD_REQUEST: by Django before
# routing for a plain view, by core.exceptions when DRF parses the body.
DATA_UPLOAD_MAX_NUMBER_FILES = 1

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "authenticate.authentication.SessionBoundJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "core.exceptions.global_exception_handler",
    # MUST be an integer, never None. Left at DRF's default of None,
    # `SimpleRateThrottle.get_ident` falls through to using the whole
    # X-Forwarded-For header verbatim as the throttle identity — and that header
    # is supplied by the caller. An attacker varying it per request lands in a
    # fresh bucket every time, silently voiding LoginIPThrottle and
    # RefreshThrottle, the two limits standing in front of credential stuffing.
    # An integer makes DRF count in from the right instead, past the hops it
    # trusts, to an address the client cannot forge. See _NUM_PROXIES above.
    "NUM_PROXIES": _NUM_PROXIES,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/hour",
        "user": "1000/hour",
        # authenticate app scoped throttles (per-IP for anon login/refresh bursts;
        # per-username handled by a dedicated scope on the login view).
        "auth_login_ip": "20/minute",
        "auth_login_user": "10/minute",
        "auth_refresh": "60/minute",
        # Staff email recovery (ROADMAP.md §17). Reset requests are limited per IP
        # and per submitted identifier before any lookup, so a 429 says nothing
        # about whether an account exists. Token confirmation (reset, verify,
        # revert) is per IP; a resend of one's own verification is per user.
        "auth_password_reset_ip": "20/hour",
        "auth_password_reset_identifier": "5/hour",
        "auth_token_confirm": "20/minute",
        "auth_email_resend": "5/hour",
        # Every staff endpoint that re-checks the current password after login
        # (password change, email change on PATCH me/, MFA enroll and disable,
        # backup-code regeneration), per user: a stolen session must not become
        # an unlimited password-guessing oracle (2026-09-27 audit).
        "auth_password_check": "10/hour",
        # Public storefront (inventory): browsing is bursty and unauthenticated —
        # the global anon 100/hour would break a shopper mid-page. Scoped per-IP
        # rates sized for page navigation (read) and search-as-you-type (search);
        # the storefront views set these scopes explicitly instead of the
        # default anon/user throttles.
        "storefront_read": "120/minute",
        "storefront_search": "60/minute",
        # The product-page view beacon: one count per page open, so a tighter
        # per-IP rate than browsing keeps a refresh loop from inflating the figure.
        "storefront_view": "30/minute",
        # Public media streams (product images, brand logos, category images):
        # their own bucket, because one listing page loads up to 100 images and
        # shoppers behind a shared (CGNAT) address would otherwise spend the
        # page-read budget on pictures (2026-09-27 audit).
        "storefront_media": "600/minute",
        # customers app: public account endpoints (per-IP) and the logged-in
        # activity tracker (per-customer bursts from page views).
        "customer_register": "10/hour",
        "customer_login_ip": "20/minute",
        "customer_refresh": "60/minute",
        "customer_activity": "120/minute",
        # The shopper-side twin of auth_password_check (password change, email
        # change, account deletion), per customer; and email change on its own,
        # since each request mails the old and the new address.
        "customer_password_check": "10/hour",
        "customer_email_change": "5/hour",
        # Customer email security (ROADMAP.md §17, Phase 3): reset requests per IP
        # and per submitted email (before any lookup); emailed-link confirmation
        # and code entry per IP; a customer asking for another verification link.
        "customer_password_reset_ip": "20/hour",
        "customer_password_reset_email": "5/hour",
        "customer_token_confirm": "20/minute",
        "customer_code": "20/minute",
        "customer_email_resend": "5/hour",
        # One-click unsubscribe (notifications, public): mail providers and the
        # storefront landing page, per IP.
        "notifications_unsubscribe": "30/minute",
        # orders app: checkout consumes stock, so it gets its own per-customer
        # ceiling rather than falling back to the global user 1000/hour.
        "orders_checkout": "20/minute",
    },
}

SIMPLE_JWT = {
    # Short-lived access token; server-side revocation is enforced per-request by
    # authenticate.authentication.SessionBoundJWTAuthentication regardless of lifetime.
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    # Refresh is an opaque, server-stored AuthSession credential — NOT a SimpleJWT
    # refresh token. This lifetime is unused; AUTH_SESSION_* below govern refresh.
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "UPDATE_LAST_LOGIN": False,
    # Algorithm is pinned server-side (never trust an incoming token's alg header).
    "ALGORITHM": "HS256",
    "SIGNING_KEY": config("SECRET_KEY"),
    "ISSUER": config("JWT_ISSUER", default="microworld"),
    "AUDIENCE": config("JWT_AUDIENCE", default="microworld-api"),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
}

# ---------------------------------------------------------------------------
# authenticate app — session + refresh-cookie configuration.
# Access token is returned in the response body; the refresh credential is an
# opaque server-stored token (see authenticate.models.AuthSession).
# ---------------------------------------------------------------------------
AUTH_SESSION_IDLE_LIFETIME = timedelta(hours=config("AUTH_SESSION_IDLE_HOURS", default=12, cast=int))
AUTH_SESSION_ABSOLUTE_LIFETIME = timedelta(days=config("AUTH_SESSION_ABSOLUTE_DAYS", default=7, cast=int))
AUTH_MAX_ACTIVE_DEVICES = config("AUTH_MAX_ACTIVE_DEVICES", default=3, cast=int)

# Customer portal sessions reuse the AUTH_SESSION_* lifetimes above; shoppers
# get a higher device ceiling than staff, and the oldest device is evicted
# rather than the login refused (customers/services.issue_customer_session).
CUSTOMER_MAX_ACTIVE_DEVICES = config("CUSTOMER_MAX_ACTIVE_DEVICES", default=5, cast=int)

# How stale AuthSession.last_used_at may get before an authenticated request
# refreshes it. The column is shown to users on the "your active sessions"
# screen, so it has to mean what it says — but writing it on every request would
# add an UPDATE to the hot path of every authenticated call in the project. A
# coarse resolution buys the honesty for roughly one write per session per
# interval. Set to 0 to write on every request.
AUTH_SESSION_LAST_USED_RESOLUTION = timedelta(minutes=config("AUTH_SESSION_LAST_USED_MINUTES", default=5, cast=int))

# ---------------------------------------------------------------------------
# Outbound email (notifications app; ROADMAP.md §17). Every message goes through
# the notifications outbox and is sent by the `run_email_worker` process, never
# inline in a request. Development prints to the console. Staging and
# production send through SMTP when EMAIL_HOST is set; without it, delivery is
# off and messages stay queued (EMAIL_DELIVERY_ENABLED, owner decision
# 2026-12-09).
# Credentials are read only here, and only the worker ever opens a connection.
# ---------------------------------------------------------------------------
# Django 6.1 replaces the EMAIL_BACKEND/EMAIL_HOST/... settings with MAILERS
# (the old names are removed in 7.0), so the connection is configured here. The
# environment variable names stay EMAIL_* for operators.
SMTP_MAILER_OPTIONS = {
    "host": config("EMAIL_HOST", default="localhost"),
    "port": config("EMAIL_PORT", default=587, cast=int),
    "username": config("EMAIL_HOST_USER", default=""),
    "password": config("EMAIL_HOST_PASSWORD", default=""),
    "use_tls": config("EMAIL_USE_TLS", default=True, cast=bool),
    "use_ssl": config("EMAIL_USE_SSL", default=False, cast=bool),
    "timeout": config("EMAIL_TIMEOUT", default=10, cast=int),
}
_EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
MAILERS = {
    "default": {
        "BACKEND": _EMAIL_BACKEND,
        "OPTIONS": SMTP_MAILER_OPTIONS if _EMAIL_BACKEND.endswith("smtp.EmailBackend") else {},
    }
}
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="Microworld <no-reply@localhost>")
# False leaves every outbox message queued: the worker claims nothing.
EMAIL_DELIVERY_ENABLED = True
EMAIL_REPLY_TO = config("EMAIL_REPLY_TO", default="")
# Links in emails are built only from these, never from the request's Host.
STOREFRONT_BASE_URL = config("STOREFRONT_BASE_URL", default="http://localhost:3000").rstrip("/")
ADMIN_PORTAL_BASE_URL = config("ADMIN_PORTAL_BASE_URL", default="http://localhost:3001").rstrip("/")
# This API's own public origin. Marketing mail carries a one-click unsubscribe
# URL (RFC 8058) that mail providers POST to directly, so it must point here,
# not at a frontend; product images in announcements are served from it too.
PUBLIC_API_BASE_URL = config("PUBLIC_API_BASE_URL", default="http://localhost:8000").rstrip("/")
# Worker-wide ceiling, sized for a typical relay's rate limit.
EMAIL_SEND_RATE_PER_MINUTE = config("EMAIL_SEND_RATE_PER_MINUTE", default=60, cast=int)

# MFA backup codes are stored as HMAC-SHA256 under this key, never under
# SECRET_KEY, so rotating the signing key does not silently void every set.
# Rotating this key is explicit: bump MFA_BACKUP_CODE_KEY_ID and every user
# regenerates. Development falls back to a fixed throwaway; staging and
# production require a real value.
MFA_BACKUP_CODE_KEY = config("MFA_BACKUP_CODE_KEY", default="dev-only-backup-code-key-not-secret")
MFA_BACKUP_CODE_KEY_ID = config("MFA_BACKUP_CODE_KEY_ID", default="1")

# Refresh-cookie transport. Development returns the refresh token in the response
# body (cookie disabled); production overrides AUTH_REFRESH_COOKIE_ENABLED=True with
# Secure/HttpOnly/SameSite set. See core/settings/production.py.
AUTH_REFRESH_COOKIE_ENABLED = False
AUTH_REFRESH_COOKIE_NAME = "microworld_refresh"
AUTH_REFRESH_COOKIE_SECURE = True
AUTH_REFRESH_COOKIE_HTTPONLY = True
AUTH_REFRESH_COOKIE_SAMESITE = "Lax"
AUTH_REFRESH_COOKIE_PATH = "/api/v1/auth/"
# The customer portal uses the same transport rules under its own names and
# path: the refresh token, and the secret that lets a trusted device skip the
# login code (ROADMAP.md §17, Phase 3).
CUSTOMER_REFRESH_COOKIE_NAME = "microworld_customer_refresh"
CUSTOMER_DEVICE_COOKIE_NAME = "microworld_customer_device"
CUSTOMER_COOKIE_PATH = "/api/v1/customers/"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {
            "()": "core.logging.RequestIDFilter",
        },
    },
    "formatters": {
        "structured": {
            "()": "core.logging.StructuredFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "structured",
            "filters": ["request_id"],
        },
        "rotating_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "app.log"),
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 10,
            "formatter": "structured",
            "filters": ["request_id"],
            "encoding": "utf-8",
        },
    },
    "root": {
        "handlers": ["console", "rotating_file"],
        "level": "INFO",
    },
    "loggers": {
        "django": {
            "handlers": ["console", "rotating_file"],
            "level": "INFO",
            "propagate": False,
        },
        "core": {
            "handlers": ["console", "rotating_file"],
            "level": "DEBUG",
            "propagate": False,
        },
    },
}
