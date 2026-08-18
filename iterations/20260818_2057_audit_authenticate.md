# Iteration — 2026-08-18 20:57 · `remove_staff_tier_20260818_2057`

The `staff` authority tier is removed. `AuthorityType` is now `superadmin | admin`; the store owner
holds superadmin and everyone who works in the store holds admin, one login each. No endpoint is
added, removed, or re-pathed.

## Authenticate

## 1. Module
- **Name:** authenticate
- **Base path:** `/api/v1/auth/` — unchanged
- **Auth:** unchanged mechanically. What changed is who passes the account-management gate.

## 2. Conventions
Unchanged.

## 3. Models

**User** — unchanged shape. `authority_type` narrows from three values to two; `is_staff` is now
`True` on every account and carries only its Django meaning ("may open the admin site"). It is not
an authority level and must not be read as one.

## 4. Enums

- `User.authority_type`: `superadmin` | `admin`
  - A third value, `staff`, was removed on 2026-08-18. Sending it to `POST /users/` is now a **400**
    (`VALIDATION_ERROR`, `details.authority_type`) — the value does not exist — not a 403.
- `AuditEvent.actor_type`: `superadmin` | `admin` | `staff` | `system` | `ai`
  - `staff` is retained and is **historical only**. Nothing writes it; events recorded before
    2026-08-18 may still carry it, so a client filtering the audit log must still handle it.

## 5. Dependency order
Unchanged. **Start here:** `bootstrap_superadmin`, then `POST /api/v1/auth/login/`.

## 6. Endpoints

### Account management — `/api/v1/auth/users/`
**Use it when:** a superadmin manages admin accounts.
**Methods:** unchanged — list, create, read, update, block, restore, reset-password, reset-mfa,
list-sessions, revoke-sessions, list-events.
**Send (create):** `authority_type` accepts only `admin`.
**Returns:** unchanged.
**Notes:**
- **An admin manages no one** and receives 403 from every endpoint in this group. An admin-portal
  client should not render account management for an admin session at all.
- The 403 is raised before serialization, so an unauthorized caller never learns the field shape of
  an endpoint they may not use.
**Errors:**
- `PERMISSION_DENIED` (403) — the caller manages no tier. This is now the path every admin takes.
- `VALIDATION_ERROR` (400) — includes `authority_type: "staff"`, which no longer exists.

## 7. Flows
`concepts/authenticate_flows.md` updated: the provision-an-account flow is superadmin-only, and the
"any staff user" actor line now reads Superadmin/Admin. No `permission_key` changed, so the §36.1
ripple check across other apps' flow files found nothing to update.

## 8. Gaps
- **All provisioning sits with superadmin.** An admin cannot reset a colleague's password, revoke
  their sessions, or unblock them. If no superadmin is reachable, recovery requires the deployment
  commands (`reset_superadmin_password`, `reset_superadmin_mfa`). Accepted by the owner.
- **An admin cannot edit their own profile.** `me` is read-only and `users/<id>/*` is tier-below
  only, so `email`/`phone`/`display_name` are superadmin-only to change. This pre-dates the tier
  removal but bites harder now.
- The superadmin-only gate for the 8 structural inventory deletes and the database backup trigger
  is **not in this change** — see `ROADMAP.md` §1.1.

---

## Audit

## 1. Module
- **Name:** audit · **Base path:** `/api/v1/audit/` · **Auth:** unchanged

## 2. Conventions
Unchanged.

## 3. Models
No model change. `AuditEvent` remains append-only; `delete()` raises `ImmutabilityError` at both the
model and queryset level, so **no one can delete an audit entry — superadmin included**.

## 4. Enums
See `AuditEvent.actor_type` above.

## 5. Dependency order
Unchanged.

## 6. Endpoints
No endpoints added, changed, or retired. All three remain read-only.

## 7. Flows
No changes.

## 8. Gaps
- The audit log grows without bound. Nothing prunes it, and nothing may delete from it, so a
  retention story is eventually required — it is recorded as an option in `ROADMAP.md` §1.1 and
  deliberately not built.

## Files changed

- `authenticate/constants.py` — `AuthorityType` loses `STAFF`; `ProvisionedVia.ADMIN_CREATED` kept
  for historical rows
- `authenticate/selectors.py` — `_MANAGED_TIER` becomes `{SUPERADMIN: ADMIN, ADMIN: None}`
- `authenticate/managers.py` — default tier `ADMIN`; `is_staff` unconditionally `True`
- `authenticate/services.py`, `authenticate/views.py` — docstring/comment corrections only
- `authenticate/migrations/0006_remove_staff_authority_tier.py` — new; promotes surviving `staff`
  rows to `admin` with `is_staff=True`, then narrows the choices. `sqlmigrate` prints `(no-op)`
- `audit/constants.py` — `ActorType.STAFF` documented as historical-only
- 12 test files; `authenticate/docs/{API,DATA_CONTRACT,INTEGRATION,SECURITY}.md`,
  `audit/docs/DATA_CONTRACT.md`, `core/docs/INTEGRATION.md`, `concepts/authenticate.txt`,
  `concepts/authenticate_flows.md`, `concepts/project_overview.txt`, `ROADMAP.md`

## Test accounting

546 passed / 12 skipped on SQLite, 558 on PostgreSQL — a **net −3** against the previous 561, which
is deliberate and itemised rather than incidental:

- Removed `test_admin_creates_staff`, `test_admin_cannot_create_admin`, `test_superadmin_cannot_create_staff`;
  added `test_admin_creates_nobody` and `test_staff_is_no_longer_an_accepted_authority` (net −1).
- Removed the two `audit` `test_staff_forbidden` tests (net −2). These asserted a 403 for a tier
  that no longer exists and have no successor; the surrounding 401 and admin-200 cases still cover
  both reachable states.
- Four commerce tests that asserted "staff tier is forbidden" were **converted, not deleted**, to
  assert the contract that remains: anonymous → 401, admin → 200.
