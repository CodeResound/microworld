"""Enums, error codes, claims, and limits for the customers app."""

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
    REVIEW_DUPLICATE = "CUSTOMERS_REVIEW_DUPLICATE"
    REVIEW_PRODUCT_UNAVAILABLE = "CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE"
    REVIEW_STATUS_INVALID = "CUSTOMERS_REVIEW_STATUS_INVALID"
    CUSTOMER_ALREADY_BLOCKED = "CUSTOMERS_CUSTOMER_ALREADY_BLOCKED"
    CUSTOMER_NOT_BLOCKED = "CUSTOMERS_CUSTOMER_NOT_BLOCKED"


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

# Account lockout (mirrors the staff surface's numbers).
LOCKOUT_FAILURE_LIMIT = 5
LOCKOUT_COOLOFF_MINUTES = 15

# Structural limits.
MAX_ADDRESSES_PER_CUSTOMER = 10
REFRESH_TOKEN_BYTES = 48
RECENTLY_VIEWED_LIMIT = 20
ACTIVITY_RETENTION_DAYS = 365
