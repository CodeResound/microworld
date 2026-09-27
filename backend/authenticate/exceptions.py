"""Domain exceptions for the authenticate app.

All but one are plain domain exceptions that views translate into the standard
envelope. ``CredentialSetupRequired`` is the exception: it is raised by the
authenticator, before any view runs, so it is a DRF ``PermissionDenied`` that
carries its own ``error_code`` for ``core.exceptions.global_exception_handler``.
"""

from rest_framework.exceptions import PermissionDenied

from authenticate.constants import CredentialSetupStep, ErrorCode


class ImmutabilityError(Exception):
    """Raised when code attempts to delete or mutate an append-only record.

    ``AuthEvent`` is an append-only audit log; its QuerySet and instance
    ``delete()`` raise this. ``core/management/commands/reset_dev_data.py``
    detects the blocked bulk ``delete()`` and preserves such tables.
    """


class InvalidCredentialsError(Exception):
    """Raised when username/password authentication fails or the account is locked/blocked.

    Deliberately uniform across wrong-password, unknown-user, blocked, and locked
    so no enumeration or lockout signal leaks to the caller.
    """


class PasswordIncorrectError(Exception):
    """Raised when the current password supplied to a password change is wrong."""


class MfaRequiredError(Exception):
    """Raised when a correct password is given but a required TOTP code is missing."""


class MfaInvalidError(Exception):
    """Raised when a supplied TOTP code is wrong or expired."""


class MfaAlreadyEnrolledError(Exception):
    """Raised when enrolling MFA on an account that already has confirmed MFA."""


class MfaNotEnrolledError(Exception):
    """Raised when confirming/disabling MFA that was never enrolled."""


class MfaMandatoryError(Exception):
    """Raised when a superadmin attempts to disable mandatory MFA."""


class NotManageableError(Exception):
    """Raised when a target account does not exist or is outside the actor's authority.

    Deliberately conflates "not found" and "not manageable" so an actor cannot
    enumerate accounts they have no authority over.
    """


class HierarchyViolationError(Exception):
    """Raised when an actor acts on a peer/superior, or on themselves where disallowed."""


class InvalidAuthorityError(Exception):
    """Raised when creating an account with an authority the actor may not create."""


class UsernameTakenError(Exception):
    """Raised when creating an account with an already-used username."""


class SessionNotFoundError(Exception):
    """Raised when a referenced session does not exist or is not in scope."""


class DeviceLimitError(Exception):
    """Raised when a login would exceed the per-user active-device cap."""


class InvalidRefreshTokenError(Exception):
    """Raised when a presented refresh credential is unknown, expired, or revoked."""


class RefreshTokenReuseError(Exception):
    """Raised when a retired (already-rotated) refresh token is presented.

    Signals that the whole session family should be revoked.
    """


class TokenInvalidError(Exception):
    """Raised when an emailed link is unknown, used, expired, or no longer matches the account."""


class EmailTakenError(Exception):
    """Raised when an email address already belongs to another staff account."""


class NothingToVerifyError(Exception):
    """Raised when a verification resend is asked for with no unverified address on the account."""


class MfaLockedError(Exception):
    """Raised while the second-factor step is locked after too many wrong codes."""


_SETUP_REFUSALS: dict[str, tuple[str, str]] = {
    CredentialSetupStep.PASSWORD_CHANGE: (
        ErrorCode.PASSWORD_CHANGE_REQUIRED,
        "Change your temporary password before using the rest of the system.",
    ),
    CredentialSetupStep.MFA_ENROLLMENT: (
        ErrorCode.MFA_ENROLLMENT_REQUIRED,
        "Set up an authenticator app before using the rest of the system.",
    ),
}


class CredentialSetupRequired(PermissionDenied):
    """403: the session is valid, but the account has a setup step to finish first.

    ``step`` is a ``CredentialSetupStep``; ``error_code`` is the matching
    ``AUTH_PASSWORD_CHANGE_REQUIRED`` / ``AUTH_MFA_ENROLLMENT_REQUIRED``.
    """

    def __init__(self, step: str) -> None:
        self.step = step
        self.error_code, message = _SETUP_REFUSALS[step]
        super().__init__(detail=message)
