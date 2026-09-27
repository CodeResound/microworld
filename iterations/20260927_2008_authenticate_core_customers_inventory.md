# Session 20260927_2008 — authenticate, core, customers, inventory

Branch: `fix/auth_hardening_20260927_2008`
Scope: Batch B of the 2026-09-27 code audit, owner-approved auth hardening. Staff API enforces the forced password change and superadmin MFA; MFA enrolment needs the password; password re-checks are throttled; staff lockout never keys on username alone; shopper login stops revealing which emails exist; login-code resends are capped. Inventory changed test fixtures only.

## Authenticate

## 1. Module

- Name: Authenticate
- Base path: `/api/v1/auth/`
- Auth: staff bearer token; an account with a pending credential setup step is refused outside a short allow-list (see Conventions).

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures:
  - `AUTH_PASSWORD_CHANGE_REQUIRED` (403) — the account holds a temporary password; only `GET me/`, `logout/`, `password/change/` answer.
  - `AUTH_MFA_ENROLLMENT_REQUIRED` (403) — a superadmin with no confirmed authenticator, once the password is changed; only `GET me/`, `logout/`, `password/change/`, `mfa/enroll/`, `mfa/verify/` answer.
  - Both apply to every staff endpoint in every app, not only this module.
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

### Enrol authenticator — `/api/v1/auth/mfa/enroll/`

**Use it when:** setting up an authenticator app (mandatory for the superadmin).
**Methods:**
- `POST /api/v1/auth/mfa/enroll/`
**Send (create/update):**
- `current_password` (required, new)
**Returns:** unchanged
**Notes:**
- Open while the account is at the MFA-enrolment step.
- Counts toward the per-account password-check limit (10 an hour).
**Errors:**
- `AUTH_PASSWORD_INCORRECT` (400) — wrong `current_password`; no device is created.
- `RATE_LIMIT_EXCEEDED` (429) — password-check limit reached.

### Confirm authenticator — `/api/v1/auth/mfa/verify/`

**Use it when:** the code-entry step after enrolment.
**Methods:**
- `POST /api/v1/auth/mfa/verify/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Signs out the account's other sessions; the calling session stays signed in.
- Open while the account is at the MFA-enrolment step.
**Errors:**
- none new

### Password re-checks — change password, email change, MFA disable, backup codes

**Use it when:** any form that asks for the current password.
**Methods:**
- `POST /api/v1/auth/password/change/`
- `PATCH /api/v1/auth/me/`
- `POST /api/v1/auth/mfa/disable/`
- `POST /api/v1/auth/mfa/backup-codes/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- One shared limit of 10 an hour per account; `PATCH me/` counts only when the body carries `email` or `current_password`.
- `password/change/` stays open at both credential gates.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — password-check limit reached.

### Sign in — `/api/v1/auth/login/`

**Use it when:** the staff login form.
**Methods:**
- `POST /api/v1/auth/login/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Lockout counts per (username, client IP) pair and per client IP, never per username alone. The answer while locked is still `AUTH_CREDENTIALS_INVALID`.
**Errors:**
- none new

## 7. Flows

**First sign-in of a new account**
1. `POST login/` with the temporary password → session; `must_change_password: true`.
2. Any other call → 403 `AUTH_PASSWORD_CHANGE_REQUIRED`.
3. `POST password/change/` → all sessions end; sign in again.
4. Superadmin only: any call → 403 `AUTH_MFA_ENROLLMENT_REQUIRED`.
   - `POST mfa/enroll/` with `current_password` → secret and otpauth URL.
   - `POST mfa/verify/` with a live code → backup codes; other sessions end.
5. The staff API opens.

## 8. Gaps

- The two gate codes are listed once in the global conventions rather than on every staff endpoint.

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: a 403 raised before a view runs may carry an app's own code (the credential gates above) instead of `PERMISSION_DENIED`.
- Auth failures: every staff endpoint may answer `AUTH_PASSWORD_CHANGE_REQUIRED` or `AUTH_MFA_ENROLLMENT_REQUIRED` (403).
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

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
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

### Sign in — `/api/v1/customers/login/`

**Use it when:** the storefront login form.
**Methods:**
- `POST /api/v1/customers/login/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- An email with no account behaves exactly like one with an account: the same answers, the same lockout after the same failures, the same cost.
**Errors:**
- `CUSTOMERS_ACCOUNT_LOCKED` (429) — now also for an email with no account.

### Resend login code — `/api/v1/customers/login/resend/`

**Use it when:** "Send the code again" on the code-entry screen.
**Methods:**
- `POST /api/v1/customers/login/resend/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- At most 3 resends per code; each counts against the 5 codes an hour.
**Errors:**
- `CUSTOMERS_OTP_RATE_LIMITED` (429) — resend cap or hourly code budget reached.

### Password re-checks — password change, email change, account deletion

**Use it when:** any account form that asks for the current password.
**Methods:**
- `POST /api/v1/customers/me/password/`
- `POST /api/v1/customers/me/email/`
- `POST /api/v1/customers/me/delete/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- One shared limit of 10 an hour per shopper; email change is also limited to 5 an hour on its own.
**Errors:**
- `RATE_LIMIT_EXCEEDED` (429) — limit reached.

## 7. Flows

No flows changed this session.

## 8. Gaps

- Anyone who knows an email can still lock it for the lockout window; this now applies to every email alike.

## Inventory

## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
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

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.
