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
# Uploaded header and card images, checked by core.media's validate_image_upload
# with its IMAGE_MAX_BYTES (JPEG, PNG or WEBP, decoded with Pillow, 5 MB).
COLLECTION_IMAGE_FIELDS = ("header_image", "card_image")
HEX_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"

FAQ_QUESTION_MAX_LENGTH = 300
FAQ_ANSWER_MAX_LENGTH = 10_000
FAQ_TOPIC_MAX_LENGTH = 60
FAQ_SEARCH_MAX_LENGTH = 100
# The storefront reads every published item in one call; the cap keeps it small.
FAQ_ITEMS_MAX = 200

BLOG_SLUG_MAX_LENGTH = 120
BLOG_TITLE_MAX_LENGTH = 200
BLOG_EXCERPT_MAX_LENGTH = 300
BLOG_BODY_MAX_LENGTH = 100_000
BLOG_AUTHOR_MAX_LENGTH = 100
BLOG_SEARCH_MAX_LENGTH = 100

HERO_QUOTE_MAX_LENGTH = 300
HERO_YOUTUBE_URL_MAX_LENGTH = 200
# The storefront reads every live slide in one call; the cap keeps it small.
HERO_SLIDES_MAX = 20
# A display-only figure: shown beside the product's real price, never charged.
HERO_DISPLAY_PRICE_MAX_DIGITS = 12
HERO_DISPLAY_PRICE_DECIMAL_PLACES = 2
# Home Browse sections: pinned categories, each showing its top products.
HOME_SECTION_HEADING_MAX_LENGTH = 80
# The storefront reads every section, with its products, in one call; each
# section costs one ranking query, so the cap bounds the request.
HOME_SECTIONS_MAX = 12
# Products shown per section (featured, then popular, then newest).
HOME_SECTION_PRODUCTS = 16
# YouTube hosts a slide's video URL may use (https only).
YOUTUBE_HOSTS = frozenset(
    {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtube-nocookie.com", "youtube-nocookie.com"}
)


class ErrorCode:
    PAGE_SLUG_TAKEN = "CONTENT_PAGE_SLUG_TAKEN"
    PAGE_BODY_UNSAFE = "CONTENT_PAGE_BODY_UNSAFE"
    COLLECTION_SLUG_TAKEN = "CONTENT_COLLECTION_SLUG_TAKEN"
    COLLECTION_WINDOW_INVALID = "CONTENT_COLLECTION_WINDOW_INVALID"
    COLLECTION_ITEM_DUPLICATE = "CONTENT_COLLECTION_ITEM_DUPLICATE"
    COLLECTION_ITEM_PRODUCT_INVALID = "CONTENT_COLLECTION_ITEM_PRODUCT_INVALID"
    COLLECTION_ITEMS_FULL = "CONTENT_COLLECTION_ITEMS_FULL"
    COLLECTION_ORDER_INVALID = "CONTENT_COLLECTION_ORDER_INVALID"
    FAQ_ANSWER_UNSAFE = "CONTENT_FAQ_ANSWER_UNSAFE"
    FAQ_FULL = "CONTENT_FAQ_FULL"
    BLOG_SLUG_TAKEN = "CONTENT_BLOG_SLUG_TAKEN"
    BLOG_BODY_UNSAFE = "CONTENT_BLOG_BODY_UNSAFE"
    HERO_PRODUCT_INVALID = "CONTENT_HERO_PRODUCT_INVALID"
    HERO_WINDOW_INVALID = "CONTENT_HERO_WINDOW_INVALID"
    HERO_FULL = "CONTENT_HERO_FULL"
    HOME_SECTION_CATEGORY_INVALID = "CONTENT_HOME_SECTION_CATEGORY_INVALID"
    HOME_SECTION_CATEGORY_TAKEN = "CONTENT_HOME_SECTION_CATEGORY_TAKEN"
    HOME_SECTIONS_FULL = "CONTENT_HOME_SECTIONS_FULL"
