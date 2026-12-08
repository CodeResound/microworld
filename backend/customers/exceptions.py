"""Domain exceptions for the customers app.

Services raise these; views translate them onto the standard error envelope
(§7) with the matching ``constants.ErrorCode``.
"""

from customers.constants import ErrorCode


class CustomersError(Exception):
    """Base class for customers domain errors."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class AuthError(CustomersError):
    """Credential, lockout, block, or refresh failures (401-shaped)."""


class RuleError(CustomersError):
    """A business rule refused the action (400-shaped)."""


class AccountLockedError(AuthError):
    """Too many failed attempts; the account is locked until ``locked_until`` (429)."""

    def __init__(self, locked_until: str) -> None:
        super().__init__("Too many failed attempts; try again later.", code=ErrorCode.ACCOUNT_LOCKED)
        self.locked_until = locked_until


class OtpRequiredError(AuthError):
    """The password was right; an emailed code must now confirm the login (401)."""

    def __init__(self, challenge_id: str, expires_at: str) -> None:
        super().__init__("A sign-in code was sent to your email.", code=ErrorCode.OTP_REQUIRED)
        self.challenge_id = challenge_id
        self.expires_at = expires_at


class DeletionBlockedError(RuleError):
    """The account cannot be deleted while orders are open or money is owed (409)."""

    def __init__(self, order_numbers: list[str]) -> None:
        super().__init__(
            "The account cannot be deleted while an order is open or money is owed either way.",
            code="CUSTOMERS_DELETION_BLOCKED",
        )
        self.order_numbers = order_numbers
