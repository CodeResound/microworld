"""Core Policy Engine endpoint declarations for the authenticate app (§35).

Run ``python manage.py sync_policy_registry`` after editing this file, then
``python manage.py validate_policy_engine``.
"""

from typing import Any

_BASE: dict[str, Any] = {
    "app_key": "authenticate",
    "app_display_name": "Authenticate",
    "version": "1.0.0",
    "is_internal": False,
    "category_key": "authentication",
    "category_display_name": "Authentication",
}


def _dep(target_key: str, reason: str) -> dict[str, Any]:
    return {
        "target_permission_key": target_key,
        "direction": "forward",
        "dependency_type": "requires",
        "enforcement_mode": "strict",
        "reason": reason,
    }


_REQUIRES_LOGIN = [
    _dep("authenticate.session.login", "A session must be established by login before this endpoint is usable.")
]

# Account & session management endpoints use their own UI categories.
_ACCOUNT: dict[str, Any] = {
    "app_key": "authenticate",
    "app_display_name": "Authenticate",
    "version": "1.0.0",
    "is_internal": False,
    "category_key": "account_management",
    "category_display_name": "Account Management",
    "model_key": "user",
    "model_display_name": "User",
}
_SESSION_MGMT: dict[str, Any] = {
    "app_key": "authenticate",
    "app_display_name": "Authenticate",
    "version": "1.0.0",
    "is_internal": False,
    "category_key": "session_management",
    "category_display_name": "Session Management",
    "model_key": "session",
    "model_display_name": "Auth Session",
}

POLICY_ENDPOINTS: list[dict[str, Any]] = [
    # 1. Login — public entry point; establishes a device-bound session. Root dep.
    {
        **_BASE,
        "endpoint_key": "session-login",
        "permission_key": "authenticate.session.login",
        "model_key": "session",
        "model_display_name": "Auth Session",
        "operation_type": "custom",
        "display_name": "Login",
        "description": "Authenticate with username + password (+ device_id) and open a revocable session.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/login/",
        "view_import_path": "authenticate.views.LoginView",
        "risk_level": "high",
        "is_dependency_root": True,
        "dependencies": [],
        "change_summary": "Initial registration of the login endpoint.",
        "change_reason": "authenticate app Phase 1 foundation.",
    },
    # 2. Refresh — rotate the session; requires an existing session (login).
    {
        **_BASE,
        "endpoint_key": "session-refresh",
        "permission_key": "authenticate.session.refresh",
        "model_key": "session",
        "model_display_name": "Auth Session",
        "operation_type": "custom",
        "display_name": "Refresh Session",
        "description": "Rotate the refresh session, issuing a new access + refresh credential.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/refresh/",
        "view_import_path": "authenticate.views.RefreshView",
        "risk_level": "medium",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the refresh endpoint.",
        "change_reason": "authenticate app Phase 1 foundation.",
    },
    # 3. Logout — revoke the current session.
    {
        **_BASE,
        "endpoint_key": "session-logout",
        "permission_key": "authenticate.session.logout",
        "model_key": "session",
        "model_display_name": "Auth Session",
        "operation_type": "custom",
        "display_name": "Logout",
        "description": "Revoke the caller's current session (logout of this device).",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/logout/",
        "view_import_path": "authenticate.views.LogoutView",
        "risk_level": "low",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the logout endpoint.",
        "change_reason": "authenticate app Phase 1 foundation.",
    },
    # 4. Current user — read the authenticated user.
    {
        **_BASE,
        "endpoint_key": "user-me",
        "permission_key": "authenticate.user.me",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "read",
        "display_name": "Current User",
        "description": "Return the currently authenticated user and forced-password-change state.",
        "http_method": "GET",
        "route_pattern": "/api/v1/auth/me/",
        "view_import_path": "authenticate.views.CurrentUserView",
        "risk_level": "low",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the current-user endpoint.",
        "change_reason": "authenticate app Phase 1 foundation.",
    },
    # 4b. Edit own profile — the four profile fields; email needs the current password.
    {
        **_BASE,
        "endpoint_key": "user-update-self",
        "permission_key": "authenticate.user.update_self",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "update",
        "display_name": "Edit Own Profile",
        "description": (
            "Change the caller's own display name, full name, email, or phone. "
            "Changing email requires the current password."
        ),
        "http_method": "PATCH",
        "route_pattern": "/api/v1/auth/me/",
        "view_import_path": "authenticate.views.CurrentUserView",
        "risk_level": "medium",
        "dependencies": [_dep("authenticate.user.me", "Editing your profile presupposes reading it.")],
        "change_summary": "Initial registration of the self-profile-edit endpoint.",
        "change_reason": (
            "Admin-portal request 1.2 (ROADMAP.md §16): nobody manages a superadmin and an admin manages "
            "no one, so neither could change their own details. Additive; no compatibility impact."
        ),
    },
    # 5. Change own password — clears must_change_password; revokes all sessions.
    {
        **_BASE,
        "endpoint_key": "user-change-password",
        "permission_key": "authenticate.user.change_password",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "custom",
        "display_name": "Change Password",
        "description": "Change the caller's own password after confirming the current one.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/password/change/",
        "view_import_path": "authenticate.views.PasswordChangeView",
        "risk_level": "high",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the change-password endpoint.",
        "change_reason": "authenticate app Phase 1 foundation.",
    },
    # 6. MFA enroll — begin TOTP enrollment.
    {
        **_BASE,
        "endpoint_key": "mfa-enroll",
        "permission_key": "authenticate.mfa.enroll",
        "model_key": "mfa",
        "model_display_name": "MFA Device",
        "operation_type": "custom",
        "display_name": "Begin MFA Enrollment",
        "description": "Create a pending TOTP device and return its secret + otpauth URL.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/mfa/enroll/",
        "view_import_path": "authenticate.views.MfaEnrollView",
        "risk_level": "medium",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the MFA enroll endpoint.",
        "change_reason": "authenticate app Phase 2 (MFA).",
    },
    # 7. MFA verify — confirm/activate TOTP.
    {
        **_BASE,
        "endpoint_key": "mfa-verify",
        "permission_key": "authenticate.mfa.verify",
        "model_key": "mfa",
        "model_display_name": "MFA Device",
        "operation_type": "custom",
        "display_name": "Confirm MFA Enrollment",
        "description": "Confirm a pending TOTP enrollment with a current code, activating MFA.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/mfa/verify/",
        "view_import_path": "authenticate.views.MfaVerifyView",
        "risk_level": "medium",
        "dependencies": [
            {
                "target_permission_key": "authenticate.mfa.enroll",
                "direction": "forward",
                "dependency_type": "requires",
                "enforcement_mode": "strict",
                "reason": "Enrollment must be started before it can be confirmed.",
            }
        ],
        "change_summary": "Initial registration of the MFA verify endpoint.",
        "change_reason": "authenticate app Phase 2 (MFA).",
    },
    # 8. MFA disable — turn off own MFA (not superadmin).
    {
        **_BASE,
        "endpoint_key": "mfa-disable",
        "permission_key": "authenticate.mfa.disable",
        "model_key": "mfa",
        "model_display_name": "MFA Device",
        "operation_type": "custom",
        "display_name": "Disable MFA",
        "description": "Disable the caller's own MFA after confirming password + a current code.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/mfa/disable/",
        "view_import_path": "authenticate.views.MfaDisableView",
        "risk_level": "high",
        "dependencies": [
            {
                "target_permission_key": "authenticate.mfa.verify",
                "direction": "forward",
                "dependency_type": "requires",
                "enforcement_mode": "strict",
                "reason": "MFA must be enabled (enrolled and confirmed) before it can be disabled.",
            }
        ],
        "change_summary": "Initial registration of the MFA disable endpoint.",
        "change_reason": "authenticate app Phase 2 (MFA).",
    },
    # --- Phase 3: account management ---------------------------------------
    # 9. List accounts within the actor's managed tier.
    {
        **_ACCOUNT,
        "endpoint_key": "user-list",
        "permission_key": "authenticate.user.list",
        "operation_type": "list",
        "display_name": "List Accounts",
        "description": "List accounts within the caller's managed authority tier.",
        "http_method": "GET",
        "route_pattern": "/api/v1/auth/users/",
        "view_import_path": "authenticate.views.AccountListCreateView",
        "risk_level": "low",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the account list endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 10. Create a subordinate account.
    {
        **_ACCOUNT,
        "endpoint_key": "user-create",
        "permission_key": "authenticate.user.create",
        "operation_type": "create",
        "display_name": "Create Account",
        "description": "Create a subordinate account (superadmin→admin, admin→lead manager).",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/users/",
        "view_import_path": "authenticate.views.AccountListCreateView",
        "risk_level": "high",
        "dependencies": [_dep("authenticate.user.list", "Managing accounts requires the ability to list them.")],
        "change_summary": "Initial registration of the account create endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 11. Read a managed account.
    {
        **_ACCOUNT,
        "endpoint_key": "user-read",
        "permission_key": "authenticate.user.read",
        "operation_type": "read",
        "display_name": "View Account",
        "description": "Retrieve a single managed account.",
        "http_method": "GET",
        "route_pattern": "/api/v1/auth/users/<user_id>/",
        "view_import_path": "authenticate.views.AccountDetailView",
        "risk_level": "low",
        "dependencies": [_dep("authenticate.user.list", "Reading an account requires list access to its tier.")],
        "change_summary": "Initial registration of the account read endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 12. Update a managed account's profile.
    {
        **_ACCOUNT,
        "endpoint_key": "user-update",
        "permission_key": "authenticate.user.update",
        "operation_type": "update",
        "display_name": "Edit Account",
        "description": "Edit permitted profile fields of a managed account.",
        "http_method": "PATCH",
        "route_pattern": "/api/v1/auth/users/<user_id>/",
        "view_import_path": "authenticate.views.AccountDetailView",
        "risk_level": "medium",
        "dependencies": [_dep("authenticate.user.read", "Editing requires read access to the account.")],
        "change_summary": "Initial registration of the account update endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 13. Block a managed account.
    {
        **_ACCOUNT,
        "endpoint_key": "user-block",
        "permission_key": "authenticate.user.block",
        "operation_type": "custom",
        "display_name": "Block Account",
        "description": "Deactivate a managed account and revoke its sessions.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/users/<user_id>/block/",
        "view_import_path": "authenticate.views.AccountBlockView",
        "risk_level": "high",
        "dependencies": [_dep("authenticate.user.read", "Blocking requires read access to the account.")],
        "change_summary": "Initial registration of the account block endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 14. Restore a blocked account.
    {
        **_ACCOUNT,
        "endpoint_key": "user-restore",
        "permission_key": "authenticate.user.restore",
        "operation_type": "custom",
        "display_name": "Restore Account",
        "description": "Reactivate a blocked managed account.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/users/<user_id>/restore/",
        "view_import_path": "authenticate.views.AccountRestoreView",
        "risk_level": "medium",
        "dependencies": [_dep("authenticate.user.read", "Restoring requires read access to the account.")],
        "change_summary": "Initial registration of the account restore endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 15. Administratively reset a managed account's password.
    {
        **_ACCOUNT,
        "endpoint_key": "user-reset-password",
        "permission_key": "authenticate.user.reset_password",
        "operation_type": "custom",
        "display_name": "Reset Account Password",
        "description": "Set a temporary password on a managed account and revoke its sessions.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/users/<user_id>/reset-password/",
        "view_import_path": "authenticate.views.AccountResetPasswordView",
        "risk_level": "high",
        "dependencies": [_dep("authenticate.user.read", "Resetting a password requires read access to the account.")],
        "change_summary": "Initial registration of the account password-reset endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 16. Administratively reset a managed account's MFA.
    {
        **_ACCOUNT,
        "endpoint_key": "user-reset-mfa",
        "permission_key": "authenticate.user.reset_mfa",
        "operation_type": "custom",
        "display_name": "Reset Account MFA",
        "description": "Remove a managed account's MFA device and revoke its sessions.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/users/<user_id>/reset-mfa/",
        "view_import_path": "authenticate.views.AccountResetMfaView",
        "risk_level": "high",
        "dependencies": [_dep("authenticate.user.read", "Resetting MFA requires read access to the account.")],
        "change_summary": "Initial registration of the account MFA-reset endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 17. List a managed account's sessions.
    {
        **_ACCOUNT,
        "endpoint_key": "user-session-list",
        "permission_key": "authenticate.user.list_sessions",
        "operation_type": "list",
        "display_name": "List Account Sessions",
        "description": "List a managed account's active sessions.",
        "http_method": "GET",
        "route_pattern": "/api/v1/auth/users/<user_id>/sessions/",
        "view_import_path": "authenticate.views.AccountSessionListView",
        "risk_level": "low",
        "dependencies": [_dep("authenticate.user.read", "Viewing sessions requires read access to the account.")],
        "change_summary": "Initial registration of the account session-list endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 18. Revoke a managed account's sessions.
    {
        **_ACCOUNT,
        "endpoint_key": "user-session-revoke",
        "permission_key": "authenticate.user.revoke_sessions",
        "operation_type": "custom",
        "display_name": "Revoke Account Sessions",
        "description": "Revoke one or all active sessions of a managed account.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/users/<user_id>/sessions/revoke/",
        "view_import_path": "authenticate.views.AccountSessionRevokeView",
        "risk_level": "high",
        "dependencies": [
            _dep("authenticate.user.list_sessions", "Revoking requires the ability to list the account's sessions.")
        ],
        "change_summary": "Initial registration of the account session-revoke endpoint.",
        "change_reason": "authenticate app Phase 3 (account management).",
    },
    # 19. Review a managed account's authentication activity.
    {
        **_ACCOUNT,
        "endpoint_key": "user-events",
        "permission_key": "authenticate.user.list_events",
        "operation_type": "list",
        "display_name": "Review Account Auth Activity",
        "description": "List authentication audit events for a managed account.",
        "http_method": "GET",
        "route_pattern": "/api/v1/auth/users/<user_id>/events/",
        "view_import_path": "authenticate.views.AccountEventsView",
        "risk_level": "low",
        "dependencies": [_dep("authenticate.user.read", "Reviewing activity requires read access to the account.")],
        "change_summary": "Initial registration of the account auth-activity endpoint.",
        "change_reason": "authenticate app Phase 3 (account management + folded audit review).",
    },
    # --- Phase 3: own session management -----------------------------------
    # 20. List own sessions.
    {
        **_SESSION_MGMT,
        "endpoint_key": "session-list",
        "permission_key": "authenticate.session.list",
        "operation_type": "list",
        "display_name": "List Own Sessions",
        "description": "List the caller's own active sessions.",
        "http_method": "GET",
        "route_pattern": "/api/v1/auth/sessions/",
        "view_import_path": "authenticate.views.OwnSessionListView",
        "risk_level": "low",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the own-session list endpoint.",
        "change_reason": "authenticate app Phase 3 (session management).",
    },
    # 21. Revoke own sessions.
    {
        **_SESSION_MGMT,
        "endpoint_key": "session-revoke",
        "permission_key": "authenticate.session.revoke",
        "operation_type": "custom",
        "display_name": "Revoke Own Sessions",
        "description": "Revoke one, all-but-current, or all of the caller's own sessions.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/sessions/revoke/",
        "view_import_path": "authenticate.views.OwnSessionRevokeView",
        "risk_level": "medium",
        "dependencies": [
            _dep("authenticate.session.list", "Revoking own sessions requires the ability to list them.")
        ],
        "change_summary": "Initial registration of the own-session revoke endpoint.",
        "change_reason": "authenticate app Phase 3 (session management).",
    },
]


# Account management belongs to the superadmin alone: an admin manages no one
# since the staff tier was removed on 2026-08-18. Each view enforces this with
# `core.permissions.require_superadmin`, and
# `core/policy_engine/tests/test_superadmin_enforcement.py` holds the declaration
# and the enforcement together. Version 1.1.0 marks the one behavior change: an
# admin now gets 403 on `users/<id>/*`, where it used to get 404.
_SUPERADMIN_ONLY_KEYS = frozenset(
    {
        "authenticate.user.list",
        "authenticate.user.create",
        "authenticate.user.read",
        "authenticate.user.update",
        "authenticate.user.block",
        "authenticate.user.restore",
        "authenticate.user.reset_password",
        "authenticate.user.reset_mfa",
        "authenticate.user.list_sessions",
        "authenticate.user.revoke_sessions",
        "authenticate.user.list_events",
    }
)
for _entry in POLICY_ENDPOINTS:
    if _entry["permission_key"] in _SUPERADMIN_ONLY_KEYS:
        _entry.update(
            requires_superadmin=True,
            version="1.1.0",
            change_summary=(
                "Declared requires_superadmin; an admin is now refused with 403 PERMISSION_DENIED "
                "before any lookup (previously 404 AUTH_USER_NOT_FOUND on users/<id>/*)."
            ),
            change_reason=(
                "Admin-portal requests 1.3 and 1.7 (ROADMAP.md §16): the registry said these endpoints "
                "were open to admins while the views refused them, and the error an admin got depended "
                "on the route. The owner approved a uniform 403 (§28 item 5). The error code changes "
                "for admins only; superadmin behavior is unchanged."
            ),
        )


# --- Email recovery, verification and backup codes (ROADMAP.md §17, Phase 2) ---
_P2_REASON = (
    "Email and recovery track Phase 2 (ROADMAP.md §17; concepts/authenticate.txt, revision "
    "2026-09-26): self-service reset by email for MFA-enrolled staff, verified unique staff email, "
    "and ten single-use backup codes. Owner-approved (§28 items 4 and 9)."
)
_RECOVERY: dict[str, Any] = {**_BASE, "category_key": "account_recovery", "category_display_name": "Account Recovery"}

POLICY_ENDPOINTS += [
    {
        **_RECOVERY,
        "endpoint_key": "password-reset-request",
        "permission_key": "authenticate.password.reset_request",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "custom",
        "display_name": "Request Password Reset",
        "description": (
            "PUBLIC. Ask for a reset link by username or email. Always 202; a link is emailed only to an "
            "active account with a verified email and a confirmed authenticator."
        ),
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/password/reset/",
        "view_import_path": "authenticate.views.PasswordResetRequestView",
        "risk_level": "medium",
        "is_dependency_root": True,
        "dependencies": [],
        "change_summary": "Initial registration of the password-reset request endpoint.",
        "change_reason": _P2_REASON,
    },
    {
        **_RECOVERY,
        "endpoint_key": "password-reset-confirm",
        "permission_key": "authenticate.password.reset_confirm",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "custom",
        "display_name": "Confirm Password Reset",
        "description": (
            "PUBLIC. Set a new password from an emailed link. Revokes every session and every other link; "
            "the next sign-in still needs the authenticator or a backup code."
        ),
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/password/reset/confirm/",
        "view_import_path": "authenticate.views.PasswordResetConfirmView",
        "risk_level": "high",
        "dependencies": [
            _dep("authenticate.password.reset_request", "A reset link exists only after a reset request.")
        ],
        "change_summary": "Initial registration of the password-reset confirm endpoint.",
        "change_reason": _P2_REASON,
    },
    {
        **_RECOVERY,
        "endpoint_key": "email-verify",
        "permission_key": "authenticate.email.verify",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "custom",
        "display_name": "Verify Email",
        "description": "PUBLIC. Confirm a staff email address from its emailed link; a pending address becomes current.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/email/verify/",
        "view_import_path": "authenticate.views.EmailVerifyView",
        "risk_level": "medium",
        "is_dependency_root": True,
        "dependencies": [],
        "change_summary": "Initial registration of the email verification endpoint.",
        "change_reason": _P2_REASON,
    },
    {
        **_RECOVERY,
        "endpoint_key": "email-revert",
        "permission_key": "authenticate.email.revert",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "custom",
        "display_name": "Revert Email Change",
        "description": (
            "PUBLIC. 'This wasn't me' from the previous address: restores it and blocks the account "
            "until the Superadmin reviews it."
        ),
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/email/revert/",
        "view_import_path": "authenticate.views.EmailRevertView",
        "risk_level": "high",
        "is_dependency_root": True,
        "dependencies": [],
        "change_summary": "Initial registration of the email-change revert endpoint.",
        "change_reason": _P2_REASON,
    },
    {
        **_RECOVERY,
        "endpoint_key": "email-verify-resend",
        "permission_key": "authenticate.email.resend_verification",
        "model_key": "user",
        "model_display_name": "User",
        "operation_type": "custom",
        "display_name": "Resend Email Verification",
        "description": "Send another verification link to the caller's pending or unverified address.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/me/email/verify/resend/",
        "view_import_path": "authenticate.views.EmailVerifyResendView",
        "risk_level": "low",
        "dependencies": _REQUIRES_LOGIN,
        "change_summary": "Initial registration of the verification resend endpoint.",
        "change_reason": _P2_REASON,
    },
    {
        **_BASE,
        "endpoint_key": "mfa-backup-codes-status",
        "permission_key": "authenticate.mfa.backup_codes_status",
        "model_key": "mfa",
        "model_display_name": "MFA Device",
        "operation_type": "read",
        "display_name": "Backup Codes Remaining",
        "description": "How many unused backup codes the caller has. Never the codes themselves.",
        "http_method": "GET",
        "route_pattern": "/api/v1/auth/mfa/backup-codes/",
        "view_import_path": "authenticate.views.BackupCodesView",
        "risk_level": "low",
        "dependencies": [_dep("authenticate.mfa.verify", "Backup codes exist only once MFA is enabled.")],
        "change_summary": "Initial registration of the backup-codes status endpoint.",
        "change_reason": _P2_REASON,
    },
    {
        **_BASE,
        "endpoint_key": "mfa-backup-codes-regenerate",
        "permission_key": "authenticate.mfa.backup_codes_regenerate",
        "model_key": "mfa",
        "model_display_name": "MFA Device",
        "operation_type": "custom",
        "display_name": "Regenerate Backup Codes",
        "description": "Replace the caller's backup codes after the password and a live authenticator code.",
        "http_method": "POST",
        "route_pattern": "/api/v1/auth/mfa/backup-codes/",
        "view_import_path": "authenticate.views.BackupCodesView",
        "risk_level": "high",
        "dependencies": [
            _dep("authenticate.mfa.backup_codes_status", "Regenerating presupposes seeing the current set's state.")
        ],
        "change_summary": "Initial registration of the backup-codes regenerate endpoint.",
        "change_reason": _P2_REASON,
    },
]

# Existing endpoints whose behavior or response changed in Phase 2.
_P2_REVISIONS: dict[str, tuple[str, str]] = {
    "authenticate.session.login": (
        "1.1.0",
        "Accepts backup_code in place of otp_code; a shared second-factor limit answers AUTH_MFA_LOCKED "
        "(429) after five wrong codes in 15 minutes; the user object gains email_verified and pending_email.",
    ),
    "authenticate.user.me": ("1.1.0", "Adds email_verified and pending_email to the current user. Additive."),
    "authenticate.user.update_self": (
        "1.1.0",
        "A new email is held as pending_email until verified (it no longer replaces email at once); "
        "AUTH_EMAIL_TAKEN (409) when another account has it.",
    ),
    "authenticate.mfa.verify": ("1.1.0", "Returns the ten backup codes once, in data.backup_codes. Additive."),
    "authenticate.mfa.disable": (
        "1.1.0",
        "Deletes the backup codes and kills outstanding email links; counts toward the second-factor "
        "limit (AUTH_MFA_LOCKED).",
    ),
    "authenticate.user.list": ("1.2.0", "Accounts gain email_verified and pending_email. Additive."),
    "authenticate.user.read": ("1.2.0", "The account gains email_verified and pending_email. Additive."),
    "authenticate.user.create": (
        "1.2.0",
        "An email given at creation is held as pending_email and sent a verification link; "
        "AUTH_EMAIL_TAKEN (409) when another account has it.",
    ),
    "authenticate.user.update": (
        "1.2.0",
        "A new email is held as pending_email until verified; the old verified address is told, with a "
        "7-day revert link; AUTH_EMAIL_TAKEN (409) when another account has it.",
    ),
}
for _entry in POLICY_ENDPOINTS:
    if _entry["permission_key"] in _P2_REVISIONS:
        _version, _summary = _P2_REVISIONS[_entry["permission_key"]]
        _entry.update(version=_version, change_summary=_summary, change_reason=_P2_REASON)

# Security and correctness hardening (2026-09-27 audit, Batch A).
_HARDEN_REASON = "Security and correctness hardening (2026-09-27 audit, Batch A): fixes defects found by a code audit; no response shape, route or error-code change except where stated (§22: new input bounds replace 500s with the documented 400)."
_HARDEN_REVISIONS: dict[str, tuple[str, str]] = {
    "authenticate.session.login": (
        "1.1.1",
        "Expired sessions no longer hold a device slot toward AUTH_MAX_ACTIVE_DEVICES; a non-object body or non-text username answers 400 VALIDATION_ERROR instead of a 500.",
    ),
    "authenticate.session.refresh": (
        "1.0.1",
        "A refused refresh (expired, blocked user, password changed) now really revokes the session; the revocation used to be rolled back.",
    ),
    "authenticate.session.list": ("1.0.1", "Lists live sessions only; expired sessions are left out."),
    "authenticate.user.list_sessions": ("1.1.1", "Lists live sessions only; expired sessions are left out."),
    "authenticate.user.create": (
        "1.2.1",
        "A username breaking the format rule answers 400 VALIDATION_ERROR (details.username) instead of a 500.",
    ),
    "authenticate.password.reset_request": (
        "1.0.1",
        "A non-object body or non-text identifier answers 400 VALIDATION_ERROR instead of a 500.",
    ),
}
for _entry in POLICY_ENDPOINTS:
    if _entry["permission_key"] in _HARDEN_REVISIONS:
        _version, _summary = _HARDEN_REVISIONS[_entry["permission_key"]]
        _entry.update(version=_version, change_summary=_summary, change_reason=_HARDEN_REASON)

# Auth hardening (2026-09-27 audit, Batch B).
_AUTH_HARDEN_REASON = "Auth hardening (2026-09-27 audit, Batch B; owner-approved auth/access change, §28 items 4-5). Also, globally and recorded once here rather than per endpoint: every staff endpoint now answers 403 AUTH_PASSWORD_CHANGE_REQUIRED while the account holds a temporary password, and 403 AUTH_MFA_ENROLLMENT_REQUIRED while a superadmin has no confirmed authenticator (core INTEGRATION.md §3). Pre-release (0.1.0, nothing deployed), so taken in place on /api/v1/."
_AUTH_HARDEN_REVISIONS: dict[str, tuple[str, str]] = {
    "authenticate.mfa.enroll": (
        "2.0.0",
        "Requires current_password (new required field); a wrong one answers AUTH_PASSWORD_INCORRECT and creates no device. Open at the MFA-enrolment gate. Per-user auth_password_check throttle.",
    ),
    "authenticate.mfa.verify": (
        "1.2.0",
        "Confirming enrolment signs out the user's other sessions (the calling one stays). Open at the MFA-enrolment gate.",
    ),
    "authenticate.user.change_password": (
        "1.1.0",
        "Per-user auth_password_check throttle (429 RATE_LIMIT_EXCEEDED). Open at both credential gates.",
    ),
    "authenticate.user.update_self": (
        "1.2.0",
        "A body carrying email or current_password counts toward the per-user auth_password_check throttle.",
    ),
    "authenticate.mfa.disable": ("1.2.0", "Per-user auth_password_check throttle."),
    "authenticate.mfa.backup_codes_regenerate": ("1.1.0", "Per-user auth_password_check throttle."),
    "authenticate.session.login": (
        "1.2.0",
        "Lockout counts per (username, client IP) pair and per client IP, never per username alone, so nobody can keep an account locked from elsewhere.",
    ),
}
for _entry in POLICY_ENDPOINTS:
    if _entry["permission_key"] in _AUTH_HARDEN_REVISIONS:
        _version, _summary = _AUTH_HARDEN_REVISIONS[_entry["permission_key"]]
        _entry.update(version=_version, change_summary=_summary, change_reason=_AUTH_HARDEN_REASON)

# Remaining 2026-09-27 audit fixes.
_AUDIT_REST_REASON = "Remaining 2026-09-27 audit fixes (owner-approved, incl. owner decisions: 7-day return window, required expected_total, refund cap, revert-link lifetime). Globally, recorded once here: malformed bodies answer MALFORMED_REQUEST, unsupported media UNSUPPORTED_MEDIA_TYPE, unacceptable Accept NOT_ACCEPTABLE (were the undocumented code ERROR); ?fiscal_year= must name consecutive years. Pre-release, taken in place on /api/v1/."
_AUDIT_REST_REVISIONS: dict[str, tuple[str, str]] = {
    "authenticate.session.revoke": (
        "1.0.1",
        "Revoking other sessions keeps the caller's refresh cookie; self-revocation is audited.",
    ),
    "authenticate.user.create": ("1.2.2", "A weak supplied password answers AUTH_PASSWORD_WEAK."),
    "authenticate.session.login": (
        "1.2.1",
        "A device-limit refusal no longer spends the backup code; concurrent logins respect the device limit and the MFA lock.",
    ),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _AUDIT_REST_REVISIONS:
        _version, _summary = _AUDIT_REST_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_AUDIT_REST_REASON)
