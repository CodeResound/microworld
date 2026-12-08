"""Domain exceptions for the notifications app."""

from __future__ import annotations


class NotificationsError(Exception):
    """A domain rule refused the request; carries a stable error code."""

    def __init__(self, message: str, *, code: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class DeliveryError(Exception):
    """The transport could not deliver a message.

    ``retryable`` separates a relay that is down or busy (try again later) from
    a message the relay refused outright (a bad recipient; retrying cannot help).
    ``detail`` is safe to store: an exception class and SMTP code, never a body.
    """

    def __init__(self, detail: str, *, retryable: bool) -> None:
        super().__init__(detail)
        self.detail = detail[:255]
        self.retryable = retryable


class UndeliverableAddressError(ValueError):
    """``queue_email`` was given an address that is not a valid email address.

    A ``ValueError`` so existing callers that catch ``ValueError`` are unchanged;
    the announcement fan-out catches this narrower type to skip one recipient
    without also swallowing unrelated errors.
    """
