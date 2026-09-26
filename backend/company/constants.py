"""Error codes and limits for the company app."""


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the company app (§7)."""

    HOURS_INVALID = "COMPANY_HOURS_INVALID"


# Streamable media fields on the Company row (whitelist for the media endpoint).
MEDIA_FIELDS = ("logo_light", "logo_dark", "hero_image")

# The store name a profile row starts with, and what the public profile shows
# before that row exists.
DEFAULT_COMPANY_NAME = "Microworld"
