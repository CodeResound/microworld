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


class ErrorCode:
    PAGE_SLUG_TAKEN = "CONTENT_PAGE_SLUG_TAKEN"
    PAGE_BODY_UNSAFE = "CONTENT_PAGE_BODY_UNSAFE"
