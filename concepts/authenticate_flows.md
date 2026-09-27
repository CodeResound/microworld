# FLOWS — Authenticate

**Owner app:** `authenticate`
**Updated:** 2026-09-27
**Purpose:** The user-flow binding layer for this app — connects the product intent in
`concepts/authenticate.txt` to the callable endpoints in `backend/authenticate/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

---

## Flow: Sign in and load the current user

- **Actor:** Any staff-surface user (Superadmin / Admin — the `staff` tier was removed 2026-08-18)
- **Goal:** Authenticate on a device and obtain the session needed to use the app.
- **Entry point:** Login screen

**Steps:**

1. **Login screen** — submit username + password + the device's stored `device_id` →
   `POST /api/v1/auth/login/` (`authenticate.session.login`)
   - **Requires state:** the account exists and is active; neither the `(username, ip)` pair nor this IP is locked (a username alone is never locked); fewer than 3 other devices with a live (unexpired, unrevoked) session unless reusing an existing `device_id`.
   - **Side effects:** creates a session (replacing this device's prior session if any); sets `last_login`; issues an access token + refresh credential (cookie in prod, body in dev).
   - *Failure — `AUTH_CREDENTIALS_INVALID`:* inline non-specific "invalid username or password" under the form (never reveal which field or that the account is locked).
   - *Failure — `AUTH_DEVICE_LIMIT_REACHED`:* blocking dialog — "You're signed in on the maximum number of devices"; offer to continue to the Session management screen. A backup code sent with this login is not spent; the same code works on the retry.
   - **Routing:** if `data.must_change_password` is `true`, go to the **First login — forced password change** flow; else if `data.mfa_enrollment_required` is `true`, go to **Superadmin mandatory MFA**. The server refuses everything else until those are done, so there is no home screen to show yet.
2. **Current-user load** — after login, hydrate the signed-in user →
   `GET /api/v1/auth/me/` (`authenticate.user.me`)
   - **Requires state:** a valid access token.
   - **Side effects:** none.
   - *Failure — `AUTHENTICATION_REQUIRED`:* redirect back to the Login screen.
3. **Any screen** — any staff call answering `AUTH_PASSWORD_CHANGE_REQUIRED` (403) → the Forced password change screen; `AUTH_MFA_ENROLLMENT_REQUIRED` (403) → the Forced MFA enrollment screen. Applies to every module's endpoints, not only this app's.

## Flow: First login — forced password change

- **Actor:** A newly provisioned or admin-reset user
- **Goal:** Replace the temporary password before gaining normal access.
- **Entry point:** Login screen → Forced password change screen

**Steps:**

1. **Login screen** — sign in with the temporary password →
   `POST /api/v1/auth/login/` (`authenticate.session.login`)
   - **Requires state:** account active; temporary password valid.
   - **Side effects:** returns `must_change_password: true`; the frontend routes to the Forced password change screen instead of the home area. Until the change, the server answers every staff endpoint except `GET me/`, `logout/` and `password/change/` with `AUTH_PASSWORD_CHANGE_REQUIRED` (403).
   - *Failure — `AUTH_CREDENTIALS_INVALID`:* inline form error (as above).
2. **Forced password change screen** — submit temporary password + new password →
   `POST /api/v1/auth/password/change/` (`authenticate.user.change_password`)
   - **Requires state:** a valid access token (open at both credential gates; this is how `must_change_password` is cleared).
   - **Side effects:** clears `must_change_password`; **revokes ALL sessions** — the user must sign in again.
   - *Failure — `AUTH_PASSWORD_INCORRECT`:* inline error on the current-password field.
   - *Failure — `AUTH_PASSWORD_WEAK`:* inline errors on the new-password field from `error.details.new_password`.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* too many password checks this hour (shared with the MFA and email-change forms); show "try again later" using `Retry-After`.
3. **Login screen** — sign in again with the new password → `POST /api/v1/auth/login/` (`authenticate.session.login`) (see the sign-in flow).
4. **Superadmin only** — the new login returns `mfa_enrollment_required: true` → continue with **Superadmin mandatory MFA**. An admin lands on the home area.

## Flow: Stay signed in and sign out

- **Actor:** Any signed-in staff user
- **Goal:** Keep the short-lived access token fresh, then end the session.
- **Entry point:** Any authenticated screen

**Steps:**

1. **Any authenticated screen** — when a protected call returns 401, silently rotate →
   `POST /api/v1/auth/refresh/` (`authenticate.session.refresh`)
   - **Requires state:** a currently-active session whose refresh credential the client holds (cookie in prod; stored token in dev); not past idle (12h) / absolute (7d, counted from sign-in and never extended by a refresh) limits.
   - **Side effects:** issues a new access token and rotates the refresh credential; the old refresh token is retired.
   - *Failure — `AUTH_REFRESH_INVALID`:* redirect to the Login screen.
   - *Failure — `AUTH_REFRESH_REUSED`:* the device family was revoked (possible token theft) — redirect to the Login screen and surface a "you were signed out for security" notice.
2. **Any authenticated screen** — sign out →
   `POST /api/v1/auth/logout/` (`authenticate.session.logout`)
   - **Requires state:** a valid access token.
   - **Side effects:** revokes the current session; clears the refresh cookie (prod).
   - *Failure — `AUTHENTICATION_REQUIRED`:* treat as already signed out; go to the Login screen.

## Flow: Enroll and use MFA

- **Actor:** Any signed-in staff user
- **Goal:** Protect the account with an authenticator app.
- **Entry point:** Security settings screen

**Steps:**

1. **Security settings screen** — ask for the current password, then start enrollment →
   `POST /api/v1/auth/mfa/enroll/` (`authenticate.mfa.enroll`) with `current_password`
   - **Requires state:** a valid access token; `must_change_password` false; MFA not already active.
   - **Side effects:** creates a pending TOTP device; returns `secret` + `otpauth_url` once.
   - *Failure — `AUTH_PASSWORD_INCORRECT`:* inline error on the password field; nothing was created.
   - *Failure — `AUTH_MFA_ALREADY_ENROLLED`:* MFA already on — skip to a "manage MFA" view.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* too many password checks this hour; "try again later".
2. **Security settings screen** — render `otpauth_url` as a QR, user scans, submits a code →
   `POST /api/v1/auth/mfa/verify/` (`authenticate.mfa.verify`)
   - **Requires state:** a pending enrollment from step 1.
   - **Side effects:** activates MFA; returns ten `backup_codes` once — show a "save these" step before leaving the screen; **signs out the user's other devices** (this one stays signed in); emails an "authenticator added" notice to a verified address **(cross-app: notifications)**. All future logins require `otp_code` or a `backup_code`.
   - *Failure — `AUTH_MFA_INVALID`:* wrong/expired code — prompt to re-enter.
3. **Login screen (next sign-in)** — submit username/password/`device_id` →
   `POST /api/v1/auth/login/` (`authenticate.session.login`) returns `AUTH_MFA_REQUIRED`; resubmit with `otp_code`, or — via "Use a backup code" — with `backup_code`.
   - **Side effects:** a backup code is spent (only when the login succeeds — not on `AUTH_DEVICE_LIMIT_REACHED`); the verified address is told how many remain **(cross-app: notifications)**.
   - *Failure — `AUTH_MFA_INVALID`:* wrong/expired code, or a used backup code — prompt again.
   - *Failure — `AUTH_MFA_LOCKED` (429):* five wrong codes in 15 minutes — stop prompting; "try again in 15 minutes".
4. **Security settings screen** — show how many backup codes are left →
   `GET /api/v1/auth/mfa/backup-codes/` (`authenticate.mfa.backup_codes_status`); "Create new codes" asks for the password and a live authenticator code →
   `POST /api/v1/auth/mfa/backup-codes/` (`authenticate.mfa.backup_codes_regenerate`)
   - **Side effects:** the old set stops working; the new ten are shown once; a notice is emailed **(cross-app: notifications)**.
   - *Failure — `AUTH_MFA_INVALID`:* wrong code (a backup code is refused here). *`AUTH_PASSWORD_INCORRECT`*, *`AUTH_MFA_LOCKED`*: as named.

## Flow: Superadmin mandatory MFA

- **Actor:** Superadmin
- **Goal:** Satisfy the mandatory-MFA requirement before normal use.
- **Entry point:** Login screen → Forced MFA enrollment screen

**Steps:**

1. **Login screen** — after the forced password change, sign in →
   `POST /api/v1/auth/login/` (`authenticate.session.login`) returns `data.mfa_enrollment_required = true`.
   - **Side effects:** frontend routes to the Forced MFA enrollment screen instead of home. Until enrolment, the server answers every staff endpoint except `GET me/`, `logout/`, `password/change/`, `mfa/enroll/` and `mfa/verify/` with `AUTH_MFA_ENROLLMENT_REQUIRED` (403).
2. **Forced MFA enrollment screen** — confirm the password, enroll, then confirm a code →
   `POST /api/v1/auth/mfa/enroll/` (`authenticate.mfa.enroll`) with `current_password`, then `POST /api/v1/auth/mfa/verify/` (`authenticate.mfa.verify`) with `code`.
   - **Side effects:** `mfa_enrollment_required` becomes false and the same session reaches the whole API at once (no re-login); the ten backup codes are shown once; other devices are signed out.
   - *Failure — `AUTH_PASSWORD_INCORRECT`* (enroll) / *`AUTH_MFA_INVALID`* (verify): as in **Enroll and use MFA**.
   - Note: `POST /api/v1/auth/mfa/disable/` (`authenticate.mfa.disable`) is refused for superadmins (`AUTH_MFA_MANDATORY`). A lost authenticator is covered by a backup code at login; with none left, recovery is the `reset_superadmin_mfa` deployment command (operator/CLI, not an API).

## Flow: Provision a subordinate account

- **Actor:** Superadmin only (creates admins). An Admin receives `403 PERMISSION_DENIED` from every endpoint in this flow. Every one declares `requires_superadmin`, so hide the flow for an admin session by reading the flag, not a hardcoded rule.
- **Goal:** Create the next-tier account and hand off a temporary password.
- **Entry point:** Account management screen

**Steps:**

1. **Account management screen** — open the create form →
   `GET /api/v1/auth/users/` (`authenticate.user.list`) to show existing accounts.
2. **Create account form** — submit username + one-tier-below `authority_type` →
   `POST /api/v1/auth/users/` (`authenticate.user.create`)
   - **Requires state:** a superadmin session; `authority_type` is `admin`.
   - **Side effects:** account created `must_change_password`; `temporary_password` returned once. An `email` is held as `pending_email` and its owner is sent a verification link **(cross-app: notifications)**; show it as "unverified" until then.
   - *Failure — `AUTH_INVALID_AUTHORITY`:* the chosen tier isn't creatable by you.
   - *Failure — `AUTH_USERNAME_TAKEN`:* choose another username.
   - *Failure — `AUTH_EMAIL_TAKEN`:* another account uses that email.
   - *Failure — `AUTH_PASSWORD_WEAK`:* a password typed into the form failed the strength rules — show `error.details.password` under the field, or leave it empty to have one generated.
3. Deliver the temp password out-of-band; the user then follows the **First login — forced password change** flow.

## Flow: Recover or secure a subordinate

- **Actor:** Superadmin only (an Admin gets `403 PERMISSION_DENIED` on every step)
- **Goal:** Resolve a lost password, lost authenticator, or compromised account.
- **Entry point:** Account detail screen

**Steps:**

1. **Account detail screen** — load the account and its state →
   `GET /api/v1/auth/users/<id>/` (`authenticate.user.read`).
   - *Failure — `PERMISSION_DENIED` (403):* the session is not the superadmin. Hide the screen.
   - *Failure — `AUTH_USER_NOT_FOUND` (404):* the id is not an admin account (another superadmin, yourself, or deleted). Show not-found.
2. **Account detail screen** — pick a remedy:
   - Lost password → the admin can use **Forgot password** themselves if their email is verified and they have an authenticator; otherwise `POST /api/v1/auth/users/<id>/reset-password/` (`authenticate.user.reset_password`) → `temporary_password` once; sessions revoked.
   - Change their email → `PATCH /api/v1/auth/users/<id>/` (`authenticate.user.update`) with `email` → held as pending until the admin opens the verification link; `AUTH_EMAIL_TAKEN` (409) if in use.
   - Restore after a "this wasn't me" block → `POST /api/v1/auth/users/<id>/restore/` once satisfied (the block reason says so).
   - Lost authenticator → `POST /api/v1/auth/users/<id>/reset-mfa/` (`authenticate.user.reset_mfa`) → MFA removed; sessions revoked.
   - Compromise → `POST /api/v1/auth/users/<id>/block/` (`authenticate.user.block`); later `POST /api/v1/auth/users/<id>/restore/` (`authenticate.user.restore`).
3. **Optional review** — `GET /api/v1/auth/users/<id>/events/` (`authenticate.user.list_events`) and `GET /api/v1/auth/users/<id>/sessions/` (`authenticate.user.list_sessions`); force sign-out via `POST /api/v1/auth/users/<id>/sessions/revoke/` (`authenticate.user.revoke_sessions`).

## Flow: Edit my own details

- **Actor:** Any signed-in user (superadmin or admin)
- **Goal:** Change my display name, full name, phone, or email.
- **Entry point:** Settings → My account → My details

**Steps:**

1. **My details** — prefill the form →
   `GET /api/v1/auth/me/` (`authenticate.user.me`).
2. **My details** — save the changed fields →
   `PATCH /api/v1/auth/me/` (`authenticate.user.update_self`). Include `current_password` only when the email changed.
   - **Requires state:** a valid session.
   - **Side effects:** an `account_updated` event with you as actor and subject **(cross-app: audit)**. Sessions are not affected. A new email is **not applied yet**: it shows as `pending_email` with a "check your inbox" note, a verification link goes to it, and a verified old address gets a "this wasn't me" notice **(cross-app: notifications)**.
   - *Failure — `AUTH_PASSWORD_INCORRECT` (400):* the email changed and the password was missing or wrong. Show a password field and resubmit.
   - *Failure — `AUTH_EMAIL_TAKEN` (409):* another account uses that address.
   - *Failure — `VALIDATION_ERROR` (400):* show `error.details` inline.
3. **My details** — re-render from the returned User. When `email_verified` is false or `pending_email` is set, offer "Resend verification email" →
   `POST /api/v1/auth/me/email/verify/resend/` (`authenticate.email.resend_verification`) → 202.
   - *Failure — `AUTH_EMAIL_NOTHING_TO_VERIFY`:* hide the button.

## Flow: Forgot password

- **Actor:** A signed-out staff user whose email is verified and who has an authenticator
- **Goal:** Choose a new password without the superadmin.
- **Entry point:** Login screen → "Forgot password?"

**Steps:**

1. **Forgot password screen** — submit a username or email →
   `POST /api/v1/auth/password/reset/` (`authenticate.password.reset_request`)
   - **Requires state:** none.
   - **Side effects:** always 202 with the same message; an eligible account is emailed a link within seconds **(cross-app: notifications)**. Show "If that account can be recovered by email, a link is on its way" and nothing else.
   - *Failure — `RATE_LIMIT_EXCEEDED`:* "Too many requests; try again later".
2. **Reset password screen** (`/reset-password#token=…`) — read and clear the fragment, then submit a new password →
   `POST /api/v1/auth/password/reset/confirm/` (`authenticate.password.reset_confirm`)
   - **Requires state:** a live link (30 minutes, single use).
   - **Side effects:** password set; every device signed out; a "password changed" notice emailed **(cross-app: notifications)**.
   - *Failure — `AUTH_PASSWORD_WEAK`:* inline errors; the same link can be retried.
   - *Failure — `AUTH_TOKEN_INVALID`:* "This link no longer works" with a button back to step 1.
3. **Login screen** — sign in with the new password and the authenticator or a backup code (see Enroll and use MFA, step 3).
   - No email ever arrives: the account has no verified email or no authenticator — ask the superadmin (Recover or secure a subordinate).

## Flow: Verify an email address

- **Actor:** The owner of a new or unverified staff email
- **Goal:** Prove the address, so it can receive security mail and be used to reset.
- **Entry point:** The verification email → Verify email screen (`/verify-email#token=…`)

**Steps:**

1. **Verify email screen** — read and clear the fragment, then confirm →
   `POST /api/v1/auth/email/verify/` (`authenticate.email.verify`)
   - **Requires state:** a live link (24 hours) for the account's pending or unverified address. Works signed in or out.
   - **Side effects:** a pending address becomes the account's email, verified.
   - *Failure — `AUTH_TOKEN_INVALID`:* expired or superseded — sign in and use "Resend verification email".
   - *Failure — `AUTH_EMAIL_TAKEN`:* another account took the address meanwhile — pick another.

## Flow: "This wasn't me"

- **Actor:** The holder of a staff account's previous, verified address
- **Goal:** Undo an email change they did not make.
- **Entry point:** The change notice → Revert email screen (`/revert-email#token=…`)

**Steps:**

1. **Revert email screen** — explain the effect ("puts this address back and blocks the account until the store owner reviews it"), then on confirm →
   `POST /api/v1/auth/email/revert/` (`authenticate.email.revert`)
   - **Requires state:** a live revert link (7 days); it still works after a password change.
   - **Side effects:** previous address restored; account blocked; every device signed out. The superadmin restores it from Recover or secure a subordinate.
   - *Failure — `AUTH_TOKEN_INVALID`:* already used or expired — contact the store owner.

## Flow: Manage my own devices

- **Actor:** Any signed-in user
- **Goal:** Review active devices and sign specific ones (or all others) out.
- **Entry point:** My sessions screen

**Steps:**

1. **My sessions screen** — list signed-in devices (live sessions only; an expired one drops off by itself) →
   `GET /api/v1/auth/sessions/` (`authenticate.session.list`).
2. **My sessions screen** — revoke one, all-others, or all →
   `POST /api/v1/auth/sessions/revoke/` (`authenticate.session.revoke`) with `{ session_id }` or `{ others_only: true }` or empty.
   - **Side effects:** selected sessions end; recorded in the account's activity. Revoking the current one (all, or its own `session_id`) clears the refresh cookie and requires re-login; revoking other devices leaves this one signed in.
   - *Failure — `AUTH_SESSION_NOT_FOUND`:* the `session_id` isn't yours.

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `authenticate.session.login` | `POST /api/v1/auth/login/` | Sign in; First login; Stay signed in; Enroll and use MFA; Forgot password | Public; `otp_code` or `backup_code`; `AUTH_MFA_LOCKED` |
| `authenticate.session.refresh` | `POST /api/v1/auth/refresh/` | Stay signed in and sign out | Public (credential is the refresh token) |
| `authenticate.session.logout` | `POST /api/v1/auth/logout/` | Stay signed in and sign out | Open at both gates |
| `authenticate.user.me` | `GET /api/v1/auth/me/` | Sign in and load the current user; Edit my own details | Open at both gates |
| `authenticate.user.update_self` | `PATCH /api/v1/auth/me/` | Edit my own details | Email change needs `current_password`; new email waits as `pending_email` |
| `authenticate.user.change_password` | `POST /api/v1/auth/password/change/` | First login — forced password change | Also used for voluntary change; revokes all sessions; open at both gates |
| `authenticate.mfa.enroll` | `POST /api/v1/auth/mfa/enroll/` | Enroll MFA; Superadmin mandatory MFA | Needs `current_password`; returns secret + otpauth URL once; open at the MFA gate |
| `authenticate.mfa.verify` | `POST /api/v1/auth/mfa/verify/` | Enroll MFA; Superadmin mandatory MFA | Activates MFA; returns ten backup codes once; signs out other devices; open at the MFA gate |
| `authenticate.mfa.disable` | `POST /api/v1/auth/mfa/disable/` | Disable MFA | Not permitted for superadmin; deletes backup codes; revokes all sessions |
| `authenticate.mfa.backup_codes_status` | `GET /api/v1/auth/mfa/backup-codes/` | Enroll and use MFA | `{ remaining }` only |
| `authenticate.mfa.backup_codes_regenerate` | `POST /api/v1/auth/mfa/backup-codes/` | Enroll and use MFA | Password + live authenticator code |
| `authenticate.password.reset_request` | `POST /api/v1/auth/password/reset/` | Forgot password | Public; always 202 |
| `authenticate.password.reset_confirm` | `POST /api/v1/auth/password/reset/confirm/` | Forgot password | Public; token from the link fragment |
| `authenticate.email.verify` | `POST /api/v1/auth/email/verify/` | Verify an email address | Public |
| `authenticate.email.revert` | `POST /api/v1/auth/email/revert/` | "This wasn't me" | Public; blocks the account |
| `authenticate.email.resend_verification` | `POST /api/v1/auth/me/email/verify/resend/` | Edit my own details | 202 |
| `authenticate.user.list` | `GET /api/v1/auth/users/` | Provision a subordinate; Manage a subordinate | Paginated; superadmin only (all `users/*` rows are) |
| `authenticate.user.create` | `POST /api/v1/auth/users/` | Provision a subordinate | Returns temp password once; email held as pending |
| `authenticate.user.read` | `GET /api/v1/auth/users/<id>/` | Manage a subordinate | |
| `authenticate.user.update` | `PATCH /api/v1/auth/users/<id>/` | Manage a subordinate | Profile fields only; email held as pending |
| `authenticate.user.block` | `POST /api/v1/auth/users/<id>/block/` | Recover/secure a subordinate | Revokes all sessions |
| `authenticate.user.restore` | `POST /api/v1/auth/users/<id>/restore/` | Recover/secure a subordinate | |
| `authenticate.user.reset_password` | `POST /api/v1/auth/users/<id>/reset-password/` | Recover/secure a subordinate | Temp password once; revokes sessions |
| `authenticate.user.reset_mfa` | `POST /api/v1/auth/users/<id>/reset-mfa/` | Recover/secure a subordinate | Removes MFA; revokes sessions |
| `authenticate.user.list_sessions` | `GET /api/v1/auth/users/<id>/sessions/` | Review a subordinate | |
| `authenticate.user.revoke_sessions` | `POST /api/v1/auth/users/<id>/sessions/revoke/` | Review a subordinate | One or all |
| `authenticate.user.list_events` | `GET /api/v1/auth/users/<id>/events/` | Review a subordinate | Paginated; auth-activity review |
| `authenticate.session.list` | `GET /api/v1/auth/sessions/` | Manage my own devices | |
| `authenticate.session.revoke` | `POST /api/v1/auth/sessions/revoke/` | Manage my own devices | One / others / all |

## Cross-app dependencies

- **This app references (outbound):** **notifications** — every email named above (reset and verification links, the "this wasn't me" notice, security notices) is queued in its outbox and sent by its worker; no notifications endpoint is called from these flows.
- **Referenced by other apps (inbound):** none yet — future apps will depend on a valid session (access token) issued here, but no other app's flow file references these endpoints today.

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- MFA with backup codes, email recovery and verified email shipped 2026-09-26 (ROADMAP.md §17 Phase 2).
- Whether a voluntary password change should keep the current session alive instead of revoking all sessions is unresolved; Phase 1 revokes all. The same open question applies to MFA disable.
