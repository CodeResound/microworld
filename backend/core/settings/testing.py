import os
import tempfile

# Provide required env defaults so base settings can import without a running DB or .env file
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("DB_NAME", "test")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_PASSWORD", "test")

from .base import *  # noqa: F401, F403, E402

DEBUG = True

# The test runner swaps every MAILERS entry for the locmem backend (mail.outbox).
STOREFRONT_BASE_URL = "https://shop.example.test"
ADMIN_PORTAL_BASE_URL = "https://admin.example.test"
PUBLIC_API_BASE_URL = "https://api.example.test"

# Uploaded files never touch the repository working tree during a test run.
# Individual upload tests still wrap themselves in override_settings with their
# own temp directory so they can clean up; this is the backstop that keeps a
# test which forgets to do so from writing into backend/mediafiles/.
MEDIA_ROOT = tempfile.mkdtemp(prefix="microworld-test-media-")
BACKUP_DIR = tempfile.mkdtemp(prefix="microworld-test-backups-")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

# DRF throttle state lives in the process cache and is not rolled back between
# tests; disable the scoped auth rates so unrelated tests don't trip them.
# django-axes lockout (DB-backed, rolled back per test) stays enabled so the
# lockout behaviour can be tested directly.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        **REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],  # noqa: F405
        "anon": None,
        "user": None,
        "auth_login_ip": None,
        "auth_login_user": None,
        "auth_refresh": None,
        "auth_password_reset_ip": None,
        "auth_password_reset_identifier": None,
        "auth_token_confirm": None,
        "auth_email_resend": None,
        "auth_password_check": None,
        "customer_register": None,
        "customer_login_ip": None,
        "customer_password_reset_ip": None,
        "customer_password_reset_email": None,
        "customer_token_confirm": None,
        "customer_code": None,
        "customer_email_resend": None,
        "customer_password_check": None,
        "customer_email_change": None,
        "notifications_unsubscribe": None,
        "storefront_view": None,
        "storefront_media": None,
        # The public storefront reads (120 and 60 per minute per IP): every
        # test client shares one IP and the cache outlives each test, so a
        # fast full run tripped them and failed unrelated listing tests with
        # 429 (2026-09-27). The throttle mechanism itself is tested with
        # patched rates (inventory/tests/test_report_history.py).
        "storefront_read": None,
        "storefront_search": None,
    },
}
