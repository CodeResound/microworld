"""Error codes and limits for the company app."""

import re


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the company app (§7)."""

    HOURS_INVALID = "COMPANY_HOURS_INVALID"


# Streamable media fields on the Company row (whitelist for the media endpoint).
MEDIA_FIELDS = ("logo_light", "logo_dark", "hero_image")

# The only value Company.singleton_key may hold: its unique constraint makes a
# second profile row impossible (uniq_company_singleton).
COMPANY_SINGLETON_KEY = 1

# The store name a profile row starts with, and what the public profile shows
# before that row exists.
DEFAULT_COMPANY_NAME = "Microworld"

# WhatsApp number: E.164, a plus then 8–15 digits with no leading zero.
WHATSAPP_NUMBER_PATTERN = re.compile(r"\+[1-9]\d{7,14}")
