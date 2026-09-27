"""Enums, error codes, and claim/scope constants for the authenticate app."""

from datetime import timedelta

from django.db import models


class AuthorityType(models.TextChoices):
    """The two operational authorities.

    A ``staff`` tier existed until 2026-08-18 and was removed: the owner holds
    ``superadmin`` and everyone who works in the store holds ``admin``, each with
    their own login. Admin does everything except manage accounts, delete
    structural catalogue records, and trigger a database backup — see
    ``docs/SECURITY.md``. Nothing here grades a *person's* seniority; it grades
    what the account may reach.
    """

    SUPERADMIN = "superadmin", "Superadmin"
    ADMIN = "admin", "Admin"


class ProvisionedVia(models.TextChoices):
    BOOTSTRAP_COMMAND = "bootstrap_command", "Bootstrap Command"
    SUPERADMIN_CREATED = "superadmin_created", "Created by Superadmin"
    # Nothing writes ADMIN_CREATED since the staff tier was removed (an admin
    # manages no one). Retained so historical rows stay decodable.
    ADMIN_CREATED = "admin_created", "Created by Admin"


class SessionRevocationReason(models.TextChoices):
    LOGOUT = "logout", "Logout"
    PASSWORD_CHANGE = "password_change", "Password Change"
    REPLACED_SAME_DEVICE = "replaced_same_device", "Replaced (same device re-login)"
    ROTATED = "rotated", "Rotated (normal refresh rotation)"
    ROTATED_REUSE = "rotated_reuse", "Rotated token reuse detected"
    DEVICE_LIMIT = "device_limit", "Device limit enforcement"
    BLOCKED = "blocked", "Account blocked"
    ADMIN_REVOKED = "admin_revoked", "Revoked by administrator"
    MFA_CHANGE = "mfa_change", "MFA changed (enabled/disabled/reset)"


class AuthEventType(models.TextChoices):
    SUPERADMIN_BOOTSTRAP = "superadmin_bootstrap", "Superadmin Bootstrap"
    LOGIN_SUCCESS = "login_success", "Login Success"
    LOGIN_FAILURE = "login_failure", "Login Failure"
    FORCED_PASSWORD_CHANGE = "forced_password_change", "Forced Password Change"
    PASSWORD_CHANGE = "password_change", "Password Change"
    LOGOUT = "logout", "Logout"
    SESSION_REFRESHED = "session_refreshed", "Session Refreshed"
    SESSION_REVOKED = "session_revoked", "Session Revoked"
    ACCOUNT_CREATED = "account_created", "Account Created"
    ACCOUNT_UPDATED = "account_updated", "Account Updated"
    ACCOUNT_BLOCKED = "account_blocked", "Account Blocked"
    ACCOUNT_RESTORED = "account_restored", "Account Restored"
    ADMIN_PASSWORD_RESET = "admin_password_reset", "Administrative Password Reset"
    MFA_ENABLED = "mfa_enabled", "MFA Enabled"
    MFA_DISABLED = "mfa_disabled", "MFA Disabled"
    MFA_VERIFICATION_FAILURE = "mfa_verification_failure", "MFA Verification Failure"
    MFA_RESET = "mfa_reset", "MFA Reset (recovery)"
    # Email recovery, verification and backup codes (ROADMAP.md §17, Phase 2).
    PASSWORD_RESET_REQUESTED = "password_reset_requested", "Password Reset Requested"
    PASSWORD_RESET = "password_reset", "Password Reset (email link)"
    EMAIL_CHANGE_REQUESTED = "email_change_requested", "Email Change Requested"
    EMAIL_VERIFIED = "email_verified", "Email Verified"
    EMAIL_CHANGE_REVERTED = "email_change_reverted", "Email Change Reverted"
    BACKUP_CODES_ISSUED = "backup_codes_issued", "Backup Codes Issued"
    BACKUP_CODE_USED = "backup_code_used", "Backup Code Used"
    MFA_LOCKED = "mfa_locked", "Second Factor Locked"


class TokenPurpose(models.TextChoices):
    """What an emailed one-time link is for. Only its hash is ever stored."""

    PASSWORD_RESET = "password_reset", "Password Reset"
    EMAIL_VERIFY = "email_verify", "Email Verification"
    # "This wasn't me" from the previous address. Survives credential events on
    # purpose: an attacker who changed the email and then reset the password
    # must not be able to kill the owner's way back.
    EMAIL_REVERT = "email_revert", "Email Change Revert"


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the authenticate app (§7)."""

    CREDENTIALS_INVALID = "AUTH_CREDENTIALS_INVALID"
    DEVICE_LIMIT_REACHED = "AUTH_DEVICE_LIMIT_REACHED"
    REFRESH_INVALID = "AUTH_REFRESH_INVALID"
    REFRESH_REUSED = "AUTH_REFRESH_REUSED"
    PASSWORD_INCORRECT = "AUTH_PASSWORD_INCORRECT"
    PASSWORD_WEAK = "AUTH_PASSWORD_WEAK"
    MFA_REQUIRED = "AUTH_MFA_REQUIRED"
    MFA_INVALID = "AUTH_MFA_INVALID"
    MFA_ALREADY_ENROLLED = "AUTH_MFA_ALREADY_ENROLLED"
    MFA_NOT_ENROLLED = "AUTH_MFA_NOT_ENROLLED"
    MFA_MANDATORY = "AUTH_MFA_MANDATORY"
    USER_NOT_FOUND = "AUTH_USER_NOT_FOUND"
    USERNAME_TAKEN = "AUTH_USERNAME_TAKEN"
    INVALID_AUTHORITY = "AUTH_INVALID_AUTHORITY"
    SESSION_NOT_FOUND = "AUTH_SESSION_NOT_FOUND"
    TOKEN_INVALID = "AUTH_TOKEN_INVALID"
    EMAIL_TAKEN = "AUTH_EMAIL_TAKEN"
    EMAIL_NOTHING_TO_VERIFY = "AUTH_EMAIL_NOTHING_TO_VERIFY"
    MFA_LOCKED = "AUTH_MFA_LOCKED"
    # The two server-side credential gates (403), raised by the authenticator.
    PASSWORD_CHANGE_REQUIRED = "AUTH_PASSWORD_CHANGE_REQUIRED"
    MFA_ENROLLMENT_REQUIRED = "AUTH_MFA_ENROLLMENT_REQUIRED"


class CredentialSetupStep(models.TextChoices):
    """A step a signed-in account must finish before the staff API opens to it.

    Enforced by ``SessionBoundJWTAuthentication`` on every request, in this
    order: a temporary password is replaced first, then a superadmin with no
    confirmed authenticator enrols one. A view that must stay reachable during a
    step names it in ``allowed_during_credential_setup`` (see ``views.py``).
    """

    PASSWORD_CHANGE = "password_change", "Password change"
    MFA_ENROLLMENT = "mfa_enrollment", "Authenticator enrolment"


# Every step; for the views a user needs whichever step they are on (me, logout, password change).
ALL_CREDENTIAL_SETUP_STEPS = frozenset(CredentialSetupStep.values)


# Access-token claim keys (added on top of SimpleJWT's standard claims).
CLAIM_SESSION_ID = "sid"
CLAIM_AUTHORITY_TYPE = "authority_type"
CLAIM_MUST_CHANGE_PASSWORD = "must_change_password"

# DRF throttle scopes (rates live in settings DEFAULT_THROTTLE_RATES).
THROTTLE_SCOPE_LOGIN_IP = "auth_login_ip"
THROTTLE_SCOPE_LOGIN_USER = "auth_login_user"
THROTTLE_SCOPE_REFRESH = "auth_refresh"
THROTTLE_SCOPE_RESET_IP = "auth_password_reset_ip"
THROTTLE_SCOPE_RESET_IDENTIFIER = "auth_password_reset_identifier"
THROTTLE_SCOPE_TOKEN_CONFIRM = "auth_token_confirm"
THROTTLE_SCOPE_EMAIL_RESEND = "auth_email_resend"
THROTTLE_SCOPE_PASSWORD_CHECK = "auth_password_check"

# Length of the opaque refresh token in URL-safe bytes before encoding.
REFRESH_TOKEN_BYTES = 48

# Emailed links: 32 random bytes, stored as SHA-256 only.
EMAIL_TOKEN_BYTES = 32
PASSWORD_RESET_TTL = timedelta(minutes=30)
EMAIL_VERIFY_TTL = timedelta(hours=24)
EMAIL_REVERT_TTL = timedelta(days=7)

# Backup codes: ten per set, 10 base32 characters each (50 bits), shown once.
BACKUP_CODE_COUNT = 10
BACKUP_CODE_LENGTH = 10
BACKUP_CODE_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"

# Second factor (authenticator and backup codes share it): this many wrong
# attempts within the window lock the second-factor step for the lock period.
MFA_FAILURE_LIMIT = 5
MFA_FAILURE_WINDOW = timedelta(minutes=15)
MFA_LOCK_PERIOD = timedelta(minutes=15)

# notifications purposes this app registers (security mail, minted at send time)
# and the recovery-request kind it resolves.
MAIL_PASSWORD_RESET = "staff.password_reset"
MAIL_EMAIL_VERIFY = "staff.email_verify"
MAIL_EMAIL_CHANGE_NOTICE = "staff.email_change_notice"
MAIL_NOTICE = "staff.notice"
RECOVERY_PASSWORD_RESET = "staff.password_reset"
# Security mail that carries a live link and must die with a credential event.
MAIL_LINK_PURPOSES = (MAIL_PASSWORD_RESET, MAIL_EMAIL_VERIFY)


class NoticeKind(models.TextChoices):
    """Security notices sent to a staff user's verified address."""

    PASSWORD_CHANGED = "password_changed", "Password changed"
    MFA_ENABLED = "mfa_enabled", "Authenticator enabled"
    MFA_DISABLED = "mfa_disabled", "Authenticator removed"
    BACKUP_CODE_USED = "backup_code_used", "Backup code used"
    BACKUP_CODES_REGENERATED = "backup_codes_regenerated", "Backup codes regenerated"
    ACCOUNT_BLOCKED = "account_blocked", "Account blocked"
