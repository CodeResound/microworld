# Security — Authenticate

**Owner app:** `authenticate`
**Version:** 1.7.1
**Status:** Active
**Created:** 2026-07-22

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-07-22 | AI (Claude Opus 4.8) | Initial security notes — Phase 1 foundation |
| 1.1.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 2 MFA — TOTP section (§9), placement/secret/mandatory/recovery |
| 1.2.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 3 — inline authority-hierarchy authorization (§10), enumeration-safe targeting, session-invalidating admin actions |
| 1.3.0 | 2026-08-17 | AI (Claude Fable 5) | §11: /admin/ OTP-gated via OTPAdminSite + OTPMiddleware; password hash excluded from the user form (was readonly-rendered). Security audit S3. Old §11 renumbered §12 |
| 1.3.1 | 2026-09-26 | AI (Claude Opus 5.5) | §2 transport: stated the actual cookie attributes (`SameSite=Lax`, host-only, path-scoped) and why no CSRF token is required |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 2: §1 session age by `auth_time`; §9 backup codes and the shared second-factor limit; new §13 (email recovery), §14 (verified staff email and the revert link), §15 (credential events) |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | §10: account management gated by `require_superadmin` before any lookup (uniform 403 for an admin; the 404 rule now applies to a superadmin's out-of-tier targets only); self-profile edit via `PATCH /me/` with a password check on email change; block reason visible to administrators only |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | §1 `OptionalStaffJWTAuthentication` for public routes that show staff a little more (inventory's media streams) |
| 1.6.1 | 2026-09-27 | AI (Claude Opus 5.5) | §6: only live sessions count toward the device limit; a refused refresh's revocation now commits (`DEBUG_HISTORY.md` 2026-09-27) |
| 1.7.0 | 2026-09-27 | AI (Claude Opus 5.5) | Owner-approved auth hardening (`DEBUG_HISTORY.md` 2026-09-27): §1 and §5 the forced password change and §9 superadmin MFA enrolment are enforced server-side on every staff endpoint (were reported only); §9 enrolment needs the current password and signs out other sessions; §8 per-user limit on password re-checks; §3 axes locks the (username, IP) pair and the IP, never the username alone |
| 1.7.1 | 2026-09-27 | AI (Claude Opus 5.5) | Concurrency fixes (`DEBUG_HISTORY.md` 2026-09-27): §6 and §9 the `UserSecurityState` row lock is the per-user mutex, so neither the device cap nor the second-factor limit can be beaten by parallel requests; §9 a device-limit refusal no longer spends the backup code; §10 account creation strength-checks a supplied password; §6 revoking other devices keeps the caller's refresh cookie, and self-revocation is audited |

---

## §1 Session-bound JWT (immediate revocation)

Access tokens are short-lived (15 min) signed JWTs carrying a session id (`sid`),
`authority_type`, and `must_change_password`. A valid signature is **not**
sufficient: `SessionBoundJWTAuthentication` re-loads the `AuthSession` on every
request and rejects it (401) if the session is revoked/expired, the account is
inactive (blocked), the token's authority no longer matches the user, or the
password was changed after the session's credentials were proven (`password_changed_at > session.auth_time`). `auth_time` is set at login and copied unchanged through refresh rotation, and refresh applies the same test. Comparing against the rotated row's `created_at` instead would let a refresh that committed just after a reset (whose `revoke_all_user_sessions` could not see the new row) mint a session that outlives the reset; `auth_time` makes such a session dead on arrival. Rows from before 2026-09-26 have no `auth_time` and fall back to `created_at`.
This makes blocking, logout, session revocation, and password change take effect
immediately regardless of the token's remaining lifetime. The signing algorithm is
pinned server-side (`HS256`); an incoming token's `alg` header is never trusted, and
`iss`/`aud` are validated on decode.

After those checks the same class enforces the two **credential gates** (§5, §9): a session
whose account still has `must_change_password`, or a superadmin session with no confirmed
authenticator, is refused with 403 (`AUTH_PASSWORD_CHANGE_REQUIRED`, then
`AUTH_MFA_ENROLLMENT_REQUIRED`) on every endpoint that does not declare the step in
`allowed_during_credential_setup`. Enforcing it in the authenticator, not per view, covers
every staff endpoint of every app, including ones written later, and fails shut: a view that
declares nothing is closed. The confirmed-device fact rides on the session query as an
`Exists` subquery, so the check adds no query.

`OptionalStaffJWTAuthentication` is the same check for a **public** route that shows a
staff session a little more (inventory's image and logo streams, which let staff preview
unpublished media). A token that passes every test above authenticates the staff user.
Any token that fails (a customer's, an expired or revoked one, garbage) makes the request
anonymous instead of answering 401: the caller gets the public answer and learns nothing
about why its token was not accepted. A session held at a credential gate is anonymous here
too (no 403): it gets the public answer and no staff preview. Public routes that show everyone the same thing
declare no authentication class at all.

## §2 Refresh tokens — opaque, hashed, rotated, reuse-detected

The refresh credential is an opaque 48-byte URL-safe random token, never a JWT.
Only its SHA-256 hash is stored (`AuthSession.refresh_token_hash`), so a database
leak does not expose reusable credentials. Every refresh rotates the token: a new
session row is created in the same `family_id` with `previous_session` set, and the
presented token's row is retired. Presenting a **retired** token (reuse) revokes the
entire `family_id` — the standard mitigation for a stolen/copied refresh token.
Transport: in staging and production, an `HttpOnly; Secure; SameSite=Lax` cookie scoped
to `Path=/api/v1/auth/` with no `Domain` (host-only). It is never readable by JS and never in
local storage. In development it travels in the response body instead. `Lax` is the CSRF defence for
the refresh endpoint: a cross-site page cannot make the browser attach the cookie to a `POST`,
so the endpoint needs no CSRF token. The cost is that the frontend must be same-site with the API.

## §3 Brute-force lockout — django-axes

`django-axes` is the sole failed-attempt counter (there is deliberately no
`failed_login_count` field). Login routes credential checks through
`django.contrib.auth.authenticate()` so axes observes every attempt, including
`/admin/login/`. `AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"], "ip_address"]`:
five failures lock the `(username, ip_address)` pair, and five failures from one IP across
any usernames lock that IP. A username is **never** locked by itself. Until 2026-09-27 the
setting read `["username", "ip_address"]`, which axes 8 treats as two independent lockouts,
so five wrong passwords from anywhere locked the account everywhere: anyone could keep any
account, the superadmin's included, out of the store by failing five times every cool-off.
The pair stops guessing against one account from one place; the IP-alone lock stops one
source spraying many usernames. The cost is that a distributed attack is capped only by the
throttles (§8), not by a lockout; that is preferred to handing every attacker a switch that
locks out the owner. `AxesMiddleware` is the last middleware and
`AxesStandaloneBackend` precedes `ModelBackend`. On lockout the backend raises
`PermissionDenied`, `authenticate()` returns `None`, and the service returns the
generic `AUTH_CREDENTIALS_INVALID`.

## §4 Anti-enumeration and uniform errors

Login never reveals whether the username exists, the password was wrong, the account
is blocked, or the account is locked — all return the identical
`AUTH_CREDENTIALS_INVALID` (401). `ModelBackend` runs a constant-time dummy hash for
unknown users, so response timing does not leak account existence. **Deliberate
tension:** account lockout is enforced but never signaled to the caller — preserving
non-enumeration is prioritized over telling a legitimate user they are locked out.

## §5 Password hashing

Argon2id (`Argon2PasswordHasher`, argon2-cffi backend) is the primary hasher; PBKDF2
variants remain as fallback verifiers so legacy hashes still validate and upgrade on
next login. New/reset accounts carry `must_change_password=true` and receive only a
temporary password that must be replaced on first login. The server enforces this (since
2026-09-27; before, the flag was only reported to the client): while it is set, every staff
endpoint answers `AUTH_PASSWORD_CHANGE_REQUIRED` (403) except `GET me/`, `logout/` and
`password/change/` (§1). A temporary password therefore opens nothing but the screen that
replaces it. The flag is read from `UserSecurityState` on each request, not from the token's
`must_change_password` claim. Strength is enforced by
Django's configured validators (min length 12, common-password, numeric, similarity).

## §6 Device limits

Login requires a client-supplied stable `device_id`. At most one active session per
`(user, device_id)` (DB unique constraint, `condition=is_active=True`) and at most
`AUTH_MAX_ACTIVE_DEVICES` (3) live sessions per user (enforced in the service inside
`atomic()`, serialized per user on the `UserSecurityState` row lock — locking only the
existing session rows, as before 2026-09-27, locked nothing on a first login, so two logins
at once both passed the count, or collided on the per-device constraint as a 500). Re-login on a known device replaces that
device's session; a new device beyond the cap is rejected (`AUTH_DEVICE_LIMIT_REACHED`,
409) rather than silently evicting another device. Only live sessions — unrevoked and
within both expiries — count: an expired row stays `is_active` until something revokes
it, and until 2026-09-27 such rows filled the cap until every new device was refused.
A refresh that finds its session expired, its user blocked, or its `auth_time` older
than the last password change revokes the session and commits that revocation before
answering `AUTH_REFRESH_INVALID` (it was rolled back by the raise until 2026-09-27).
A user revoking their own sessions (`sessions/revoke/`) loses the refresh cookie only when
the calling session is among those revoked; revoking other devices leaves this one able to
refresh (until 2026-09-27 the cookie was cleared every time). Every self-revocation writes
`session_revoked` (`reason=self_revoked`, counts only), as the administrative one does.

## §7 Secret handling and audit

Passwords, temporary passwords, password hashes, JWTs, refresh tokens/hashes, and
(future) MFA secrets are never logged, never placed in `AuthEvent` rows, and never
returned in API responses. `AuthEvent` is an append-only audit log (its `delete()`
raises `ImmutabilityError`); it records actor, subject, outcome, reason category, IP,
user agent, and device id — but no secret material. Login failures are audited even
for unknown usernames (via `subject_username`), yet the caller still receives only the
generic error.

## §8 Rate limiting

Beyond axes' stateful lockout, DRF scoped throttles cap burst rate before credentials
are checked: `auth_login_ip` (per-IP), `auth_login_user` (per submitted username), and
`auth_refresh` (per-IP). These return `RATE_LIMIT_EXCEEDED` (429).

Axes watches only the login form, so the endpoints that re-check the current password on an
already signed-in session were an unlimited password oracle for anyone holding a stolen
session (until 2026-09-27). They now share `auth_password_check`, 10/hour **per user**:
`password/change`, `mfa/enroll`, `mfa/disable`, backup-code regeneration, and `PATCH me/`
when the body carries `email` or `current_password` (a name or phone edit checks no password
and is not counted; `GET`s never are). One shared bucket, so spreading guesses across the
five buys nothing. Every request counts, right password or wrong: the throttle runs before
the view, and legitimate use is a handful a year.

## §9 MFA (TOTP)

TOTP MFA is provided by `django-otp` (`TOTPDevice`); the authenticate service verifies
codes directly (no `OTPMiddleware`). Key properties:

- **Login placement:** the `otp_code` is checked only AFTER a correct password, so MFA
  status never leaks to an attacker without valid credentials. A correct password with
  MFA enabled and no/invalid code returns `AUTH_MFA_REQUIRED`/`AUTH_MFA_INVALID` — both
  reachable only post-password.
- **Enrollment:** `mfa/enroll` requires the current password (since 2026-09-27: a session
  alone must not bind an attacker's authenticator to the account, after which the attacker
  holds the second factor), creates an unconfirmed device and returns the secret + otpauth
  URL exactly once; `mfa/verify` confirms it with a live code. The secret is never returned
  again, never logged, and never placed in an `AuthEvent`. Confirming signs out every other
  session of the account (`revoked_reason=mfa_change`) and keeps the one that proved the new
  factor: sessions opened on a password alone do not outlive the second factor's arrival. The
  `mfa_enabled` event records how many were revoked; the "authenticator added" notice goes to
  a verified address as before.
- **Secret at rest:** stored by django-otp's own model (DB-level protection). No app-level
  field encryption is added; the concept's "or otherwise strongly protected at rest" is
  met by database protection. Recorded as an accepted decision, not an oversight.
- **Mandatory for superadmin:** `mfa_enrollment_required` is derived (`superadmin` AND not
  enrolled) and surfaced on login/`me`; superadmins cannot self-disable MFA
  (`AUTH_MFA_MANDATORY`). The server enforces enrolment (since 2026-09-27; before, only
  frontends did): once the password gate (§5) is clear, a superadmin session with no confirmed
  authenticator gets `AUTH_MFA_ENROLLMENT_REQUIRED` (403) on every staff endpoint except
  `GET me/`, `logout/`, `password/change/`, `mfa/enroll/` and `mfa/verify/` (§1). A superadmin
  whose MFA was reset by `reset_superadmin_mfa` is held at the same gate until they re-enrol.
- **Backup codes** (revision 2026-09-26). Ten per set, 10 base32 characters (50 bits),
  shown once at enrollment or regeneration. Stored in this app's `MfaBackupCode` as
  HMAC-SHA256 under a **dedicated** `MFA_BACKUP_CODE_KEY` (required in staging and
  production) with a `key_id`: rotating `SECRET_KEY` for JWT reasons never silently voids
  every set, and a database dump alone cannot brute-force 50 bits offline. Changing
  `MFA_BACKUP_CODE_KEY_ID` retires every set explicitly. django-otp's `otp_static` was
  rejected: it stores codes in plain text and its device would satisfy `OTPAdminSite`, so a
  backup code would open `/admin/`. A code is spent by a conditional update (single use under
  a race), audited with the count left, and announced to the verified address. Codes are
  accepted **only at login** — never to disable MFA or to regenerate the set, so losing the
  authenticator cannot become a self-renewing bypass.
- **One second-factor limit.** Authenticator and backup-code failures (login, disable,
  regenerate) share a database counter on `UserSecurityState`: five in a 15-minute window lock
  the step for 15 minutes (`AUTH_MFA_LOCKED`, `mfa_locked` event). The lock check, the code
  check and the count run under one `select_for_update` on that row, so parallel attempts are
  served one at a time (until 2026-09-27 the lock was read unlocked, and each request in a
  simultaneous wave got a guess). At login the same transaction then issues the session; a
  device-limit refusal rolls the second factor back, so it never costs a backup code. The per-username login throttle lives in the
  cache, which is per-process unless shared, so it cannot be the only guard on a 6-digit
  space. A password reset deliberately does not clear this lock: an inbox would otherwise
  buy fresh guesses.
- **Recovery.** A lost authenticator is covered by a backup code; with neither, a
  non-superadmin is reset by the superadmin, and a superadmin by the `reset_superadmin_mfa`
  deployment command. Disabling or resetting MFA deletes the backup codes and revokes all
  sessions (`revoked_reason=mfa_change`).
- **Replay protection:** django-otp's `verify_token` enforces the TOTP step counter, so a
  code cannot be reused within its window.

## §10 Authorization — inline authority hierarchy (Phase 3)

Cross-user account and session management is authorized by a strict, one-tier-deep
hierarchy enforced in the service layer (there is NO permission-key engine in the
request path yet — that remains a separate, separately-approved effort per `CLAUDE.md`
§9):

- Superadmin manages **admins**; an admin manages no one. Nobody manages a superadmin
  via the API (recovery is the deployment commands).
- **All account provisioning therefore sits with superadmin.** That is the intended posture
  after the `staff` tier was removed on 2026-08-18, not a gap: the store owner holds
  superadmin and issues one admin login per person, so no admin can create, block, or
  password-reset a colleague — and no shared login exists for the audit log to attribute
  an action to the wrong person.
- **The authority check comes first.** Every `users/*` handler calls
  `core.permissions.require_superadmin` before resolving the target or validating the body.
  An admin therefore gets the same `403 PERMISSION_DENIED` whether the target exists or not.
  Before 2026-09-26 an admin got 404 on `users/<id>/*`, which was just as uninformative but
  disagreed with the registry and with the 403 on `users/`. The eleven keys declare
  `requires_superadmin`, and `core/policy_engine/tests/test_superadmin_enforcement.py`
  fails if a flagged route admits an admin.
- For the superadmin, the target is resolved through `get_managed_target`, which returns the
  account only if it is in the managed tier (admins). Another superadmin, self, or an id
  that does not exist all yield the **same** `AUTH_USER_NOT_FOUND` (404), so the response
  does not reveal which of those it was.
- **Self-service edits** go through `PATCH /me/`, not `users/<id>/`. Names and phone need
  only the session. Changing `email` also needs the current password, because the email is
  where the account can be reached, so a stolen session alone must not be able to redirect
  it. A refused attempt is recorded as `account_updated` with `success=false`.
- **Block reasons are administrator-only.** `blocked_reason` appears on the `users/*` read
  shape and never on `me`/`login`, so what the owner wrote about an account is not shown to
  that account's holder.
- `create` additionally checks that the requested `authority_type` equals the tier the
  caller manages (`AUTH_INVALID_AUTHORITY`, 403), and runs a supplied password through the
  same strength validators as the administrative reset (`AUTH_PASSWORD_WEAK`, 400; until
  2026-09-27 a supplied password was not checked at all).
- **Session-invalidating side effects:** block, administrative password reset, and MFA
  reset each revoke ALL of the target's sessions immediately (the session-bound auth in §1
  makes this effective on the next request). Account creation forces a password change at
  first login.
- Every management action writes an `AuthEvent` with the acting `actor` and the `subject`,
  so cross-user actions are always attributable (the concept's accountability requirement).

## §11 Django admin — OTP-gated, no service-layer side door

Since 2026-08-17 (pre-production security audit, finding S3) `/admin/` is served by
`django_otp.admin.OTPAdminSite` (swapped in `core.apps.CoreConfig.ready()`, backed by
`OTPMiddleware` in `MIDDLEWARE`): admin login requires a **verified TOTP device** in the
same session, so the password-only side door around the API's MFA mandate is closed. An
account with no confirmed device cannot enter the admin at all — fail closed; enrol via
the API's MFA endpoints first. This narrows the earlier posture (§13 field hardening only)
where any `is_staff` password login was admitted.

The admin remains a read surface: accounts cannot be created, authority/staff/active
flags are read-only, `email`/`email_verified_at`/`pending_email` and the second-factor
limit fields are read-only (2026-09-26 — an address set or "verified" here would own the
account's reset path with no link, notice or audit), backup codes and email tokens are
not registered at all, and the password hash is **excluded** from the user form outright —
it earlier sat in `readonly_fields`, which still renders the value. Admin sessions are
still Django sessions, not `AuthSession` rows — they remain outside the API's server-side
revocation model, which is why the OTP gate and the read-only surface both matter.
Tested in `core/tests/test_admin_otp.py` and `tests/test_admin_hardening.py`.

## §12 Deferred (later phases)

The permission-key request-path engine (a `permissions` app + `RequiresPermission` DRF
class) is not built — authorization is the inline hierarchy above. A standalone central
`audit` app is deferred until its concept file exists; authentication activity is
reviewable per-account via `GET /users/<id>/events/` over this app's own `AuthEvent` rows.

## §13 Password reset by email (revision 2026-09-26)

- **Only for accounts where an inbox alone is not enough.** A link is emailed only to an
  active account whose current `email` is verified and that has a confirmed authenticator.
  The next login still needs the authenticator or a backup code, so control of the mailbox
  never takes over a staff account by itself. Accounts without MFA are reset by the
  superadmin or the deployment commands.
- **No enumeration.** `password/reset/` inserts a `RecoveryRequest` (notifications) and an
  `AuthEvent` holding only an HMAC of the identifier, then answers 202 — the same work and
  body for a known username, a known email, and nonsense. The notifications worker resolves
  the request later. Throttles (20/hour per IP, 5/hour per identifier) run before any lookup
  and count unknown identifiers exactly like known ones. The worker's per-recipient cap (5
  security mails an hour) drops excess silently; it never becomes a per-account 429.
- **No stored secret.** The link token is created by the renderer when the worker sends the
  email; only its SHA-256 is kept (`UserToken`). The outbox row holds no body. Neither a
  database read nor a backup yields a usable link.
- **Binding.** A reset token is bound to the account's verified `email` and to
  `password_changed_at`; a new link replaces the old one; it is consumed by a conditional
  update, once. It is presented only in a POST body taken from the URL fragment, so
  prefetching scanners and server logs never see or spend it.
- **Effects.** New password (strength rules), `password_changed_at`, `must_change_password`
  cleared, every session revoked, every other link killed, axes cleared **for the username
  only** (never the IP, which other users share), a notice to the address, an audit event.
- **Links are built from `ADMIN_PORTAL_BASE_URL`**, never the request's `Host`, and
  production refuses a non-https value.

## §14 Verified, unique staff email (revision 2026-09-26)

- `email` is lowercased and unique when set (`uniq_user_email_ci`, a partial unique index on
  `lower(email)`); the migration refuses to run over case-insensitive duplicates.
- A new or changed address never overwrites the current one. It waits in `pending_email`,
  which receives only its verification link, and becomes `email` when that link is opened.
  The superadmin can propose an address for an admin but cannot mark it verified.
- When the current address is verified, it gets a notice with a 7-day **revert link**.
  Reverting restores the address and blocks the account for superadmin review. Revert
  tokens are not bound to the password epoch and survive credential events: an attacker
  who changed the address and then reset the password must not be able to cancel the
  owner's way back. A blocked superadmin is restored by `reset_superadmin_password`.
- Changing email through `PATCH /me/` still requires the current password (a stolen access
  token alone cannot redirect the account).
- Staff can learn through `AUTH_EMAIL_TAKEN` that another staff account uses an address.
  Accepted: only signed-in staff and the superadmin can ask, and the staff population is
  small and known to each other.

## §15 Credential events

A password change or reset, an administrative reset, a verified email change, a block, and
an MFA disable or reset each delete every reset and verification token of the account and
cancel any such email still queued (so the worker cannot mint a fresh link after the
event). Revert tokens and plain notices are kept. Notices ("password changed",
"authenticator added/removed", "backup code used", "new backup codes", "account blocked")
go only to a verified address, carry fixed subjects with no user-supplied text, and contain
no link.
