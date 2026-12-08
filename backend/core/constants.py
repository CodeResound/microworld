"""Global constants shared across two or more apps (§2).

App-specific enums stay in their owning app's ``constants.py``. Only vocabulary
that genuinely belongs to more than one app lives here — §3 forbids duplicating
an enum across apps, and a shared enum owned by one app would invert the
dependency between apps.
"""


class ErrorCode:
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    # A request body the parser could not read (malformed JSON, broken multipart).
    MALFORMED_REQUEST = "MALFORMED_REQUEST"
    # A request body in a content type the endpoint does not accept.
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    # An Accept header no renderer can satisfy.
    NOT_ACCEPTABLE = "NOT_ACCEPTABLE"
    # A request Django refuses before any view runs (a Host not in
    # ALLOWED_HOSTS, a suspicious or oversized request).
    BAD_REQUEST = "BAD_REQUEST"
