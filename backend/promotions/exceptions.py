"""Domain exceptions for the promotions app."""


class PromotionsError(Exception):
    """A business-rule refusal, carrying a stable ``PROMOTIONS_*`` code."""

    def __init__(self, message: str, *, code: str, details: dict | None = None, http_status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}
        self.http_status = http_status
