"""Domain exceptions for the customers app.

Services raise these; views translate them onto the standard error envelope
(§7) with the matching ``constants.ErrorCode``.
"""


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
