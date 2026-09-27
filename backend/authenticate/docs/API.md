# API Documentation — Authenticate

**App:** `authenticate`
**Version:** 1.6.1
**Base prefix:** `/api/v1/auth/`
**Auth:** Mixed. `login`/`refresh` and the four emailed-link endpoints (§6) are public; `logout`/`me`/`password/change` require a Bearer access token validated by `authenticate.authentication.SessionBoundJWTAuthentication` (see `SECURITY.md` §1). No `is_staff` gate — the three protected endpoints are self-service (any authenticated user acting on their own account).
**Throttle:** Custom scopes — `login` uses `LoginIPThrottle` + `LoginUsernameThrottle` (`auth_login_ip` 20/min, `auth_login_user` 10/min); `refresh` uses `RefreshThrottle` (`auth_refresh` 60/min). §6: `password/reset/` uses `PasswordResetIPThrottle` (`auth_password_reset_ip` 20/hour) + `PasswordResetIdentifierThrottle` (`auth_password_reset_identifier` 5/hour, keyed on the submitted identifier before any lookup). The two per-name throttles key only a text (or numeric) value inside a JSON object body; any other body or value is left unkeyed for the serializer to answer `VALIDATION_ERROR` (400); the three link-confirm endpoints use `TokenConfirmThrottle` (`auth_token_confirm` 20/min per IP); `me/email/verify/resend/` uses `EmailResendThrottle` (`auth_email_resend` 5/hour per user). The five password re-checks after login share `PasswordCheckThrottle` (`auth_password_check` 10/hour per user, on top of the project's default anon/user throttles): `password/change`, `mfa/enroll`, `mfa/disable`, `mfa/backup-codes/` POST, and `PATCH me/` through `ProfilePasswordCheckThrottle`, which counts only a body carrying `email` or `current_password`; `GET` is never counted. Stateful account lockout is handled by django-axes (see `SECURITY.md` §3), not DRF.
**Access level:** Public (`login`, `refresh`, `password/reset/*`, `email/verify/`, `email/revert/`); authenticated self-service (`logout`, `me` GET/PATCH, `password/change`, `mfa/*`, own `sessions/*`); superadmin only (`users/*`). Every authenticated endpoint, here and in every staff app, is behind the two credential gates (§0).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-07-22 | AI (Claude Opus 4.8) | Initial API docs — Phase 1 foundation (5 endpoints) |
| 1.1.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 2 MFA — 3 mfa endpoints, login `otp_code` + MFA errors, `me` mfa fields |
| 1.2.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 3 — account management (users CRUD + block/restore + admin password/MFA reset), session management, auth-activity review |
| 1.3.0 | 2026-07-25 | AI (Claude Opus 4.8) | **Breaking:** English-only names — dropped the `_np`/`_romanized` columns and renamed `_en` fields to bare (User `full_name`). Taken in place on `/api/v1/`; see the iterations log 20260725_0037 |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 2. New §6 (email reset, verification, revert, resend) and §3.4 (backup codes). Login accepts `backup_code`; a shared second-factor limit answers `AUTH_MFA_LOCKED` (429). `mfa/verify` returns `backup_codes`. Email set through `me` or `users/*` is held as `pending_email` until verified; `AUTH_EMAIL_TAKEN` (409). User gains `email_verified`, `pending_email` |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | §2.3 `PATCH /me/` (self-profile edit; email needs `current_password`). §4 now superadmin-only: `core.permissions.require_superadmin` runs first in all eleven handlers, so an admin gets `403 PERMISSION_DENIED` everywhere (was `404` on `users/<id>/*`); all eleven keys declare `requires_superadmin` at registry version 1.1.0. §4 read shape is now AccountAdmin (User + `blocked_at`, `blocked_reason`) |
| 1.6.0 | 2026-09-27 | AI (Claude Opus 5.5) | Auth hardening, owner-approved (`DEBUG_HISTORY.md` 2026-09-27). New §0 credential gates: `AUTH_PASSWORD_CHANGE_REQUIRED` and `AUTH_MFA_ENROLLMENT_REQUIRED` (403) raised by `SessionBoundJWTAuthentication` on every staff endpoint outside a declared allow-list. §3.1 `mfa/enroll` requires `current_password` (`AUTH_PASSWORD_INCORRECT`). §3.2 `mfa/verify` revokes the user's other sessions. `auth_password_check` 10/hour per user on the five password re-checks. Axes locks the (username, IP) pair and the IP, never the username alone |
| 1.5.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fixes, no shape change (`DEBUG_HISTORY.md` 2026-09-27): the device cap and both session lists count only live sessions; a refused refresh now really revokes its session; `users/` create answers a bad `username` with `VALIDATION_ERROR` (was a 500); `login` and `password/reset/` answer a non-object body or a non-text `username`/`identifier` with `VALIDATION_ERROR` (was a 500) |
| 1.6.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fixes (`DEBUG_HISTORY.md` 2026-09-27, audit batch 2): §1.1 the second factor, device count and session insert run under a per-user row lock, and a device-limit refusal no longer spends the backup code; §4.1 create refuses a weak supplied `password` with `AUTH_PASSWORD_WEAK`; §5.2 clears the refresh cookie only when the current session is revoked, and writes `session_revoked`; §2.1 and §1.1 render the User shape without re-querying the device or the security state |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "...", "data": { ... }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "...", "message": "...", "details": {} }, "meta": {} }
```

**AI debugging notes (app-wide):** All protected endpoints re-load the `AuthSession` named by the access token's `sid` claim and reject revoked/expired sessions with `AUTHENTICATION_REQUIRED` (401) — a valid-looking JWT is never sufficient. Login errors are intentionally uniform (no enumeration); when debugging a "wrong" login, check `AuthEvent` rows and the axes `AccessAttempt` table, not the API response. A 403 `AUTH_PASSWORD_CHANGE_REQUIRED`/`AUTH_MFA_ENROLLMENT_REQUIRED` from an endpoint that "should work" is §0: check `UserSecurityState.must_change_password` and the user's confirmed `TOTPDevice`, and the view's `allowed_during_credential_setup`.

---

## 0. Credential gates (all staff endpoints)

Enforced in `authenticate.authentication.SessionBoundJWTAuthentication.authenticate`, after the session checks, so it covers every view in every app that authenticates through it (the project default): inventory, orders, company, notifications, audit, customers' staff routes, policy, and this app. `services.pending_credential_setup` names the step; `authenticate.exceptions.CredentialSetupRequired` (a DRF `PermissionDenied` carrying `error_code`) is rendered by `core.exceptions.global_exception_handler` in the standard envelope.

| Order | State | Code (403) | Open endpoints (`allowed_during_credential_setup`) |
|---|---|---|---|
| 1 | `UserSecurityState.must_change_password` | `AUTH_PASSWORD_CHANGE_REQUIRED` | `GET me/`, `POST logout/`, `POST password/change/` |
| 2 | superadmin with no confirmed `TOTPDevice` (any name) | `AUTH_MFA_ENROLLMENT_REQUIRED` | the three above + `POST mfa/enroll/`, `POST mfa/verify/` |

- A view opts in with a class attribute mapping an HTTP method to the steps it serves (`HEAD` counts as `GET`). No attribute, or no entry for the method, means closed; a request with no view in `parser_context` is closed too.
- `refresh/`, `login/` and the emailed-link endpoints are public (`authentication_classes = []`) and never see the gate. `OptionalStaffJWTAuthentication` (inventory's image routes) treats a gated session as anonymous rather than answering 403.
- The confirmed-device check is an `Exists` annotation on `selectors.get_session_by_id`, so the authenticator still costs two queries per request.
- The Django admin is not affected (it is OTP-gated separately, `SECURITY.md` §11).
- `seed_demo_staff` accounts start with `must_change_password=false` (admins, no MFA mandate). A `bootstrap_superadmin` account meets gate 1 and then gate 2, by design.

---

## 1. Session

### 1.1 Login — `POST /api/v1/auth/login/`

**Policy key(s):** `authenticate.session.login` (risk: high)
**Access:** Public (documented public endpoint).
**Request:**
```json
{ "username": "ramesh.admin", "password": "…", "device_id": "web-9f3a-uuid", "device_name": "Chrome/macOS", "otp_code": "123456", "backup_code": "" }
```
**Response:** `data` = `{ access, must_change_password, mfa_enrollment_required, user }` (+ `refresh` in the body in development only; HttpOnly cookie in production). `user` is the **User** read shape — see `DATA_CONTRACT.md §1`.
**Validation rules:** `username`, `password`, `device_id` required; `device_name`, `otp_code`, `backup_code` optional. `backup_code` is used in place of `otp_code` when present (case, spaces and the dash are ignored).
**Error codes:**
- `AUTH_CREDENTIALS_INVALID` (401) — wrong password, unknown user, blocked, or axes lockout (uniform, no enumeration). Axes locks the `(username, ip)` pair and the IP alone after five failures, never the username alone (`SECURITY.md` §3).
- `AUTH_MFA_REQUIRED` (401) — password correct, account has MFA enabled, neither `otp_code` nor `backup_code` supplied (only reachable after a correct password).
- `AUTH_MFA_INVALID` (401) — supplied `otp_code` is wrong or expired, or `backup_code` is unknown or already used.
- `AUTH_MFA_LOCKED` (429, no `Retry-After`) — five wrong second-factor codes within 15 minutes locked the step for 15 minutes; even a right code is refused until it lifts.
- `AUTH_DEVICE_LIMIT_REACHED` (409) — new device while 3 other devices hold a live session (not revoked, within the idle and absolute expiry; an expired session holds no slot).
- `VALIDATION_ERROR` (400) — missing/blank required field.
**Business rules:** Credentials verified via `django.contrib.auth.authenticate()` (axes observes the attempt). If the account has a confirmed TOTP device, an `otp_code` is required and verified BEFORE a session is issued — the MFA check is unreachable without a correct password, so MFA status never leaks to an unauthenticated attacker. After the password, one transaction holds the `UserSecurityState` row lock (the per-user mutex) across the second factor, the device count and the session insert: `issue_session` enforces one-session-per-device (same `device_id` replaces its prior session) and the ≤3 live-device cap (expired sessions do not count). A device refusal rolls the second factor back to a savepoint, so the backup code it carried stays unspent. Sets `last_login`; writes a `login_success`/`login_failure`/`mfa_verification_failure` `AuthEvent`. Second factor (`services.check_second_factor`): authenticator and backup-code failures share one database counter on `UserSecurityState` (`mfa_failures`, `mfa_failures_since`, `mfa_locked_until`); the lock check, the verification and the failure count all run under that row lock, so requests sent together are served one at a time and cannot each get a guess; the lock is not cleared by a password reset. A backup code is spent by a conditional update (works once under a race), writes `backup_code_used` with `{remaining}`, and queues a notice with the count — only once the session is issued.
**Query access pattern:** `has_confirmed_mfa` is asked once; the nested `user` is rendered from the security state and MFA flag the service already holds (`services.attach_security_profile`), with no further device or security-state query (`tests/test_accounts.py::TestCurrentUserShapeQueryCount`).

### 1.2 Refresh — `POST /api/v1/auth/refresh/`

**Policy key(s):** `authenticate.session.refresh` (risk: medium)
**Access:** Public (credential is the refresh token itself).
**Request:** `{ "refresh": "…" }` in development; in production the token comes from the `microworld_refresh` HttpOnly cookie and the body is empty.
**Response:** `data` = `{ access, must_change_password }` (+ rotated `refresh` via body/cookie).
**Error codes:**
- `AUTH_REFRESH_INVALID` (401) — missing, unknown, or expired (idle 12h / absolute 7d) refresh credential.
- `AUTH_REFRESH_REUSED` (401) — a retired (already-rotated) token was replayed; the whole device family is revoked.
**Business rules:** Rotation — a new session row is created in the same `family_id` with `previous_session` set and the same `auth_time`; the old row is retired (`revoked_reason=rotated`). Reuse detection keys off the retired row. A session whose `auth_time` is before `password_changed_at` is refused (`AUTH_REFRESH_INVALID`), which closes the race of a refresh committing just after a reset. A refused session (expired, blocked user, or predating a password change) is revoked, and the revocation commits before the error is raised.

### 1.3 Logout — `POST /api/v1/auth/logout/`

**Policy key(s):** `authenticate.session.logout` (risk: low)
**Access:** Authenticated (self).
**Request:** none.
**Response:** empty `data`.
**Error codes:** `AUTHENTICATION_REQUIRED` (401) — no/invalid access token.
**Business rules:** Revokes the current session (`revoked_reason=logout`), clears the refresh cookie (prod), writes a `logout` `AuthEvent`. Idempotent. Open at both credential gates (§0).

## 2. User

### 2.1 Current user — `GET /api/v1/auth/me/`

**Policy key(s):** `authenticate.user.me` (risk: low)
**Access:** Authenticated (self).
**Response:** the **User** read shape — see `DATA_CONTRACT.md §1`; adds `must_change_password` (from `UserSecurityState`), `mfa_enabled` and `mfa_enrollment_required` (derived live from django-otp `TOTPDevice.confirmed`), and `email_verified` (derived: `email` set and `email_verified_at` not null).
**Error codes:** `AUTHENTICATION_REQUIRED` (401).
**Business rules:** Open at both credential gates (§0): it is how a client learns which step is pending.
**Query access pattern:** none of its own. The authenticator's session query already joins `user__security_state` and carries the confirmed-TOTP flag as an `Exists` annotation; it caches both on `request.user` (`services.attach_security_profile`), so the response costs no device or security-state query (`tests/test_accounts.py::TestCurrentUserShapeQueryCount`).

### 2.2 Change own password — `POST /api/v1/auth/password/change/`

**Policy key(s):** `authenticate.user.change_password` (risk: high)
**Access:** Authenticated (self); open at both credential gates (§0) — this is how a user clears `must_change_password`. Throttle: `auth_password_check` (10/hour per user, shared).
**Request:** `{ "current_password": "…", "new_password": "…" }`
**Response:** empty `data`, message "Password changed. Please log in again."
**Error codes:**
- `AUTH_PASSWORD_INCORRECT` (400) — `current_password` did not match.
- `AUTH_PASSWORD_WEAK` (400) — `new_password` failed Django's strength validators; messages in `error.details.new_password`.
- `AUTHENTICATION_REQUIRED` (401).
- `RATE_LIMIT_EXCEEDED` (429) — `auth_password_check`.
**Business rules:** Verifies the current password, validates new-password strength, stamps `password_changed_at`, clears `must_change_password`, then **revokes ALL of the user's sessions** — the client must log in again. Deletes every outstanding reset/verify link and cancels queued ones (revert links survive), and queues a "password changed" notice to a verified address. Writes `password_change`/`forced_password_change` `AuthEvent`.

### 2.3 Edit own profile — `PATCH /api/v1/auth/me/`

**Policy key(s):** `authenticate.user.update_self` (risk: medium; requires `authenticate.user.me`)
**Access:** Authenticated (self), any authority; closed at both credential gates (§0). Throttle: `auth_password_check` via `ProfilePasswordCheckThrottle`, counting only a body that carries `email` or `current_password` (the only edits that can check the password).
**Request:** partial `{ display_name?, full_name?, email?, phone?, current_password? }`. Other keys are ignored. `current_password` is required only when `email` changes to a different value.
**Response:** User (as §2.1), message "Profile updated."
**Error codes:**
- `AUTH_PASSWORD_INCORRECT` (400) — email changed and `current_password` missing or wrong; `error.details.current_password`.
- `AUTH_EMAIL_TAKEN` (409) — another staff account holds that address (case-insensitive); `error.details.email`.
- `VALIDATION_ERROR` (400) — invalid email or over-long field.
- `AUTHENTICATION_REQUIRED` (401).
- `AUTH_PASSWORD_CHANGE_REQUIRED` / `AUTH_MFA_ENROLLMENT_REQUIRED` (403) — §0.
- `RATE_LIMIT_EXCEEDED` (429) — `auth_password_check`.
**Business rules:** A new email **does not replace `email`**: `services.request_email_change` lowercases it and holds it as `pending_email`, queues a verification link to it, and — when the current address is verified — queues a notice to the current address with a 7-day revert link (§6.4). An empty string removes the address at once (still telling a verified old address). `services.update_own_profile` checks the password for an email change, then delegates to `update_managed_account(actor=user, target=user)`: the same allow-listed fields, Unicode normalization (§39.2) and `account_updated` event as an administrative edit. A refused email change writes `account_updated` with `success=false`, `reason=current_password_incorrect`. The service is deliberately not `atomic`, so that event survives the error. The write itself is atomic. Sessions are untouched.

## 3. MFA

TOTP-based multi-factor auth via `django-otp` (`TOTPDevice`), with ten single-use backup codes (§3.4) held in this app's own `MfaBackupCode` table — not django-otp's static device, which stores codes in plain text and would open the OTP-protected Django admin. The TOTP secret is stored by django-otp; it is returned only once at enrollment and never logged, audited, or re-returned.

### 3.1 Begin enrollment — `POST /api/v1/auth/mfa/enroll/`

**Policy key(s):** `authenticate.mfa.enroll` (risk: medium)
**Access:** Authenticated (self). Open at the MFA enrolment gate, closed at the password-change gate (§0). Throttle: `auth_password_check` (10/hour per user, shared).
**Request:** `{ "current_password": "…" }`
**Response:** `data` = `{ secret, otpauth_url }` — base32 secret (manual entry) + `otpauth://totp/…` URL (QR). Returned once.
**Error codes:**
- `AUTH_MFA_ALREADY_ENROLLED` (409) — MFA already active (checked before the password).
- `AUTH_PASSWORD_INCORRECT` (400) — wrong `current_password`; no device is created.
- `VALIDATION_ERROR` (400) — `current_password` missing; `error.details.current_password`.
- `AUTH_PASSWORD_CHANGE_REQUIRED` (403) — §0.
- `RATE_LIMIT_EXCEEDED` (429) — `auth_password_check`.
- `AUTHENTICATION_REQUIRED` (401).
**Business rules:** Checks the password (since 2026-09-27: a session alone must not be able to bind an authenticator), then deletes any stale pending device and creates a fresh unconfirmed `TOTPDevice`. Not active until confirmed via 3.2. A wrong password writes no `AuthEvent` (as `mfa/disable` and backup-code regeneration).

### 3.2 Confirm enrollment — `POST /api/v1/auth/mfa/verify/`

**Policy key(s):** `authenticate.mfa.verify` (risk: medium)
**Access:** Authenticated (self). Open at the MFA enrolment gate (§0).
**Request:** `{ "code": "123456" }`
**Response:** `data` = `{ backup_codes: [10 × "xxxxx-xxxxx"] }`, message "MFA enabled." The codes are returned **this once**; only their HMAC-SHA256 under `MFA_BACKUP_CODE_KEY` is stored.
**Error codes:**
- `AUTH_MFA_ALREADY_ENROLLED` (409) — MFA already active.
- `AUTH_MFA_NOT_ENROLLED` (400) — no pending enrollment to confirm.
- `AUTH_MFA_INVALID` (400) — code wrong or expired.
- `AUTHENTICATION_REQUIRED` (401).
**Business rules:** Verifies the code against the pending device and marks it confirmed, issues ten backup codes, **revokes every other session of the user** (`revoked_reason=mfa_change`; the calling session is kept), and queues an "authenticator added" notice, in one transaction. Writes `mfa_enabled` (`metadata.sessions_revoked`), `backup_codes_issued` (or `mfa_verification_failure`) `AuthEvent`. Subsequent logins then require `otp_code` or `backup_code`. A wrong code revokes nothing.

### 3.3 Disable MFA — `POST /api/v1/auth/mfa/disable/`

**Policy key(s):** `authenticate.mfa.disable` (risk: high)
**Access:** Authenticated (self). Superadmin MFA is mandatory and cannot be self-disabled. Throttle: `auth_password_check` (10/hour per user, shared).
**Request:** `{ "current_password": "…", "code": "123456" }`
**Response:** empty `data`, message "MFA disabled. Please log in again."
**Error codes:**
- `AUTH_MFA_MANDATORY` (403) — superadmin cannot disable mandatory MFA.
- `AUTH_MFA_NOT_ENROLLED` (400) — MFA is not enabled.
- `AUTH_PASSWORD_INCORRECT` (400) — wrong `current_password`.
- `AUTH_MFA_INVALID` (400) — code wrong or expired. A backup code is not accepted here.
- `AUTH_MFA_LOCKED` (429) — the shared second-factor limit.
- `RATE_LIMIT_EXCEEDED` (429) — `auth_password_check`.
- `AUTHENTICATION_REQUIRED` (401).
**Business rules:** Requires password + a live authenticator code (counted toward the second-factor limit). Deletes the TOTP device and the backup codes, kills outstanding email links, queues an "authenticator removed" notice, and **revokes all sessions** (`revoked_reason=mfa_change`); clears the refresh cookie. Writes `mfa_disabled`/`mfa_verification_failure` `AuthEvent`. Superadmin recovery (lost authenticator) is a backup code at login, or else the `reset_superadmin_mfa` management command.

### 3.4 Backup codes — `GET|POST /api/v1/auth/mfa/backup-codes/`

**Policy key(s):** `authenticate.mfa.backup_codes_status` (GET, low), `authenticate.mfa.backup_codes_regenerate` (POST, high)
**Access:** Authenticated (self). Throttle (POST only): `auth_password_check` (10/hour per user, shared).
**Request (POST):** `{ "current_password": "…", "code": "123456" }` — `code` must be a live authenticator code.
**Response:** GET → `{ remaining:int }` (unused codes under the current key id; never the codes). POST → `{ backup_codes: [10] }`, returned once.
**Error codes (POST):**
- `AUTH_MFA_NOT_ENROLLED` (400) — no confirmed authenticator.
- `AUTH_PASSWORD_INCORRECT` (400).
- `AUTH_MFA_INVALID` (400) — wrong code; a backup code is refused, so a leftover code cannot mint a fresh set.
- `AUTH_MFA_LOCKED` (429).
- `RATE_LIMIT_EXCEEDED` (429) — `auth_password_check`.
**Business rules:** POST replaces the whole set (old codes stop working), queues a "new backup codes" notice, writes `backup_codes_issued` (`reason=regenerated`). Codes are 10 base32 characters (50 bits) shown as `xxxxx-xxxxx`, stored as HMAC-SHA256 under `settings.MFA_BACKUP_CODE_KEY` with its `key_id`; changing `MFA_BACKUP_CODE_KEY_ID` retires every set (remaining becomes 0).

## 4. Account management

Cross-user account administration, **superadmin only**. Every handler calls `core.permissions.require_superadmin` first, so an admin gets `403 PERMISSION_DENIED` before any lookup or field validation, whether or not the target exists. All eleven keys declare `requires_superadmin` (registry version 1.1.0). `core/policy_engine/tests/test_superadmin_enforcement.py` holds the declaration and the gate together; see `SECURITY.md` §10. For a superadmin, a target outside the managed tier (another superadmin, self, or no such id) returns `AUTH_USER_NOT_FOUND` (404). `list` and `events` are paginated (`?page=`, `?page_size=`, default 20 / max 100).

### 4.1 List / create accounts — `GET|POST /api/v1/auth/users/`

**Policy key(s):** `authenticate.user.list` (low), `authenticate.user.create` (high)
**Access:** Superadmin only (403 `PERMISSION_DENIED` otherwise).
**Request (create):** `{ username, authority_type, display_name?, full_name?, email?, phone?, password? }` — an `email` is held as `pending_email` (the account's `email` stays empty) and sent a verification link.
**Response:** `list` → paginated list[AccountAdmin] (User, `DATA_CONTRACT.md §1`, plus `blocked_at`/`blocked_reason` from `UserSecurityState`, both null unless blocked); `create` → `201` `{ user: AccountAdmin, temporary_password? }` (`DATA_CONTRACT.md` Request/Response Payload Contracts).
**Error codes:**
- `PERMISSION_DENIED` (403) — caller is not the superadmin.
- `AUTH_INVALID_AUTHORITY` (403) — `authority_type` is not the tier the caller may create.
- `AUTH_USERNAME_TAKEN` (409) — username already used.
- `AUTH_EMAIL_TAKEN` (409) — another account holds that email (checked before anything is created).
- `AUTH_PASSWORD_WEAK` (400) — a supplied `password` failed Django's strength validators (the same rule as §4.4); messages in `error.details.password`; nothing is created.
- `VALIDATION_ERROR` (400) — missing/invalid fields, including a `username` that breaks the format rule (checked after trimming and lowercasing: ASCII letters, digits and `. _ -`, starting and ending with a letter or digit), in `error.details.username`.
**Business rules:** Created accounts are `must_change_password=true`; a temp password is generated (returned once) when `password` is omitted. The password, supplied or generated, is strength-checked against the new account's username, names and email (until 2026-09-27 a supplied one was not checked at all). Writes `account_created`.
**Query access pattern:** `select_related("security_state")` plus an `Exists` annotation for the confirmed-TOTP flag — the two MFA fields previously cost up to two device queries per row (2026-08-17 audit, P2). Fixed query count asserted by `tests/test_accounts.py::TestAccountListQueryCount`.

### 4.2 Read / update account — `GET|PATCH /api/v1/auth/users/<id>/`

**Policy key(s):** `authenticate.user.read` (low), `authenticate.user.update` (medium)
**Request (update):** partial `{ display_name?, full_name?, email?, phone? }` — `username`/`authority_type`/status immutable.
**Response:** AccountAdmin (see §4.1).
**Error codes:** `PERMISSION_DENIED` (403); `AUTH_USER_NOT_FOUND` (404); `AUTH_EMAIL_TAKEN` (409). **Business rules:** update writes `account_updated`. A new `email` goes through the same pending-and-verify flow as §2.3 (verification to the new address, revert link to a verified old one); the superadmin cannot mark an address verified.

### 4.3 Block / restore — `POST /api/v1/auth/users/<id>/block/` · `/restore/`

**Policy key(s):** `authenticate.user.block` (high), `authenticate.user.restore` (medium)
**Request (block):** `{ reason? }`. **Response:** empty `data`.
**Error codes:** `PERMISSION_DENIED` (403); `AUTH_USER_NOT_FOUND` (404).
**Business rules:** block deactivates + records block metadata + **revokes all target sessions** + kills outstanding email links + queues an "account blocked" notice (`account_blocked`); restore reactivates + clears block metadata (`account_restored`).

### 4.4 Reset password / MFA — `POST /api/v1/auth/users/<id>/reset-password/` · `/reset-mfa/`

**Policy key(s):** `authenticate.user.reset_password` (high), `authenticate.user.reset_mfa` (high)
**Request (reset-password):** `{ password? }` (omit to auto-generate). **Response:** `{ temporary_password? }` / empty.
**Error codes:** `PERMISSION_DENIED` (403); `AUTH_USER_NOT_FOUND` (404); `AUTH_PASSWORD_WEAK` (400, reset-password) — messages in `error.details.password`.
**Business rules:** reset-password sets a temp password + `must_change_password` + **revokes all target sessions** + kills email links + queues a "password changed" notice (`admin_password_reset`); reset-mfa removes the TOTP device and backup codes + **revokes all target sessions** + queues an "authenticator removed" notice (`mfa_reset`). Neither clears the second-factor lock.

### 4.5 Account sessions & activity — `GET /users/<id>/sessions/`, `POST /users/<id>/sessions/revoke/`, `GET /users/<id>/events/`

**Policy key(s):** `authenticate.user.list_sessions` (low), `authenticate.user.revoke_sessions` (high), `authenticate.user.list_events` (low)
**Request (revoke):** `{ session_id? }` (omit to revoke all). **Response:** `sessions` → list[Session] of the target's live sessions (not revoked, within the idle and absolute expiry; `DATA_CONTRACT.md` §3-style shape); `revoke` → `{ revoked:int }`; `events` → paginated list[AuthEvent].
**Error codes:** `PERMISSION_DENIED` (403); `AUTH_USER_NOT_FOUND` (404); `AUTH_SESSION_NOT_FOUND` (404, revoke with a foreign `session_id`).
**Business rules:** revoke writes `session_revoked`. `events` lists the target's `AuthEvent` rows (auth-activity review; no secrets).

## 5. Session management (own)

### 5.1 List own sessions — `GET /api/v1/auth/sessions/`

**Policy key(s):** `authenticate.session.list` (low)
**Access:** Authenticated (self). **Response:** list[Session] of the caller's live sessions (not revoked, within the idle and absolute expiry).
**Error codes:** `AUTHENTICATION_REQUIRED` (401).

### 5.2 Revoke own sessions — `POST /api/v1/auth/sessions/revoke/`

**Policy key(s):** `authenticate.session.revoke` (medium)
**Access:** Authenticated (self).
**Request:** `{ session_id?, others_only? }` — one, all-but-current, or (omit both) all.
**Response:** `{ revoked:int }`.
**Error codes:** `AUTH_SESSION_NOT_FOUND` (404) — `session_id` not one of yours.
**Business rules:** revokes selected sessions (`revoked_reason=logout`) and writes `session_revoked` (`reason=self_revoked`, `metadata={count, scope}` with `scope` `one`/`others`/`all`). The refresh cookie is cleared only when the current session was among those revoked (all, or its own `session_id`): revoking the current session ends it (re-login required), while `others_only` or another device's `session_id` leaves this one refreshing.

## 6. Recovery and email links

Public endpoints driven by emailed links (ROADMAP.md §17, Phase 2). Mail is queued in the `notifications` outbox and sent by its worker; the link is created **at send time** by the renderers in `email_handlers.py`, and only its SHA-256 is stored (`UserToken`). Links point at `ADMIN_PORTAL_BASE_URL` with the token in the fragment: `/reset-password#token=…`, `/verify-email#token=…`, `/revert-email#token=…`. The admin portal reads the fragment, clears it (`history.replaceState`), and POSTs the token — opening a link consumes nothing, so mail scanners are harmless. A token is consumed by `UPDATE … WHERE used_at IS NULL`, so it works once even under a race.

**Validity:** reset 30 min; verify 24 h; revert 7 days. Reset and verify links are bound to `password_changed_at` (the epoch) and to their target address; a password change, an email change, a block, or an MFA change deletes them and cancels any still queued. Revert links survive credential events by design. A new reset or verify link replaces the unused one of the same kind.

### 6.1 Request a reset — `POST /api/v1/auth/password/reset/`

**Policy key(s):** `authenticate.password.reset_request` (risk: medium)
**Access:** Public (documented). Throttles: `auth_password_reset_ip` 20/hour, `auth_password_reset_identifier` 5/hour.
**Request:** `{ "identifier": "ramesh.admin" }` — a username or a staff email.
**Response:** always **202**, empty `data`, message "If that account can be recovered by email, a reset link is on its way."
**Error codes:** `VALIDATION_ERROR` (400, missing identifier); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** The request path only inserts a `RecoveryRequest` (notifications) and an `AuthEvent` `password_reset_requested` holding `identifier_hmac` — identical work and answer for every identifier. The worker resolves it (`services.resolve_password_reset_request`) and queues a reset link **only** when the account is active, its current `email` is verified, and it has a confirmed authenticator. Nothing is ever sent to `pending_email`. The next sign-in after a reset still needs the authenticator or a backup code, so an inbox alone never takes over a staff account.

### 6.2 Confirm a reset — `POST /api/v1/auth/password/reset/confirm/`

**Policy key(s):** `authenticate.password.reset_confirm` (risk: high)
**Access:** Public. Throttle: `auth_token_confirm` 20/min per IP.
**Request:** `{ "token": "…", "new_password": "…" }`
**Response:** 200, empty `data`, message "Password changed. Sign in with the new password."; clears the refresh cookie.
**Error codes:**
- `AUTH_TOKEN_INVALID` (400) — unknown, used, expired, or stale (password or email changed, account blocked).
- `AUTH_PASSWORD_WEAK` (400) — the link stays usable.
**Business rules:** In one transaction: sets the password, stamps `password_changed_at`, clears `must_change_password`, revokes every session, deletes other links, queues a "password changed" notice. Then clears the axes lockout **for the username only** and writes `password_reset`. The second-factor lock is not cleared.

### 6.3 Verify an email — `POST /api/v1/auth/email/verify/`

**Policy key(s):** `authenticate.email.verify` (risk: medium)
**Access:** Public. Throttle: `auth_token_confirm`.
**Request:** `{ "token": "…" }`
**Response:** 200, empty `data`, message "Email address confirmed."
**Error codes:** `AUTH_TOKEN_INVALID` (400); `AUTH_EMAIL_TAKEN` (409) — another account claimed the address meanwhile (the link stays usable).
**Business rules:** For the pending address: it becomes `email`, `pending_email` clears, `email_verified_at` is set, and outstanding reset links die. For an unverified current address: only `email_verified_at` is set. Writes `email_verified` (`reason` `changed` or `confirmed`).

### 6.4 Revert an email change — `POST /api/v1/auth/email/revert/`

**Policy key(s):** `authenticate.email.revert` (risk: high)
**Access:** Public. Throttle: `auth_token_confirm`.
**Request:** `{ "token": "…" }` — from the notice sent to the previous verified address.
**Response:** 200, empty `data`.
**Error codes:** `AUTH_TOKEN_INVALID` (400).
**Business rules:** Restores the previous address (verified), clears `pending_email`, **blocks the account** (`blocked_reason` "Email change reverted from the previous address. Awaiting Superadmin review."), revokes every session, deletes every link including other revert links. Writes `email_change_reverted` and `account_blocked`. A blocked superadmin is restored by the `reset_superadmin_password` command.

### 6.5 Resend verification — `POST /api/v1/auth/me/email/verify/resend/`

**Policy key(s):** `authenticate.email.resend_verification` (risk: low)
**Access:** Authenticated (self). Throttle: `auth_email_resend` 5/hour per user.
**Response:** 202, `data` = `{ email }` — the address the link goes to (`pending_email`, else an unverified `email`).
**Error codes:** `AUTH_EMAIL_NOTHING_TO_VERIFY` (400); `AUTHENTICATION_REQUIRED` (401).
**Business rules:** This is how existing staff verify the addresses they had before 2026-09-26, all of which start unverified.
