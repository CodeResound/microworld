"""Constants and error codes for the content app (``content/docs/API.md``)."""

PAGE_TITLE_MAX_LENGTH = 200
PAGE_BODY_MAX_LENGTH = 100_000
PAGE_SEO_TITLE_MAX_LENGTH = 70
PAGE_SEO_DESCRIPTION_MAX_LENGTH = 160
PAGE_SLUG_MAX_LENGTH = 80
PAGE_SEARCH_MAX_LENGTH = 100

# Link targets a page body may use. Anything else with a scheme (javascript:,
# data:, vbscript:, file:) is refused: a Markdown renderer that does not filter
# link targets would otherwise run it (concepts/content.txt, Page).
SAFE_LINK_SCHEMES = frozenset({"http", "https", "mailto", "tel"})

COLLECTION_SLUG_MAX_LENGTH = 80
COLLECTION_LABEL_MAX_LENGTH = 40
COLLECTION_CARD_TITLE_MAX_LENGTH = 80
COLLECTION_PAGE_TITLE_MAX_LENGTH = 150
COLLECTION_TAGLINE_MAX_LENGTH = 200
COLLECTION_DESCRIPTION_MAX_LENGTH = 2000
COLLECTION_SEARCH_MAX_LENGTH = 100
# Hand-picked, so small; also bounds the curated-order CASE the listing builds.
COLLECTION_ITEMS_MAX = 200
# Uploaded header and card images, checked by inventory's validate_image_upload
# with its IMAGE_MAX_BYTES (JPEG, PNG or WEBP, decoded with Pillow, 5 MB).
COLLECTION_IMAGE_FIELDS = ("header_image", "card_image")
HEX_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"


class ErrorCode:
    PAGE_SLUG_TAKEN = "CONTENT_PAGE_SLUG_TAKEN"
    PAGE_BODY_UNSAFE = "CONTENT_PAGE_BODY_UNSAFE"
    COLLECTION_SLUG_TAKEN = "CONTENT_COLLECTION_SLUG_TAKEN"
    COLLECTION_WINDOW_INVALID = "CONTENT_COLLECTION_WINDOW_INVALID"
    COLLECTION_ITEM_DUPLICATE = "CONTENT_COLLECTION_ITEM_DUPLICATE"
    COLLECTION_ITEM_PRODUCT_INVALID = "CONTENT_COLLECTION_ITEM_PRODUCT_INVALID"
    COLLECTION_ITEMS_FULL = "CONTENT_COLLECTION_ITEMS_FULL"
    COLLECTION_ORDER_INVALID = "CONTENT_COLLECTION_ORDER_INVALID"
