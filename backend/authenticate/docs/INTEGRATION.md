# Integration — Authenticate

**Owner app:** `authenticate`
**Version:** 1.7.2
**Status:** Active
**Created:** 2026-07-22

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-07-22 | AI (Claude Opus 4.8) | Initial contract — Phase 1 (login, refresh, logout, me, change password) |
| 1.1.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 2 MFA — mfa/enroll·verify·disable, login `otp_code`, `mfa_enabled`/`mfa_enrollment_required` |
| 1.2.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 3 — account management (users CRUD, block/restore, admin password/MFA reset), own + admin session management, per-account auth-activity review |
| 1.3.0 | 2026-07-25 | AI (Claude Opus 4.8) | **Breaking:** English-only names — dropped the `_np`/`_romanized` columns and renamed `_en` fields to bare (User `full_name`). Taken in place on `/api/v1/`; see the iterations log 20260725_0037 |
| 1.4.0 | 2026-08-18 | AI (Claude Opus 5) | **Breaking:** the `staff` authority tier is removed. `authority_type` is now `superadmin` \| `admin`; an admin manages no one and gets 403 from every `users/*` endpoint; `authority_type: "staff"` on create is a 400, not a 403. Taken in place on `/api/v1/` (no consumer exists yet); `audit` events from before this date may still carry `actor_type: "staff"` |
| 1.4.1 | 2026-09-26 | AI (Claude Opus 5.5) | §3 Refresh credential: the real cookie contract (`SameSite=Lax`, host-only, path, CORS allowlist), how a browser app calls `refresh/` (credentials included, empty body, no CSRF token) and the same-site requirement; §9 records that cross-site deployment is not supported |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | **Breaking for admin sessions only:** every `users/*` endpoint now answers an admin with `403 PERMISSION_DENIED` before any lookup (was `404 AUTH_USER_NOT_FOUND` on `users/<id>/*`), and all eleven declare `requires_superadmin`. New `PATCH /me/` (`authenticate.user.update_self`): anyone edits their own display name, full name and phone, and their email with the current password. New **AccountAdmin** read shape on `users/*` adds `blocked_at`/`blocked_reason`. Resolves admin-portal requests 1.2, 1.3, 1.6, 1.7 |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | Email recovery and backup codes (ROADMAP.md §17 Phase 2). New: `password/reset/`, `password/reset/confirm/`, `email/verify/`, `email/revert/`, `me/email/verify/resend/`, `mfa/backup-codes/` (GET/POST). Login accepts `backup_code`; `AUTH_MFA_LOCKED` (429). `mfa/verify` returns `backup_codes`. **Behavior change:** an email set through `PATCH me`, `POST users/` or `PATCH users/<id>/` is held in `pending_email` until verified, and `email` no longer changes at once; `AUTH_EMAIL_TAKEN` (409). User gains `email_verified`, `pending_email`. §19.5 consumer-review fixes folded in |
| 1.6.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fixes, no shape change: the device limit and both `sessions` lists count only live sessions (an expired one no longer holds a slot or shows as signed in); a refused `refresh` revokes its session; a bad `username` on `POST users/` and a malformed body on `login`/`password/reset/` answer `VALIDATION_ERROR` (400) instead of a 500 |
| 1.7.0 | 2026-09-27 | AI (Claude Opus 5.5) | **Behavior change (security hardening, owner-approved):** the two credential states are now enforced by the server, not only reported. While `must_change_password` is `true`, every staff endpoint in every module answers `403 AUTH_PASSWORD_CHANGE_REQUIRED` except `GET me`, `logout` and `password/change`; then, for a superadmin with no confirmed authenticator, `403 AUTH_MFA_ENROLLMENT_REQUIRED` except those three plus `mfa/enroll` and `mfa/verify` (§3). `mfa/enroll` now requires `current_password`. `mfa/verify` signs out the user's other sessions. `password/change`, `PATCH me` with an email, `mfa/enroll`, `mfa/disable` and backup-codes POST share a 10/hour per-user limit (§3 Throttling). Login lockout no longer locks a username by itself (§7 Session) |
| 1.7.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fixes (`DEBUG_HISTORY.md` 2026-09-27, audit batch 2): `sessions/revoke` clears the refresh cookie only when the calling session was revoked (revoking other devices no longer strands this one) and writes `session_revoked`; `POST users/` refuses a weak supplied `password` with `AUTH_PASSWORD_WEAK` (400, `error.details.password`); a login refused with `AUTH_DEVICE_LIMIT_REACHED` no longer spends the backup code it carried; the second-factor limit and the device limit now hold against requests sent at the same moment |
| 1.7.2 | 2026-09-27 | AI (Claude Opus 5.5) | §2 `core` row names the shared auth primitives (`core.security`, `core.network.submitted_text`) this module now uses instead of its own copies. Internal refactor: no endpoint, shape, behaviour or error-code change |

---

## 1. Module

- **Name:** Authenticate — platform identity: who is calling and at what authority level. Issues session-bound JWT access tokens and revocable device sessions.
- **Base path:** `/api/v1/auth/`
- **Auth:** `login`, `refresh`, and the four emailed-link endpoints (`password/reset/`, `password/reset/confirm/`, `email/verify/`, `email/revert/`) are public. Everything else requires a Bearer access token. Self-service endpoints (`logout`, `me`, `password/change`, `mfa/*`, own `sessions/*`) act on your own account. Every signed-in endpoint, in this module and in every other staff module, is also behind the two credential gates (§3 Auth failures): a temporary password must be changed, and a superadmin must enrol an authenticator, before anything else answers. Account-management endpoints (`users/*`) are **superadmin-only**. Each one declares `requires_superadmin: true` in the policy registry, and an admin is refused with `403 PERMISSION_DENIED` on every one of them, before any lookup or validation. There is no registration or invitation flow: accounts are provisioned by superadmin (superadmin bootstrap → admin). Forgot-password exists **only** for an active account with a verified email and a confirmed authenticator (§7 Recovery).

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, exception handler, `BaseModel`, Nepali text helpers, `core.permissions.require_superadmin` (the `users/*` gate), the shared auth primitives (`core.security`: refresh and emailed-link token generation and hashing, session lifetimes, the password-epoch check; `core.network.submitted_text`: the per-username and per-identifier throttle keys) | Responses lose the `{ success, message, data, meta }` shape; models fail to import |
| `django-axes` | framework | Sole brute-force lockout counter; login routes through `django.contrib.auth.authenticate()` so axes observes attempts | Repeated wrong passwords are never throttled/locked at the account level |
| `rest_framework_simplejwt` | framework | Signs/verifies the access JWT | No access token can be issued or validated; every protected call returns 401 |
| `argon2-cffi` | framework | Argon2id password hashing (primary hasher) | Passwords fall back to PBKDF2; below the app's security target |
| `django-otp` | framework | Stores the TOTP secret (`TOTPDevice`) and verifies authenticator codes | MFA enrollment/verification and the login MFA step cannot function |
| `notifications` | service call | Every email this module causes (reset links, verification links, the "this wasn't me" notice, security notices) is queued in the notifications outbox and sent by its worker; this module registers the renderers that create each link at send time | No email is ever sent: reset and verification links never arrive, so recovery by email and verifying an address are impossible; everything else works |
| `audit` | service call | `record_auth_event` also emits each event to the central audit log (federated, best-effort) | Auth events stop appearing in the central `/api/v1/audit/` log; this app's own `AuthEvent` log and its `/users/<id>/events/` endpoint are unaffected (the emit is best-effort and never breaks auth) |

**Note for consumers:** this app authenticates and sizes authority (`superadmin`/`admin`); it does NOT authorize access to business resources. Its own account management is superadmin-only, enforced in each view by `core.permissions.require_superadmin`. There is no application-level permission-key engine in the request path yet.

## 3. Conventions

- **Response:** project envelope — `{ success: true, message, data, meta }`. See `core/docs/INTEGRATION.md` §3.
- **Error:** `{ success: false, error: { code, message, details }, meta }`.

```json
{ "success": true, "message": "Login successful.", "data": { "access": "<jwt>", "must_change_password": false, "user": { "…full User model — see §4…": "" } }, "meta": {} }
```

```json
{ "success": false, "error": { "code": "AUTH_CREDENTIALS_INVALID", "message": "Invalid username or password.", "details": {} }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) when no/invalid access token. `403` appears with five codes:
  - `AUTH_PASSWORD_CHANGE_REQUIRED`: the account still has a temporary password (`must_change_password: true`). Checked on every signed-in request to every staff endpoint in every module, before the endpoint's own checks.
  - `AUTH_MFA_ENROLLMENT_REQUIRED`: a superadmin with no confirmed authenticator (`mfa_enrollment_required: true`). Checked the same way, and only once the password gate is clear.
  - `PERMISSION_DENIED`: an admin calling any `users/*` endpoint. The target's existence never changes this answer.
  - `AUTH_INVALID_AUTHORITY`: creating an `authority_type` you may not create.
  - `AUTH_MFA_MANDATORY`: a superadmin trying to disable MFA.
- **Credential gates — what a client must do.** The session stays valid (the token works, nothing is revoked); the server just refuses everything except the endpoints that finish the step or leave:
  - Open during `AUTH_PASSWORD_CHANGE_REQUIRED`: `GET /me/`, `POST /logout/`, `POST /password/change/`. `refresh/` is public and keeps working.
  - Open during `AUTH_MFA_ENROLLMENT_REQUIRED`: the same three, plus `POST /mfa/enroll/` and `POST /mfa/verify/` (which returns the backup codes; no other call is needed to finish).
  - Read `must_change_password` and `mfa_enrollment_required` from `login` (or `GET /me/`) and route straight to the matching screen; treat either 403 code on any other call as "send the user to that screen". Order: password change first (it signs out every session, so log in again), then MFA enrolment. After `mfa/verify` the same session carries on with no re-login.
  - `PATCH /me/`, `sessions/*`, backup codes and `me/email/verify/resend/` are closed at both gates. Public endpoints (no `Authorization` needed) are unaffected, and public image routes that show staff a draft simply treat a gated session as anonymous.

  A superadmin addressing an account outside their tier (another superadmin, or an id that does not exist) gets `AUTH_USER_NOT_FOUND` (404). Session-revocation/expiry surface as `AUTHENTICATION_REQUIRED` (401) on the next protected call.
- **Access token:** short-lived (15 min) Bearer JWT sent as `Authorization: Bearer <access>`. It carries a session id; the server re-validates the session on every request, so blocking/logout/password-change take effect immediately regardless of token lifetime.
- **Refresh credential:** opaque, NOT a JWT. Where it travels depends on the environment:
  - **Development:** returned in the response body as `data.refresh`, and sent back in the `refresh/` request body.
  - **Staging and production:** set as a cookie, never placed in the body: `microworld_refresh`, with `Secure; HttpOnly; SameSite=Lax; Path=/api/v1/auth/`. No `Domain` attribute is set, so the cookie belongs to the API's exact host. JavaScript can never read it.
  - **Calling `refresh/` from a browser app:** `POST /api/v1/auth/refresh/` with credentials included (`fetch(..., { credentials: "include" })` or axios `withCredentials: true`) and an empty body. The server reads the cookie and ignores any `refresh` field in the body. No CSRF token is needed: the auth endpoints use no cookie-session authentication, so Django's CSRF check does not apply to them.
  - **Origin rules:** the app's origin must be listed in the deployment's `CORS_ALLOWED_ORIGINS` (credentials are allowed for listed origins only). Because of `SameSite=Lax`, the browser sends the cookie on these `fetch` calls **only when the app and the API are the same site**, meaning they share a registrable domain (e.g. `admin.example.com` and `api.example.com`). A cross-site app never gets its cookie sent back, and `refresh/` answers `AUTH_REFRESH_INVALID` (401, "No refresh credential supplied."). Serving the app from another site would need a deployment settings change that is not available today (§9 `Gaps`).
  - A rejected refresh (reuse detected, expired, revoked) also clears the cookie. Treat any 401 from `refresh/` as "log in again".
- **Device binding:** `login` requires a client-generated stable `device_id` — an opaque string up to 255 chars (a UUID is recommended but not server-validated; any stable non-empty string works). Persist one per browser/device. One active session per device; a user may hold at most 3 active devices concurrently. `device_name` is an optional free-text label up to 255 chars (returned in the Session read shape).
- **HTTP status:** successes are `200` EXCEPT account creation (`POST /users/`), which returns `201`, and `password/reset/` and `me/email/verify/resend/`, which return `202`. `mfa/enroll` is `200` (not 201). Error statuses are given per endpoint below.
- **Backup codes:** ten single-use codes shaped `xxxxx-xxxxx` (letters a–z and digits 2–7), shown once when MFA is confirmed or regenerated. At `login` send one as `backup_code` in place of `otp_code`; case, spaces and the dash are ignored. They are not accepted by `mfa/disable` or by regenerate.
- **Second-factor limit:** five wrong codes (authenticator or backup) within 15 minutes, counted together across `login`, `mfa/disable` and backup-code regenerate (not `mfa/verify`, which confirms a new device), lock the second factor for 15 minutes: `AUTH_MFA_LOCKED` (429, no `Retry-After`), even for a right code. A password reset does not lift it.
- **Emailed links:** reset, verify and revert links open the admin portal (the deployment's configured admin-portal base URL) at `/reset-password#token=…`, `/verify-email#token=…` and `/revert-email#token=…` (the host is the deployment's admin-portal URL). The token is in the **fragment**, so it never reaches a server log. The page must read it, clear it from the address bar (`history.replaceState`), load no third-party scripts on those pages, send no referrer (`Referrer-Policy: no-referrer`), and POST it to the matching endpoint. Opening a link changes nothing; only the POST does. Links are single-use: reset 30 minutes, verify 24 hours, revert 7 days. The three paths must be real path routes: an app using a hash router (`#/...`) cannot also receive `#token=` and needs those three routes outside it.
- **MFA codes:** the authenticator code is a 6-digit numeric TOTP (30-second period, replay-protected — a code cannot be reused within its window). **Field-name split (by design):** `login` takes it as `otp_code`; `mfa/verify` and `mfa/disable` take it as `code`. Same value, different field name per endpoint — send the right key. `AUTH_MFA_INVALID` is `401` at `login` (an authentication failure) but `400` at `mfa/verify`/`mfa/disable` (bad input on an already-authenticated request) — branch on the code string, not the status alone.
- **One-step vs two-step MFA login:** you may send `otp_code` on the FIRST `login` and succeed in one call. The two-step form (login → `AUTH_MFA_REQUIRED` → resend with `otp_code`) is what happens when you omit it; both are valid. Note each `login` attempt (including an MFA reject and each wrong-code retry) counts toward the per-username login throttle — a wrong `otp_code` does NOT count toward the django-axes account lockout (that tracks passwords), but rapid retries can hit `RATE_LIMIT_EXCEEDED` (429).
- **Empty `data`:** wherever an endpoint is said to return empty `data`, it is `{}` — never `null`. `message` strings are human-readable and not contractual.
- **Throttling:** `login` — 20/min per IP and 10/min per username (a body that is not a JSON object, or a `username`/`identifier` that is not text, gets `VALIDATION_ERROR` (400) and is not counted per name); `refresh` — 60/min per IP; `password/reset/` — 20/hour per IP and 5/hour per submitted identifier (counted whether or not the account exists); `password/reset/confirm/`, `email/verify/`, `email/revert/` — 20/min per IP; `me/email/verify/resend/` — 5/hour per user; the endpoints that re-check your current password (`password/change`, `PATCH me` when the body has `email` or `current_password`, `mfa/enroll`, `mfa/disable`, backup-codes POST) — 10/hour per user, **shared** across all five and counted whether the password was right or wrong (`GET me` and backup-codes GET are not counted). Exceeding a limit returns `RATE_LIMIT_EXCEEDED` (429) with a `Retry-After` header (seconds); the thresholds themselves are not exposed. This is separate from the django-axes account lockout (which returns the uniform `AUTH_CREDENTIALS_INVALID`, never 429) and from the second-factor lock (`AUTH_MFA_LOCKED`, 429 **without** `Retry-After`: it lifts 15 minutes after the fifth wrong code).
- **Pagination:** applies to `GET /users/` and `GET /users/<id>/events/` — `?page=` / `?page_size=` (default 20, max 100); the paginated envelope carries `meta.count/page/page_size/next/previous` (see `core/docs/INTEGRATION.md` §3). Other list responses (`GET /sessions/`, `GET /users/<id>/sessions/`) are a bare `data` array with `meta: {}` and return **active sessions only**. `events` are ordered newest-first.
- **IDs:** UUID strings. **Times:** ISO 8601, UTC, `Z`-suffixed. **`details`:** the error `details` object is `{}` for every failure here except: password strength — `password/change` and `password/reset/confirm/` → `{ "new_password": [...] }`, `users/<id>/reset-password/` → `{ "password": [...] }`; `PATCH me` with a missing or wrong password → `{ "current_password": [...] }`; `AUTH_EMAIL_TAKEN` → `{ "email": [...] }`; and field-shape validation, which uses the global `VALIDATION_ERROR` (400) with per-field messages in `details`.
- **List/search/filter/order params:** none (audit `events` and session lists have no filters; events are newest-first).

## 4. Models

**User** — `{ id:uuid, username:string, authority_type:string[enum], display_name:string, full_name:string, email:string, email_verified:bool, pending_email:string, phone:string, is_active:bool, must_change_password:bool, mfa_enabled:bool, mfa_enrollment_required:bool, last_login:string|null, created_at:string }`
- Returned in FULL by both `login` (nested under `data.user`) and `me`; the two return the identical User object. Only `display_name`, `full_name`, `email` and `phone` can be edited, through `PATCH /me/`. `must_change_password` is `true` on a freshly provisioned/reset account and until the first password change; while it is, the server refuses the staff API with `AUTH_PASSWORD_CHANGE_REQUIRED` (§3). `mfa_enabled` is `true` once a TOTP device is confirmed. `mfa_enrollment_required` is `true` for a superadmin who has not yet enrolled MFA (mandatory); while it is, the server refuses the staff API with `AUTH_MFA_ENROLLMENT_REQUIRED` (§3). `email` is the current address (lowercase, may be empty); `email_verified` is `true` once it was proven by a link — only a verified address receives security mail or can be used to reset. `pending_email` is a proposed new address waiting for verification (empty when none); it replaces `email` only when its link is opened. All timestamps are ISO 8601 UTC (`Z`); `last_login` is `null` before the first login.

**AccountAdmin** — User plus `{ blocked_at:string|null, blocked_reason:string|null }`
- The read shape of the account-management endpoints (`users/*` list, create, read, update). `blocked_at` and `blocked_reason` are set while the account is blocked and `null` otherwise. `blocked_reason` is the full text given to `block`; the copy in AuthEvent `reason` is cut at 100 characters. Never returned by `me` or `login`.

**MFA enrollment** — `{ secret:string(base32), otpauth_url:string }`
- Returned ONCE by `mfa/enroll`. `secret` is the base32 TOTP secret for manual entry. `otpauth_url` is a standard `otpauth://totp/<issuer>:<username>?secret=<base32>&issuer=<issuer>&algorithm=SHA1&digits=6&period=30` URI to render as a QR code (issuer defaults to `Microworld`, SHA1 / 6 digits / 30s — the standard TOTP defaults). The secret is never returned again after enrollment.

**Backup codes** — `{ backup_codes: [string × 10] }`
- Returned by `mfa/verify` and by backup-code regenerate, once. Show them with a "save these" prompt; they are never returned again. `GET mfa/backup-codes/` returns only `{ remaining:int }`.

**Session tokens** — `{ access:string(jwt), refresh?:string(opaque), must_change_password:bool, mfa_enrollment_required:bool }`
- Returned by `login`. `refresh/` returns only `{ access, must_change_password }` (+ `refresh` in development), without `mfa_enrollment_required`.
- `refresh` appears in the body only in development; in production it is a cookie and absent from the body. `access` is always in the body. `must_change_password` and `mfa_enrollment_required` here always equal the User object's fields.

**Session** — `{ id:uuid, device_id:string, device_name:string, ip_address:string|null, user_agent:string, is_active:bool, revoked_reason:string[enum], revoked_at:string|null, last_used_at:string, idle_expires_at:string, expires_at:string, created_at:string }`
- Returned by the own-session list (`GET /sessions/`) and the admin per-account session list (`GET /users/<id>/sessions/`). Never includes the refresh token or its hash.

**AuthEvent** — `{ id:uuid, event_type:string[enum], actor_username:string|null, subject_username:string, success:bool, reason:string, ip_address:string|null, device_id:string, created_at:string }`
- Returned by `GET /users/<id>/events/`. Append-only audit; never contains secrets.

**Account create/reset result** — `{ user?:User, temporary_password?:string }`
- `POST /users/` returns `{ user, temporary_password? }`; `POST /users/<id>/reset-password/` returns `{ temporary_password? }`. `temporary_password` is present ONLY when the server generated it (i.e. no `password` was supplied) and is shown once — the account must change it at next login.

### Worked examples

`GET /me/` → **User** (as `data`):

```json
{
  "id": "6f1c2e2a-9b7e-4d3a-8c2f-1a2b3c4d5e6f",
  "username": "ramesh.admin",
  "authority_type": "admin",
  "display_name": "Ramesh Shrestha",
  "full_name": "Ramesh Shrestha",
  "email": "ramesh@example.com",
  "email_verified": true,
  "pending_email": "",
  "phone": "",
  "is_active": true,
  "must_change_password": false,
  "mfa_enabled": true,
  "mfa_enrollment_required": false,
  "last_login": "2026-07-22T09:20:00Z",
  "created_at": "2026-07-22T09:15:00Z"
}
```

`POST /login/` → `data`:

```json
{
  "access": "<jwt>",
  "must_change_password": true,
  "mfa_enrollment_required": false,
  "refresh": "<opaque-dev-only>",
  "user": {
    "id": "6f1c2e2a-9b7e-4d3a-8c2f-1a2b3c4d5e6f",
    "username": "ramesh.admin",
    "authority_type": "admin",
    "display_name": "Ramesh Shrestha",
    "full_name": "Ramesh Shrestha",
    "email": "ramesh@example.com",
    "email_verified": false,
    "pending_email": "",
    "phone": "",
    "is_active": true,
    "must_change_password": true,
    "mfa_enabled": false,
    "mfa_enrollment_required": false,
    "last_login": null,
    "created_at": "2026-07-22T09:15:00Z"
  }
}
```

## 5. Enums

- `User.authority_type`: `superadmin` | `admin` (a `staff` value was removed 2026-08-18; `audit` events from before that date may still carry it)
- `Session.revoked_reason`: `logout` | `password_change` | `replaced_same_device` | `rotated` | `rotated_reuse` | `device_limit` | `blocked` | `admin_revoked` | `mfa_change` — empty string `""` on an active (non-revoked) session.
- `AuthEvent.event_type`: `superadmin_bootstrap` | `login_success` | `login_failure` | `forced_password_change` | `password_change` | `logout` | `session_refreshed` | `session_revoked` | `account_created` | `account_updated` | `account_blocked` | `account_restored` | `admin_password_reset` | `mfa_enabled` | `mfa_disabled` | `mfa_verification_failure` | `mfa_reset` | `password_reset_requested` | `password_reset` | `email_change_requested` | `email_verified` | `email_change_reverted` | `backup_codes_issued` | `backup_code_used` | `mfa_locked`

## 6. Dependency order

- A `session` needs a `User` that was provisioned by a higher authority (external to the API in Phase 1: `bootstrap_superadmin` command creates the first superadmin).
- `refresh`, `logout`, `me`, `password change`, and all `mfa/*` endpoints need an active `session` (call `login` first).
- Every other signed-in endpoint (here and in every staff module) needs `must_change_password: false`, and for a superadmin a confirmed authenticator (§3 Credential gates). `mfa/enroll` itself needs `must_change_password: false`.
- `mfa/verify` needs a pending `mfa/enroll`; `mfa/disable` and backup-codes POST need a confirmed (enrolled) device (backup-codes GET works without one and answers `{ remaining: 0 }`).
- A reset link needs an account with a verified `email` and a confirmed authenticator; `email/verify` needs a link sent to `pending_email` (or to an unverified `email`); `email/revert` needs a change notice sent to a previously verified address.
- Account management: `user.list` needs a session; `user.read`/`create` need `user.list`; `update`/`block`/`restore`/`reset-password`/`reset-mfa`/`sessions`/`events` need `user.read`; `sessions/revoke` needs `user.list_sessions`. Own-session `revoke` needs `session.list`.
- **Start here:** obtain credentials out-of-band, then `POST /login/` with a `device_id`.

## 7. Endpoints

### Session — `/api/v1/auth/`

**Use it when:** signing a user in, keeping them signed in, and signing them out.

**Methods:**
- `POST /api/v1/auth/login/` (`authenticate.session.login`)
- `POST /api/v1/auth/refresh/` (`authenticate.session.refresh`)
- `POST /api/v1/auth/logout/` (`authenticate.session.logout`)

**Send (login):**
- `username` (string, required)
- `password` (string, required)
- `device_id` (string, required — stable per-device UUID)
- `device_name` (string, optional)
- `otp_code` (string, optional — required only when the account has MFA enabled; see the MFA login flow in §8)
- `backup_code` (string, optional — used instead of `otp_code` when the authenticator is unavailable)

**Send (refresh):**
- `refresh` (string) — development only; in production the cookie is used and the body is empty

**Send (logout):** none (uses the access token + its session)

**Returns:** `login` → Session tokens + nested `user`; `refresh` → `{ access, must_change_password }` (+ rotated refresh via body/cookie); `logout` → empty `data`.

**Requires state:**
- `login`: the target account exists and is active (not blocked); neither the `(username, ip)` pair nor the IP is locked out (five failures from one IP lock that pair, and five across any usernames lock that IP; a username alone is never locked, so failures elsewhere cannot lock you out); fewer than 3 other devices with a live session (not revoked, within the idle and absolute expiry — an expired session holds no slot) unless re-using an existing `device_id`.
- `refresh`: a currently-active session whose refresh credential you hold; not expired (idle 12h / absolute 7d).
- `logout`: a valid access token. Open at both credential gates.

**Side effects:**
- `login`: creates an `AuthSession`; if the same `device_id` was already active, that prior session is revoked and replaced; sets `last_login`; writes an `AuthEvent`. Using a backup code spends it and emails the account's verified address with the number left `(notifications module)` — only when the login succeeds: a login refused with `AUTH_DEVICE_LIMIT_REACHED` leaves the code unspent, so the same code works once a device slot is free.
- `refresh`: rotates the session (new refresh issued, old one retired; the absolute expiry is carried over, never extended); presenting a retired refresh token revokes the whole device family; a refused session (expired, blocked account, or older than the last password change) is revoked; writes an `AuthEvent`.
- `logout`: revokes the current session; clears the refresh cookie (prod); writes an `AuthEvent`.

**Notes:**
- `login`/`refresh` are throttled (per-IP and, for login, per-username). They and the four emailed-link endpoints (§7 Recovery) are the public endpoints.
- Public endpoints ignore any `Authorization` header: a stale or expired Bearer token sent to them is not an error.
- Login order: password first (`AUTH_CREDENTIALS_INVALID`); then, with MFA on, no code → `AUTH_MFA_REQUIRED`; then the second-factor lock → `AUTH_MFA_LOCKED`; then the code. The lock is never checked before a correct password, so it reveals nothing to someone without it. If both `otp_code` and `backup_code` are sent, `backup_code` is used.
- Login errors are deliberately uniform — the same `AUTH_CREDENTIALS_INVALID` is returned for wrong password, unknown user, blocked account, and lockout (no enumeration).
- Parallel logins of one account are served one at a time from the second-factor check to the new session, so neither limit can be beaten by sending requests together: five wrong codes lock the step even when they arrive at once, and the device cap counts every login in flight.

**Errors:**
- `AUTH_CREDENTIALS_INVALID` (401) — login failed (any reason; uniform).
- `AUTH_MFA_REQUIRED` (401) — password correct but the account has MFA enabled and no `otp_code` was sent; resend `login` with `otp_code`.
- `AUTH_MFA_INVALID` (401) — the supplied `otp_code` is wrong or expired, or `backup_code` is unknown or already used.
- `AUTH_MFA_LOCKED` (429) — too many wrong second-factor codes; wait 15 minutes.
- `AUTH_DEVICE_LIMIT_REACHED` (409) — login from a new device while 3 other devices hold a live session.
- `AUTH_REFRESH_INVALID` (401) — refresh credential missing, unknown, or expired.
- `AUTH_REFRESH_REUSED` (401) — a retired refresh token was replayed; the session family was revoked.

### User — `/api/v1/auth/`

**Use it when:** loading the signed-in user after login, letting them edit their own details (a "My account" screen), and changing their password (including the forced first-login change).

**Methods:**
- `GET /api/v1/auth/me/` (`authenticate.user.me`)
- `PATCH /api/v1/auth/me/` (`authenticate.user.update_self`)
- `POST /api/v1/auth/password/change/` (`authenticate.user.change_password`)

**Send (edit own profile, partial):**
- `display_name` (string, ≤255), `full_name` (string, ≤255), `email` (valid email or empty), `phone` (string, ≤32). Any subset.
- `current_password` (string): required **only when `email` changes** to a different value. Sending the same email again does not need it.
- A new `email` is **not applied at once**: it is stored in `pending_email` and a verification link goes to it; `email` changes only when that link is opened.
- Sending the **current** `email` again cancels a pending change (clears `pending_email`, no password needed).
- An empty `email` (with `current_password`, since it differs) removes the address at once and clears `pending_email`.
- `AUTH_EMAIL_TAKEN` compares against other accounts' current `email` only, not their `pending_email` (that is checked again at verification). When it is returned, **nothing** in the request is saved.
- Any other key (`username`, `authority_type`, ...) is ignored.

**Send (password change):**
- `current_password` (string, required)
- `new_password` (string, required)

**Returns:** `me` (GET and PATCH) → **User** (200); `password change` → empty `data` (200).

**Requires state:**
- All: a valid access token, for any authority, superadmin and admin alike.
- `GET me` and `password change` are open at both credential gates (`password change` is how the user clears `must_change_password`).
- `PATCH me`: `must_change_password: false`, and for a superadmin a confirmed authenticator; otherwise `AUTH_PASSWORD_CHANGE_REQUIRED` / `AUTH_MFA_ENROLLMENT_REQUIRED` (403).

**Side effects:**
- `PATCH me`: updates the given fields (names are Unicode-normalized). A new email goes to `pending_email`, gets a verification link, and — when the current address is verified — the current address gets a notice with a 7-day "this wasn't me" link `(notifications module)`. Writes an `account_updated` AuthEvent with you as both actor and subject. That event is also sent to the central audit log `(audit module)`. A refused email change writes the same event with `success: false`. Sessions are not affected.
- `password change`: replaces the password hash, sets `must_change_password=false` + `password_changed_at`, and **revokes all of the user's sessions** — the client must log in again afterward; clears the refresh cookie (prod); kills any outstanding reset or verification link; emails a "password changed" notice to a verified address `(notifications module)`; writes an `AuthEvent`.

**Notes:**
- After a successful password change every session (including the current one) is invalidated by design; treat a `200` as "now redirect to login".

**Errors:**
- `AUTH_PASSWORD_INCORRECT` (400):
  - on `password change`: `current_password` did not match;
  - on `PATCH me`: the email changed and `current_password` was missing or wrong. `error.details.current_password` is set, and nothing is saved.
- `AUTH_PASSWORD_WEAK` (400) — `new_password` failed strength rules; offending messages are in `error.details.new_password`.
- `AUTH_EMAIL_TAKEN` (409) — `PATCH me` with an email another staff account holds (case-insensitive); `error.details.email`.
- `VALIDATION_ERROR` (400) — `PATCH me` with an invalid email or an over-long field; per-field messages in `error.details`.
- `AUTH_PASSWORD_CHANGE_REQUIRED` / `AUTH_MFA_ENROLLMENT_REQUIRED` (403) — `PATCH me` at a credential gate (§3).
- `RATE_LIMIT_EXCEEDED` (429) — `password change`, or `PATCH me` carrying `email`/`current_password`, past the shared per-user password-check limit (§3 Throttling).

### MFA — `/api/v1/auth/mfa/`

**Use it when:** enrolling an authenticator app, and (for non-superadmins) turning MFA off. Superadmin MFA is mandatory and cannot be disabled here.

**Methods:**
- `POST /api/v1/auth/mfa/enroll/` (`authenticate.mfa.enroll`)
- `POST /api/v1/auth/mfa/verify/` (`authenticate.mfa.verify`)
- `POST /api/v1/auth/mfa/disable/` (`authenticate.mfa.disable`)
- `GET /api/v1/auth/mfa/backup-codes/` (`authenticate.mfa.backup_codes_status`)
- `POST /api/v1/auth/mfa/backup-codes/` (`authenticate.mfa.backup_codes_regenerate`)

**Send (enroll):**
- `current_password` (string, required)

**Send (verify):**
- `code` (string, required — current 6-digit authenticator code)

**Send (disable):**
- `current_password` (string, required)
- `code` (string, required — current authenticator code)

**Send (backup-codes regenerate):**
- `current_password` (string, required)
- `code` (string, required — a live authenticator code; a backup code is refused)

**Returns (all 200):** `enroll` → MFA enrollment `{ secret, otpauth_url }` (see §4); `verify` → Backup codes `{ backup_codes }`; `disable` → empty `data`; backup-codes GET → `{ remaining:int }`; backup-codes POST → Backup codes.

**Requires state:**
- `enroll`: authenticated; `must_change_password: false`; MFA not already confirmed. Open at the MFA enrolment gate.
- `verify`: authenticated; a pending enrollment started by `enroll`. Open at the MFA enrolment gate.
- `disable`: authenticated; past both credential gates; MFA currently enabled; the account is not a superadmin.
- `backup-codes`: authenticated; past both credential gates; MFA enabled (GET answers `{ remaining: 0 }` without MFA).

**Side effects:**
- `enroll`: creates a pending authenticator (replacing any earlier pending one); nothing is active yet.
- `verify`: marks the TOTP device confirmed (MFA now active), issues ten backup codes, **signs out every other session of the user** (`revoked_reason: mfa_change`; the session that called `verify` stays signed in), emails an "authenticator added" notice to a verified address `(notifications module)`; writes `AuthEvent`s. Subsequent logins require `otp_code` or `backup_code`. For a superadmin it clears the MFA enrolment gate at once.
- backup-codes POST: replaces the whole set (the old codes stop working); emails a notice; writes an `AuthEvent`.
- `disable`: deletes the TOTP device and the backup codes, emails a notice, and **revokes all of the user's sessions** (client must log in again); clears the refresh cookie (prod); writes an `AuthEvent`.

**Notes:**
- The `enroll` `secret`/`otpauth_url` are returned only once — re-enrolling generates a new secret and invalidates any prior pending one.
- MFA does not affect the device/session model; the `otp_code` is checked at login only, after the password.
- `verify` does NOT revoke the current session (unlike `disable`/`password change`) — the access token you enrolled with stays valid. Every other device is signed out and must log in again, now with a code.
- Ordering with forced password change: when a freshly provisioned superadmin has both `must_change_password` and `mfa_enrollment_required` true, the password change comes first (it revokes sessions → re-login), then MFA. The server enforces it: `enroll` answers `AUTH_PASSWORD_CHANGE_REQUIRED` (403) until the password is changed.

**Errors:**
- `AUTH_MFA_ALREADY_ENROLLED` (409) — `enroll`/`verify` when MFA is already active.
- `AUTH_MFA_NOT_ENROLLED` (400) — `verify` with no pending enrollment, or `disable` when MFA is off.
- `AUTH_MFA_INVALID` (400) — the `code` is wrong or expired; on backup-codes POST also when a backup code is sent as `code`.
- `AUTH_MFA_LOCKED` (429) — `disable` or backup-codes POST after too many wrong codes.
- `AUTH_MFA_NOT_ENROLLED` (400) — backup-codes POST without MFA.
- `AUTH_MFA_MANDATORY` (403) — a superadmin tried to `disable` mandatory MFA.
- `AUTH_PASSWORD_INCORRECT` (400) — `enroll`, `disable` or backup-codes POST with a wrong `current_password`. On `enroll`, no pending authenticator is created.
- `VALIDATION_ERROR` (400) — `enroll` without `current_password` (`error.details.current_password`), or a missing `code`.
- `AUTH_PASSWORD_CHANGE_REQUIRED` (403) — `enroll`/`verify` while `must_change_password` is `true`; `disable`/backup codes at either gate (or `AUTH_MFA_ENROLLMENT_REQUIRED`).
- `RATE_LIMIT_EXCEEDED` (429) — `enroll`, `disable` or backup-codes POST past the shared per-user password-check limit (§3 Throttling).

### Accounts — `/api/v1/auth/users/`

**Use it when:** a superadmin manages admin accounts. Superadmin manages **admins**. An admin manages no one and receives `403 PERMISSION_DENIED` from every endpoint in this group, so an admin-portal client should not render account management for an admin session. Read that from `requires_superadmin` on the policy registry rather than hardcoding it. Nobody manages a superadmin via the API.

**Methods:**
- `GET /api/v1/auth/users/` (`authenticate.user.list`)
- `POST /api/v1/auth/users/` (`authenticate.user.create`)
- `GET /api/v1/auth/users/<id>/` (`authenticate.user.read`)
- `PATCH /api/v1/auth/users/<id>/` (`authenticate.user.update`)
- `POST /api/v1/auth/users/<id>/block/` (`authenticate.user.block`)
- `POST /api/v1/auth/users/<id>/restore/` (`authenticate.user.restore`)
- `POST /api/v1/auth/users/<id>/reset-password/` (`authenticate.user.reset_password`)
- `POST /api/v1/auth/users/<id>/reset-mfa/` (`authenticate.user.reset_mfa`)
- `GET /api/v1/auth/users/<id>/sessions/` (`authenticate.user.list_sessions`)
- `POST /api/v1/auth/users/<id>/sessions/revoke/` (`authenticate.user.revoke_sessions`)
- `GET /api/v1/auth/users/<id>/events/` (`authenticate.user.list_events`)

**Send (create):**
- `username` (required), `authority_type` (required — must be the tier you manage), `display_name`, `full_name`, `email`, `phone` (optional), `password` (optional — omit to auto-generate a temporary one)

**Send (update):** any of `display_name`, `full_name`, `email`, `phone` (partial). `username`, `authority_type`, and account status are immutable here. An `email` on create or update is held in `pending_email` and sent a verification link; the superadmin cannot mark an address verified — only its owner can, by opening the link.

**Send (block):** `reason` (optional). **Send (reset-password):** `password` (optional — omit to auto-generate). **Send (restore / reset-mfa):** none. **Send (sessions/revoke):** `session_id` (optional — omit to revoke all of the account's sessions).

**Returns:** `list` → paginated list[AccountAdmin]; `create` → Account create result (`{ user: AccountAdmin, temporary_password? }`); `read`/`update` → AccountAdmin; `block`/`restore`/`reset-mfa` → empty `data`; `reset-password` → `{ temporary_password? }`; `sessions` → list[Session]; `sessions/revoke` → `{ revoked:int }`; `events` → paginated list[AuthEvent].

**Requires state:**
- All: a valid access token held by the **superadmin**, past both credential gates (password changed, authenticator confirmed; otherwise `AUTH_PASSWORD_CHANGE_REQUIRED` / `AUTH_MFA_ENROLLMENT_REQUIRED`, 403). Anyone else gets `403 PERMISSION_DENIED` before the target is looked up or the body is validated.
- `users/<id>/*`: the target must be an admin account. Another superadmin, your own id, or an id that does not exist all give `AUTH_USER_NOT_FOUND` (404).
- `create`: `authority_type` must equal the tier the caller manages, which only ever resolves to superadmin→`admin`. Sending `"staff"` is a 400 (`VALIDATION_ERROR`, `details.authority_type`) — the value no longer exists — not a 403.

**Side effects:**
- `create`: creates the account with `must_change_password=true` (a supplied `password` must pass the same strength rules as `reset-password`); an `email` becomes `pending_email` and gets a verification link `(notifications module)`; audit `account_created`.
- `block`: deactivates, records block metadata, revokes all the target's sessions, kills its reset/verification links, emails a notice to a verified address; audit `account_blocked`.
- `restore`: reactivates, clears block metadata; audit `account_restored`.
- `reset-password`: sets a temp password, forces change at next login, revokes all the target's sessions, emails a notice; audit `admin_password_reset`.
- `reset-mfa`: removes the target's TOTP device and backup codes, revokes all its sessions, emails a notice; audit `mfa_reset`.
- `sessions/revoke`: revokes one or all of the target's sessions; audit `session_revoked`.
- `update`: audit `account_updated`; a new email follows the pending-and-verify flow, and a verified old address gets a "this wasn't me" notice. `list`/`read`/`sessions`/`events`: none.

**Notes:**
- **Scope is by tier (type), not ownership.** A superadmin manages *every* admin in the system, not only ones they created. There is no per-creator ownership. (Microworld V1 is a single store.)
- **Self is not manageable here.** A superadmin acting on their own id via `users/<id>/*` gets `AUTH_USER_NOT_FOUND` (404), because you are not "one tier below" yourself. Manage your own account via `PATCH me`, `password/change`, `mfa/*`, and `sessions/*`.
- Pagination applies to `list` and `events` (`?page=`, `?page_size=`); `sessions` returns an unpaginated array of the target's live sessions (not revoked, within the idle and absolute expiry).
- `temporary_password` is present once and only when generated (no `password` supplied) — the key is **absent** otherwise, not null.

**Errors:**
- `PERMISSION_DENIED` (403) — the caller is not the superadmin. Returned on all eleven endpoints, whatever the target.
- `AUTH_USER_NOT_FOUND` (404) — superadmin only: the target is not an admin account (another superadmin, yourself, or no such id).
- `AUTH_INVALID_AUTHORITY` (403) — `create` with an `authority_type` the caller may not create.
- `AUTH_USERNAME_TAKEN` (409) — `create` with an existing username.
- `AUTH_EMAIL_TAKEN` (409) — `create`/`update` with an email another staff account holds.
- `AUTH_PASSWORD_WEAK` (400) — `create` or `reset-password` with a too-weak `password`; messages in `error.details.password`. Nothing is created or changed.
- `AUTH_SESSION_NOT_FOUND` (404) — `sessions/revoke` with a `session_id` not belonging to the target.
- `VALIDATION_ERROR` (400) — malformed input on `create`/`update` (missing `username`/`authority_type`, a `username` breaking the format rule — after trimming and lowercasing: ASCII letters, digits and `. _ -`, starting and ending with a letter or digit — invalid email, etc.); per-field messages in `error.details`.

### Recovery and email links — `/api/v1/auth/`

**Use it when:** the admin portal's "Forgot password?" page, and the three pages emailed links open: reset password, verify email, "this wasn't me". Plus "Resend verification email" on the account screen.

**Methods:**
- `POST /api/v1/auth/password/reset/` (`authenticate.password.reset_request`) — public
- `POST /api/v1/auth/password/reset/confirm/` (`authenticate.password.reset_confirm`) — public
- `POST /api/v1/auth/email/verify/` (`authenticate.email.verify`) — public
- `POST /api/v1/auth/email/revert/` (`authenticate.email.revert`) — public
- `POST /api/v1/auth/me/email/verify/resend/` (`authenticate.email.resend_verification`) — signed in

**Send:**
- reset request: `identifier` (string, required — a username or a staff email)
- reset confirm: `token` (string, from the link fragment), `new_password` (string)
- verify / revert: `token` (string, from the link fragment)
- resend: none

**Returns:** reset request → empty `data` with **202** (always the same body); reset confirm, verify, revert → empty `data` with **200**; resend → `{ email }` (the address the link went to) with **202**. None returns the User: re-fetch `GET /me/` if signed in.

**Requires state:**
- reset request: none. A link is emailed only to an **active** account whose current `email` is **verified** and that has a **confirmed authenticator**; otherwise nothing is sent, and the answer is the same.
- reset confirm: a live reset link. It dies after 30 minutes, after use, when a newer link is sent, and when the password, the email, the MFA setup or the block status changes.
- verify: a live verification link for the account's `pending_email` (or its unverified `email`). A later change of `pending_email` kills the older link.
- revert: a live revert link (7 days) from a change notice. It survives a password change.
- resend: signed in and past both credential gates (§3), with a `pending_email` or an unverified `email`. With both, the link goes to `pending_email`.

**Side effects:**
- reset request: records the request; the notifications worker decides within seconds whether to email a link `(notifications module)`.
- reset confirm: sets the new password, clears `must_change_password`, **signs out every device**, clears the password lockout (not the second-factor lock), kills every other link, emails a "password changed" notice. The next login still asks for the authenticator code or a backup code.
- verify: a pending address becomes the account's `email`, verified; an unverified `email` becomes verified. Sessions are not affected.
- revert: puts the previous address back as `email`, verified (unless another account took it meanwhile, in which case `email` is left as it is), clears `pending_email`, **blocks the account** until the superadmin restores it, and signs out every device. A blocked superadmin can only be restored by a deployment command.
- resend: emails a fresh verification link (the older one stops working).

**Notes:**
- Show the same confirmation after a reset request whatever happens; do not suggest whether the account exists.
- Treat `AUTH_TOKEN_INVALID` as "this link no longer works — ask for a new one".
- Existing staff addresses start unverified (2026-09-26): each person uses resend once to verify, the superadmin first.

**Errors:**
- `AUTH_TOKEN_INVALID` (400) — the link is unknown, used, expired, or no longer matches the account.
- `AUTH_PASSWORD_WEAK` (400) — reset confirm; messages in `error.details.new_password`; the link stays usable.
- `AUTH_EMAIL_TAKEN` (409) — verify: another account took the address meanwhile. The link is not spent and works again if the address is freed.
- `AUTH_EMAIL_NOTHING_TO_VERIFY` (400) — resend with nothing unverified.
- `RATE_LIMIT_EXCEEDED` (429) — see §3 Throttling.

### Own sessions — `/api/v1/auth/sessions/`

**Use it when:** a signed-in user reviews their own devices and signs out specific ones or everywhere.

**Methods:**
- `GET /api/v1/auth/sessions/` (`authenticate.session.list`)
- `POST /api/v1/auth/sessions/revoke/` (`authenticate.session.revoke`)

**Send (revoke):**
- `session_id` (optional — revoke that one), `others_only` (optional bool — revoke all except the current session). Omit both to revoke ALL of your sessions.

**Returns:** `list` → list[Session] (your live sessions: not revoked, within the idle and absolute expiry); `revoke` → `{ revoked:int }`.

**Requires state:** a valid access token past both credential gates (§3).

**Side effects:** `revoke` deactivates the selected sessions and writes a `session_revoked` `AuthEvent`. The refresh cookie (prod) is cleared only when the current session is among those revoked: omitting both fields, or sending the current session's own `session_id`, ends this session — re-login required. `others_only: true`, or the `session_id` of another device, leaves this session and its cookie working.

**Errors:**
- `AUTH_SESSION_NOT_FOUND` (404) — `session_id` is not one of your sessions.

## 8. Flows

**First login after provisioning**
1. Superadmin/admin provisions the account out-of-band; the user receives a temporary password and `must_change_password=true`.
2. `POST /login/` with `device_id` → `data.must_change_password` is `true`; you receive an access token. Route straight to the change-password screen: every other call except `GET /me/` and `logout` answers `AUTH_PASSWORD_CHANGE_REQUIRED` (403).
3. `POST /password/change/` with the temporary password as `current_password` and the new password.
   - On `AUTH_PASSWORD_WEAK` (400): show `error.details.new_password` and retry.
4. All sessions are revoked → send the user back to `POST /login/` with the new password.
5. A superadmin now gets `data.mfa_enrollment_required: true` → continue with **Superadmin mandatory MFA**. An admin is done.

**Steady-state session lifecycle**
1. `POST /login/` (device A) → store access in memory; refresh is a cookie (prod) or `data.refresh` (dev).
2. Use the access token until a protected call returns `AUTHENTICATION_REQUIRED` (401).
3. `POST /refresh/` → new access (+ rotated refresh).
   - On `AUTH_REFRESH_REUSED`/`AUTH_REFRESH_INVALID` (401): the family is gone → `POST /login/` again.
4. `POST /logout/` to end the session on this device.

**Multi-device limit**
1. `login` on devices A, B, C (distinct `device_id`s) → three live sessions.
2. `login` on device D → `AUTH_DEVICE_LIMIT_REACHED` (409).
   - Resolve by `logout` on one device, then retry device D; or re-login on an existing `device_id` (replaces that device's session, no new device slot used). A session past its idle (12h) or absolute (7d) expiry frees its slot by itself.

**Enroll MFA**
1. Ask for the current password, then `POST /mfa/enroll/` with `{ current_password }` → `data.secret` + `data.otpauth_url`; render the URL as a QR code and show the secret for manual entry.
   - On `AUTH_PASSWORD_INCORRECT` (400): ask for the password again.
   - On `AUTH_MFA_ALREADY_ENROLLED` (409): MFA is already on; skip enrollment.
2. `POST /mfa/verify/` with the current authenticator `code` → MFA enabled.
   - On `AUTH_MFA_INVALID` (400): wrong/expired code → retry.
3. The response carries `data.backup_codes` (ten). Show them once with a "save these somewhere safe" step; they are never shown again.
4. Every other device of this user is now signed out; this one stays in. All future logins on this account require `otp_code` (or a `backup_code`).

**Log in with MFA enabled**
1. `POST /login/` with `username`/`password`/`device_id` (no `otp_code`) → `AUTH_MFA_REQUIRED` (401).
2. Re-`POST /login/` with the same fields plus a current `otp_code` → success.
   - On `AUTH_MFA_INVALID` (401): wrong/expired code → prompt again.
   - On `AUTH_MFA_LOCKED` (429): stop prompting; tell the user to wait 15 minutes.
3. No authenticator to hand: offer "Use a backup code" and re-`POST /login/` with `backup_code` instead of `otp_code`. A verified address is emailed how many codes remain.

**Forgot password** (admin portal, signed out)
1. `POST /password/reset/` with `{ identifier }` → 202. Always show "If that account can be recovered by email, a link is on its way."
2. The email opens `/reset-password#token=<t>`. Read and clear the fragment, then `POST /password/reset/confirm/` with `{ token, new_password }` → 200.
   - On `AUTH_PASSWORD_WEAK` (400): show `error.details.new_password`; the same token can be retried.
   - On `AUTH_TOKEN_INVALID` (400): offer to request a new link.
3. Send the user to `POST /login/` with the new password and their authenticator code or a backup code.
   - No email ever arrives: the account has no verified email or no authenticator. The superadmin resets it (`POST /users/<id>/reset-password/`).

**Change your email** (any signed-in user)
1. `PATCH /me/` with `{ email, current_password }` → User with `pending_email` set; `email` is unchanged.
   - On `AUTH_EMAIL_TAKEN` (409): pick another address.
2. The new address receives a link to `/verify-email#token=<t>` → `POST /email/verify/` with `{ token }` → 200; `email` is now the new address, verified.
   - Lost the email: `POST /me/email/verify/resend/` → 202.
3. If the old address was verified, it received a notice with `/revert-email#token=<t>`. If the change was not its owner's doing, `POST /email/revert/` restores it and blocks the account → the superadmin reviews and restores it (`POST /users/<id>/restore/`).

**Superadmin mandatory MFA**
1. Superadmin completes first-login password change, then `login` → `data.mfa_enrollment_required` is `true`. Every staff call except `GET /me/`, `logout`, `password/change`, `mfa/enroll` and `mfa/verify` now answers `AUTH_MFA_ENROLLMENT_REQUIRED` (403).
2. Route to enrollment: `POST /mfa/enroll/` with `{ current_password }` → `POST /mfa/verify/` (the **Enroll MFA** flow).
3. `mfa_enrollment_required` becomes `false` and the same session reaches the whole API; `disable` is refused for superadmin (`AUTH_MFA_MANDATORY`, 403).

**Edit your own details** (any signed-in user)
1. `GET /me/` → prefill the form.
2. `PATCH /me/` with the changed fields. If `email` changed, include `current_password`.
   - `AUTH_PASSWORD_INCORRECT` (400): the email changed and the password was missing or wrong. Ask for it and resubmit.
   - `VALIDATION_ERROR` (400): show `error.details` inline.
3. Re-render from the returned User.

**Provision and hand off a subordinate account** (superadmin creating an admin)
1. `POST /users/` with `{ username, authority_type: "admin" }` (no `password`) → `201` with `data.temporary_password` (shown once).
   - `AUTH_INVALID_AUTHORITY` (403): you tried an `authority_type` you can't create.
   - `AUTH_USERNAME_TAKEN` (409): pick another username.
2. Deliver the temp password to the user out-of-band. They `POST /login/` → `must_change_password: true` → `POST /password/change/` (see the first-login flow).

**Recover a locked-out subordinate**
1. Lost password → `POST /users/<id>/reset-password/` (no body) → `data.temporary_password`; their sessions are revoked.
2. Lost authenticator → `POST /users/<id>/reset-mfa/` → their MFA is removed and sessions revoked; they re-enroll after next login.
3. Compromise → `POST /users/<id>/block/` (revokes all sessions); later `POST /users/<id>/restore/`.

**Review a subordinate's activity / sessions**
1. `GET /users/<id>/events/` (paginated) to review login/lockout/MFA history.
2. `GET /users/<id>/sessions/` to see active devices; `POST /users/<id>/sessions/revoke/` (optionally `{ session_id }`) to sign one or all out.

## 9. Gaps

- **MFA recovery is a backup code or a manager.** A user without authenticator or backup codes is reset by the superadmin (`POST /users/<id>/reset-mfa/`); a superadmin with neither is recovered only by the `reset_superadmin_mfa` deployment command (shell access).
- **Email recovery needs a verified email and an authenticator.** Accounts without MFA (optional for admins) cannot reset by email; the superadmin resets them. Every address that existed before 2026-09-26 starts unverified until its owner opens a verification link.
- **The two credential-gate codes are listed once, here (§3), not on every endpoint of every module.** Any signed-in staff endpoint outside the §3 allow-lists can answer `AUTH_PASSWORD_CHANGE_REQUIRED` or `AUTH_MFA_ENROLLMENT_REQUIRED` (403); other modules' contracts do not repeat them.
- **Email is delivered by a separate worker process** (`notifications` module). If the operator has not configured SMTP or is not running the worker, links never arrive; the API still answers normally.
- **A reverted email change blocks the account**, including a superadmin's. A blocked superadmin is restored only by the `reset_superadmin_password` deployment command.
- **The management hierarchy is strictly one tier deep, and only one rung remains.** Superadmin manages admins; an admin manages no one. No one manages a superadmin (recovery is the deployment commands). This is by concept design, not a limitation to work around — the store owner holds superadmin and issues one admin login per person, so account management never becomes a shared responsibility the audit log cannot attribute.
- **Two event logs, different reach.** `GET /users/<id>/events/` returns this app's own `AuthEvent` rows for one account. Each event is also sent, best-effort, to the central `/api/v1/audit/` log (§2). That copy can be missing if the send fails, so the per-account endpoint is the authoritative one.
- The first superadmin is still created only by the `bootstrap_superadmin` management command (no self-service signup). Its email, if given there, starts unverified.
- **Compromise remediation is not a single call.** `block`/`restore` alone do not rotate credentials — to fully secure a compromised account, chain `block` (or `reset-password` + `reset-mfa`, which both revoke sessions) rather than relying on block/restore alone.
- **Single-tier recovery only.** An admin's only API recoverer is a superadmin. If no superadmin is available, there is no documented API escalation — recovery requires the deployment commands (`reset_superadmin_password`, `reset_superadmin_mfa`).
- **Cross-site browser frontends are not supported in staging or production.** The refresh cookie is `SameSite=Lax` and host-only (§3), so the app and the API must share a registrable domain. Supporting a cross-site frontend would need a `SameSite=None` setting, which does not exist today and would be a deployment settings change.
- **Token issuance for machine clients** is not provided; only the interactive username/password login exists. In production the refresh credential is a browser HttpOnly cookie — there is no documented refresh transport for a non-browser (native/mobile) production client.
- The exact **password strength rules** are Django's configured validators (min length 12, common-password, numeric, similarity); the precise message text is returned in `error.details.new_password` rather than enumerated here.
- **Base URL** is not published here — obtain it from whoever runs the backend (locally `http://localhost:8000`). And the **first account** must be created server-side via `bootstrap_superadmin` (no self-service signup), so a purely external client cannot obtain its very first credential without operator help.
- **`authority_type`** values (`superadmin`/`admin`, §5) are the complete set as of 2026-08-18; treat any unknown value defensively if the enum is later extended.
