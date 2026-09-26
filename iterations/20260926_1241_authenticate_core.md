# Session 20260926_1241 — authenticate, core

Branch: `feature/account_self_service_20260926_1241`
Scope: Phase 2 of the admin-portal request plan (items 1.2, 1.3, 1.6, 1.7).
- Self-profile edit.
- Superadmin-only account management, enforced uniformly.
- Block metadata on account reads.
- `requires_superadmin` served by the policy engine.

## Authenticate

## 1. Module

- Name: `authenticate`
- Base path: `/api/v1/auth/`
- Auth: unchanged: Bearer access token on every endpoint except `login` and `refresh`.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures:
  - An admin calling any `users/*` endpoint now gets `PERMISSION_DENIED` (403) before any lookup.
  - Previously `users/<id>/*` answered an admin with `AUTH_USER_NOT_FOUND` (404).
  - `AUTH_USER_NOT_FOUND` (404) now appears only for a superadmin addressing a non-admin or absent id.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

- **AccountAdmin** — User plus `{ blocked_at?, blocked_reason? }`
  - Returned by `users/*` list, create, read and update.
  - Both new fields are null unless the account is blocked.
  - Never returned by `me` or `login`.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

- `PATCH /me/` needs a signed-in session (`login`).

**Start here:** unchanged — `POST /api/v1/auth/login/`.

## 6. Endpoints

### Own profile — /api/v1/auth/me/

**Use it when:** a signed-in user edits their own details on a "My account" screen.

**Methods:**
- `PATCH /api/v1/auth/me/` (`authenticate.user.update_self`)

**Send (create/update):**
- any of `display_name`, `full_name`, `email`, `phone`
- `current_password`, only when `email` changes

**Returns:** User

**Notes:**
- Any authority may call it.
- Other keys (`username`, `authority_type`) are ignored.
- Sessions are not affected.

**Errors:**
- `AUTH_PASSWORD_INCORRECT` (400) — email changed and `current_password` missing or wrong
- `VALIDATION_ERROR` (400) — invalid email or over-long field

### Accounts — /api/v1/auth/users/

**Use it when:** a superadmin manages admin accounts.

**Methods:**
- `GET`, `POST /api/v1/auth/users/`
- `GET`, `PATCH /api/v1/auth/users/<id>/`
- `POST /api/v1/auth/users/<id>/block/`, `/restore/`, `/reset-password/`, `/reset-mfa/`, `/sessions/revoke/`
- `GET /api/v1/auth/users/<id>/sessions/`, `/events/`

**Send (create/update):** unchanged this session.

**Returns:** AccountAdmin (list, create `user`, read, update); other responses unchanged.

**Notes:**
- Superadmin only. All eleven declare `requires_superadmin`.

**Errors:**
- `PERMISSION_DENIED` (403) — caller is not the superadmin, on every route, whatever the target
- `AUTH_USER_NOT_FOUND` (404) — superadmin only; the target is not an admin account

## 7. Flows

**Edit my own details**
1. `GET /api/v1/auth/me/` → prefill.
2. `PATCH /api/v1/auth/me/` with changed fields, plus `current_password` if the email changed.
   - `AUTH_PASSWORD_INCORRECT` → ask for the password and resubmit.
3. Re-render from the returned User.

**Hide account management for an admin session**
1. `GET /api/v1/policy/permissions/tree/?app=authenticate` → read `requires_superadmin` on each `authenticate.user.*` node.
2. If the session is not the superadmin, do not render the flagged actions.
   - Calling one anyway returns `PERMISSION_DENIED` (403).

## 8. Gaps

- Self-service password reset and MFA backup codes remain deferred (concept-locked).

## Core

## 1. Module

- Name: `core` (`core.policy_engine`)
- Base path: `/api/v1/policy/`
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

- **PolicyEndpoint** — gains `requires_superadmin:bool`.
- **PermissionTreeNode** — gains `requires_superadmin:bool`.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Policy endpoint detail and permission tree — /api/v1/policy/

**Use it when:** an admin portal decides which actions to show a session.

**Methods:**
- `GET /api/v1/policy/endpoints/<permission_key>/`
- `GET /api/v1/policy/permissions/tree/`
- `GET /api/v1/policy/apps/<app_key>/` (embedded `endpoints[]`)

**Send (create/update):** none

**Returns:** PolicyEndpoint; list of PermissionTreeNode groups

**Notes:**
- The new field is additive.

**Errors:** none

## 7. Flows

No new flows beyond the authenticate one above.

## 8. Gaps

- None introduced this session.
