# Session 20260926_1628 — authenticate, core, notifications

Branch: `feature/staff_recovery_backup_codes_20260926_1628`
Scope: Phase 2 of the email and recovery track (ROADMAP.md §17). Staff password reset by email, verified unique staff email with a revert link, ten MFA backup codes, one second-factor attempt limit, security notices, and a fix for a refresh racing a password change.

## Authenticate

## 1. Module

- Name: Authenticate
- Base path: `/api/v1/auth/`
- Auth: `login`, `refresh`, `password/reset/`, `password/reset/confirm/`, `email/verify/`, `email/revert/` are public; everything else needs a Bearer staff access token.

## 2. Conventions

- Response: `{ success, message, data, meta }`.
- Error: `{ success: false, error: { code, message, details }, meta }`.
- Auth failures: `AUTHENTICATION_REQUIRED` (401); `PERMISSION_DENIED` (403) on `users/*` for an admin.
- Pagination: unchanged this session.
- IDs: UUID.
- Times: ISO 8601 UTC.
- List/search/filter/order params: unchanged this session.
- Emailed links open `/reset-password#token=…`, `/verify-email#token=…`, `/revert-email#token=…` on the admin portal; the page posts the fragment token.

## 3. Models

**User** — `{ id, username, authority_type[enum], display_name, full_name, email, email_verified, pending_email, phone, is_active, must_change_password, mfa_enabled, mfa_enrollment_required, last_login?, created_at }`
- New this session: `email_verified`, `pending_email`. A new email waits in `pending_email` until verified.

**Backup codes** — `{ backup_codes: [string × 10] }`
- Shown once; each `xxxxx-xxxxx`.

**Backup codes status** — `{ remaining }`

## 4. Enums

- `AuthEvent.event_type` gains: `password_reset_requested` | `password_reset` | `email_change_requested` | `email_verified` | `email_change_reverted` | `backup_codes_issued` | `backup_code_used` | `mfa_locked`

## 5. Dependency order

- A reset link needs an active account with a verified `email` and a confirmed authenticator.
- `email/verify` needs a link sent to `pending_email` or to an unverified `email`.
- `email/revert` needs a change notice sent to a previously verified address.
- `mfa/backup-codes/` POST needs a confirmed authenticator.

**Start here:** `POST /api/v1/auth/password/reset/`.

## 6. Endpoints

### Password reset — `/api/v1/auth/password/reset/`

**Use it when:** the admin portal's "Forgot password?" page and the reset-password page a link opens.
**Methods:**
- `POST /api/v1/auth/password/reset/`
- `POST /api/v1/auth/password/reset/confirm/`
**Send (create/update):**
- request: `identifier` (username or email)
- confirm: `token`, `new_password`
**Returns:** empty `data` (request: 202, always the same body)
**Notes:**
- The link is emailed only to an eligible account; the next login still needs the authenticator or a backup code.
- Confirm signs out every device and emails a "password changed" notice.
**Errors:**
- `AUTH_TOKEN_INVALID` (400) — unknown, used, expired or stale link.
- `AUTH_PASSWORD_WEAK` (400) — the link stays usable.

### Email verification — `/api/v1/auth/email/verify/`

**Use it when:** the verify-email page a link opens, and "Resend verification email".
**Methods:**
- `POST /api/v1/auth/email/verify/`
- `POST /api/v1/auth/me/email/verify/resend/`
**Send (create/update):**
- verify: `token`
- resend: none
**Returns:** verify → empty `data`; resend → `{ email }` (202)
**Errors:**
- `AUTH_TOKEN_INVALID` (400) — verify.
- `AUTH_EMAIL_TAKEN` (409) — verify: the address was taken meanwhile.
- `AUTH_EMAIL_NOTHING_TO_VERIFY` (400) — resend.

### Revert an email change — `/api/v1/auth/email/revert/`

**Use it when:** the "this wasn't me" page a change notice opens.
**Methods:**
- `POST /api/v1/auth/email/revert/`
**Send (create/update):**
- `token`
**Returns:** empty `data`
**Notes:**
- Restores the previous address and blocks the account until the superadmin restores it.
**Errors:**
- `AUTH_TOKEN_INVALID` (400)

### Backup codes — `/api/v1/auth/mfa/backup-codes/`

**Use it when:** the security settings screen: codes left, and "Create new codes".
**Methods:**
- `GET /api/v1/auth/mfa/backup-codes/`
- `POST /api/v1/auth/mfa/backup-codes/`
**Send (create/update):**
- regenerate: `current_password`, `code` (a live authenticator code)
**Returns:** GET → Backup codes status; POST → Backup codes
**Errors:**
- `AUTH_MFA_NOT_ENROLLED` (400)
- `AUTH_PASSWORD_INCORRECT` (400)
- `AUTH_MFA_INVALID` (400) — a backup code is refused here.
- `AUTH_MFA_LOCKED` (429)

### Changed — `login`, `mfa/verify`, `mfa/disable`, `me`, `users/*`

**Use it when:** as before.
**Methods:**
- `POST /api/v1/auth/login/`
- `POST /api/v1/auth/mfa/verify/`
- `POST /api/v1/auth/mfa/disable/`
- `PATCH /api/v1/auth/me/`
- `POST /api/v1/auth/users/`
- `PATCH /api/v1/auth/users/<id>/`
**Send (create/update):**
- login: adds optional `backup_code`
**Returns:** `mfa/verify` → Backup codes; the rest unchanged (User gains two fields)
**Notes:**
- An email set by `PATCH me`, `POST users/` or `PATCH users/<id>/` waits in `pending_email`.
**Errors:**
- `AUTH_MFA_LOCKED` (429) — login and `mfa/disable` after five wrong codes in 15 minutes.
- `AUTH_EMAIL_TAKEN` (409) — `PATCH me`, `POST users/`, `PATCH users/<id>/`.

## 7. Flows

**Forgot password**
1. `POST /api/v1/auth/password/reset/` `{ identifier }` → 202.
2. The email opens `/reset-password#token=<t>` → `POST /api/v1/auth/password/reset/confirm/` `{ token, new_password }` → 200.
   - `AUTH_PASSWORD_WEAK` → retry with the same token.
   - `AUTH_TOKEN_INVALID` → request a new link.
3. `POST /api/v1/auth/login/` with the new password and `otp_code` or `backup_code`.

**Change email**
1. `PATCH /api/v1/auth/me/` `{ email, current_password }` → `pending_email` set.
2. `/verify-email#token=<t>` → `POST /api/v1/auth/email/verify/` → `email` replaced.
   - Not the owner's doing: the old address uses `/revert-email#token=<t>` → `POST /api/v1/auth/email/revert/` → account blocked for review.

**Sign in with a backup code**
1. `POST /api/v1/auth/login/` → `AUTH_MFA_REQUIRED`.
2. Resend with `backup_code` → 200; the code is spent.
   - `AUTH_MFA_LOCKED` → wait 15 minutes.

## 8. Gaps

- Accounts without an authenticator cannot reset by email.
- Every staff address existing before this session starts unverified until its owner verifies it.
- A blocked superadmin is restored only by a deployment command.

## Core

## 1. Module

- Name: `core`
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- Staging and production now also require `MFA_BACKUP_CODE_KEY`.

## Notifications

## 1. Module

- Name: Notifications
- Base path: `/api/v1/notifications/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- The test email needs a superadmin with a **verified** email address `(external module)`.

**Start here:** unchanged.

## 6. Endpoints

### Test email — `/api/v1/notifications/admin/test-email/`

**Use it when:** unchanged.
**Methods:**
- `POST /api/v1/notifications/admin/test-email/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- Now requires the superadmin's email to be verified.
**Errors:**
- `NOTIFICATIONS_RECIPIENT_MISSING` (400) — no verified email address.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.
