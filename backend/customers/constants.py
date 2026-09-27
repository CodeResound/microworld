"""Enums, error codes, claims, and limits for the customers app."""

from datetime import timedelta

from django.db import models


class Gender(models.TextChoices):
    MALE = "male", "Male"
    FEMALE = "female", "Female"
    OTHER = "other", "Other"
    UNSPECIFIED = "unspecified", "Unspecified"


class PreferredChannel(models.TextChoices):
    EMAIL = "email", "Email"
    SMS = "sms", "SMS"
    PHONE = "phone", "Phone"


class ReviewStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    PUBLISHED = "published", "Published"
    REJECTED = "rejected", "Rejected"


# The moderation queue's `?status=all`: every status (the customer record's review list).
REVIEW_STATUS_ALL = "all"


class ActivityEventType(models.TextChoices):
    PRODUCT_VIEWED = "product_viewed", "Product Viewed"
    PRODUCT_SEARCHED = "product_searched", "Product Searched"
    WISHLIST_ADDED = "wishlist_added", "Wishlist Added"
    WISHLIST_REMOVED = "wishlist_removed", "Wishlist Removed"
    REVIEW_SUBMITTED = "review_submitted", "Review Submitted"
    CONSENT_CHANGED = "consent_changed", "Consent Changed"
    LOGIN = "login", "Login"
    ORDER_PLACED = "order_placed", "Order Placed"


class SessionRevocationReason(models.TextChoices):
    LOGOUT = "logout", "Logout"
    PASSWORD_CHANGE = "password_change", "Password Change"
    REPLACED_SAME_DEVICE = "replaced_same_device", "Replaced (same device re-login)"
    ROTATED = "rotated", "Rotated (normal refresh rotation)"
    ROTATED_REUSE = "rotated_reuse", "Rotated token reuse detected"
    DEVICE_LIMIT = "device_limit", "Device limit enforcement"
    BLOCKED = "blocked", "Account blocked"
    # Past its idle or absolute lifetime when it was presented (2026-09-27; such
    # sessions were recorded as "rotated" before, which made them look like reuse).
    EXPIRED = "expired", "Expired"
    # Email security (ROADMAP.md §17, Phase 3).
    EMAIL_CHANGE_REVERTED = "email_change_reverted", "Email change reverted"
    ACCOUNT_DELETED = "account_deleted", "Account deleted"


class TokenPurpose(models.TextChoices):
    """What an emailed one-time link is for. Only its hash is stored."""

    VERIFY_EMAIL = "verify_email", "Email Verification"
    PASSWORD_RESET = "password_reset", "Password Reset"
    # "This wasn't me" from the previous address. Survives credential events,
    # so a reset alone cannot cancel the owner's way back; it stops working once
    # the new address is verified AND the password was changed after the email
    # change (owner decision 2026-09-27, SECURITY.md §7).
    EMAIL_REVERT = "email_revert", "Email Change Revert"


class ChallengePurpose(models.TextChoices):
    """What an emailed 6-digit code confirms."""

    LOGIN = "login", "Login from an untrusted device"
    OTP_SETTING = "otp_setting", "Change the always-ask-for-a-code setting"
    DELETE_ACCOUNT = "delete_account", "Delete the account"


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the customers app (§7)."""

    EMAIL_TAKEN = "CUSTOMERS_EMAIL_TAKEN"
    CREDENTIALS_INVALID = "CUSTOMERS_CREDENTIALS_INVALID"
    ACCOUNT_LOCKED = "CUSTOMERS_ACCOUNT_LOCKED"
    ACCOUNT_BLOCKED = "CUSTOMERS_ACCOUNT_BLOCKED"
    REFRESH_INVALID = "CUSTOMERS_REFRESH_INVALID"
    REFRESH_REUSED = "CUSTOMERS_REFRESH_REUSED"
    PASSWORD_INCORRECT = "CUSTOMERS_PASSWORD_INCORRECT"
    PASSWORD_WEAK = "CUSTOMERS_PASSWORD_WEAK"
    ADDRESS_LIMIT_REACHED = "CUSTOMERS_ADDRESS_LIMIT_REACHED"
    WISHLIST_DUPLICATE = "CUSTOMERS_WISHLIST_DUPLICATE"
    WISHLIST_PRODUCT_UNAVAILABLE = "CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE"
    WISHLIST_VARIANT_INVALID = "CUSTOMERS_WISHLIST_VARIANT_INVALID"
    REVIEW_DUPLICATE = "CUSTOMERS_REVIEW_DUPLICATE"
    REVIEW_PRODUCT_UNAVAILABLE = "CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE"
    REVIEW_STATUS_INVALID = "CUSTOMERS_REVIEW_STATUS_INVALID"
    REVIEW_CHANGED = "CUSTOMERS_REVIEW_CHANGED"
    CUSTOMER_ALREADY_BLOCKED = "CUSTOMERS_CUSTOMER_ALREADY_BLOCKED"
    CUSTOMER_NOT_BLOCKED = "CUSTOMERS_CUSTOMER_NOT_BLOCKED"
    CUSTOMER_DELETED = "CUSTOMERS_CUSTOMER_DELETED"
    OTP_REQUIRED = "CUSTOMERS_OTP_REQUIRED"
    OTP_INVALID = "CUSTOMERS_OTP_INVALID"
    OTP_RATE_LIMITED = "CUSTOMERS_OTP_RATE_LIMITED"
    CHALLENGE_INVALID = "CUSTOMERS_CHALLENGE_INVALID"
    TOKEN_INVALID = "CUSTOMERS_TOKEN_INVALID"
    EMAIL_NOTHING_TO_VERIFY = "CUSTOMERS_EMAIL_NOTHING_TO_VERIFY"
    DELETION_BLOCKED = "CUSTOMERS_DELETION_BLOCKED"
    ORIGIN_NOT_ALLOWED = "CUSTOMERS_ORIGIN_NOT_ALLOWED"
    STOCK_ALERT_EMAIL_UNVERIFIED = "CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED"
    STOCK_ALERT_VARIANT_UNAVAILABLE = "CUSTOMERS_STOCK_ALERT_VARIANT_UNAVAILABLE"
    STOCK_ALERT_IN_STOCK = "CUSTOMERS_STOCK_ALERT_IN_STOCK"
    STOCK_ALERT_DUPLICATE = "CUSTOMERS_STOCK_ALERT_DUPLICATE"
    SESSION_CONFLICT = "CUSTOMERS_SESSION_CONFLICT"


# Customer access-token claims (disjoint from authenticate's staff claims —
# each surface's authenticator rejects the other's tokens by construction).
CLAIM_TOKEN_KIND = "token_kind"
CLAIM_CUSTOMER_ID = "customer_id"
CLAIM_CUSTOMER_SESSION_ID = "csid"
TOKEN_KIND_CUSTOMER = "customer"

# DRF throttle scopes (rates in settings DEFAULT_THROTTLE_RATES).
THROTTLE_SCOPE_REGISTER = "customer_register"
THROTTLE_SCOPE_LOGIN = "customer_login_ip"
THROTTLE_SCOPE_REFRESH = "customer_refresh"
THROTTLE_SCOPE_ACTIVITY = "customer_activity"
THROTTLE_SCOPE_RESET_IP = "customer_password_reset_ip"
THROTTLE_SCOPE_RESET_EMAIL = "customer_password_reset_email"
THROTTLE_SCOPE_TOKEN_CONFIRM = "customer_token_confirm"
THROTTLE_SCOPE_CODE = "customer_code"
THROTTLE_SCOPE_EMAIL_RESEND = "customer_email_resend"
# Per customer: every endpoint that re-checks the password after login, and
# email change on its own (each request mails two addresses).
THROTTLE_SCOPE_PASSWORD_CHECK = "customer_password_check"
THROTTLE_SCOPE_EMAIL_CHANGE = "customer_email_change"

# Account lockout (mirrors the staff surface's numbers).
LOCKOUT_FAILURE_LIMIT = 5
LOCKOUT_COOLOFF_MINUTES = 15
# An email with no account locks the same way, counted in the cache under a
# keyed hash of the address (a real account's count lives on its row). Each
# failure is remembered this long; a real account's until a success or a lock.
UNKNOWN_LOGIN_FAILURE_TTL = timedelta(days=1)

# Session rows are the login audit trail, kept this long after their absolute
# expiry and then purged (purge_expired_tokens). A refresh token is useless by
# then, so reuse detection loses nothing (2026-09-27: they were never purged).
SESSION_RETENTION_AFTER_EXPIRY = timedelta(days=90)  # owner-approved 2026-09-27

# Structural limits.
MAX_ADDRESSES_PER_CUSTOMER = 10
REFRESH_TOKEN_BYTES = 48
RECENTLY_VIEWED_LIMIT = 20
ACTIVITY_RETENTION_DAYS = 365

# --- Email security (ROADMAP.md §17, Phase 3) --------------------------------

EMAIL_TOKEN_BYTES = 32
VERIFY_EMAIL_TTL = timedelta(hours=24)
PASSWORD_RESET_TTL = timedelta(minutes=30)
EMAIL_REVERT_TTL = timedelta(days=7)

# Emailed codes: 6 digits, 10 minutes, 5 tries each; 10 wrong codes in an hour
# across every code feed the account lockout; at most 5 new codes an hour.
CODE_DIGITS = 6
CODE_TTL = timedelta(minutes=10)
CODE_MAX_ATTEMPTS = 5
CODE_FAILURE_LIMIT = 10
CODE_FAILURE_WINDOW = timedelta(hours=1)
CHALLENGES_PER_HOUR = 5
# A live code may be emailed again this many times; each resend also spends one
# of the CHALLENGES_PER_HOUR codes (2026-09-27 audit: resends were uncapped).
MAX_RESENDS_PER_CHALLENGE = 3

TRUSTED_DEVICE_TTL = timedelta(days=90)
TRUST_SECRET_BYTES = 32

# Unverified accounts nobody ever signed in to are purged after this long, so an
# address cannot be squatted by registering it first.
UNVERIFIED_PURGE_AFTER = timedelta(days=7)

# The consent wording shown at registration and in account settings; recorded
# with every consent change so the store can prove what was agreed to.
CONSENT_WORDING_VERSION = "2026-09-26"

DELETED_NAME = "Former customer"
DELETED_EMAIL_DOMAIN = "invalid"

# notifications purposes this app registers (security mail, minted at send
# time), and the recovery-request kind it resolves.
MAIL_VERIFY_EMAIL = "customer.verify_email"
MAIL_ACCOUNT_EXISTS = "customer.account_exists"
MAIL_CODE = "customer.code"
MAIL_PASSWORD_RESET = "customer.password_reset"
MAIL_EMAIL_CHANGE_NOTICE = "customer.email_change_notice"
MAIL_NOTICE = "customer.notice"
RECOVERY_PASSWORD_RESET = "customer.password_reset"
# Security mail carrying a live link or code; a credential event cancels it.
MAIL_SECRET_PURPOSES = (MAIL_VERIFY_EMAIL, MAIL_CODE, MAIL_PASSWORD_RESET)


class NoticeKind(models.TextChoices):
    PASSWORD_CHANGED = "password_changed", "Password changed"
    EMAIL_CHANGED = "email_changed", "Email changed"
    OTP_SETTING_CHANGED = "otp_setting_changed", "Sign-in code setting changed"


# The public review list's ?ordering= values (default newest).
REVIEW_ORDERINGS = ("newest", "highest", "lowest")

# The notifications template a back-in-stock alert is rendered from.
STOCK_ALERT_TEMPLATE = "customer_back_in_stock"
