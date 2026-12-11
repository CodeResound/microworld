# Data Contract — Authenticate

**Owner app:** `authenticate`
**Version:** 1.6.0
**Status:** Active
**Created:** 2026-07-22
**Purpose:** Owns platform identity: the login account (`User`), its non-identity security state (`UserSecurityState`), revocable device-bound refresh sessions (`AuthSession`), and an append-only authentication audit log (`AuthEvent`). It establishes *who* is calling and *which authority level* applies. It does NOT own authorization decisions (which products/orders/customer records a user may touch — those stay with operational apps), the failed-login counter (owned by `django-axes`), or MFA device secrets (owned by `django-otp`, MFA phase).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-07-22 | AI (Claude Opus 4.8) | Initial contract — Phase 1 foundation (User, UserSecurityState, AuthSession, AuthEvent) |
| 1.1.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 2 MFA — external `TOTPDevice`, `mfa_change` revocation reason, 4 MFA event types, derived MFA state |
| 1.2.0 | 2026-07-22 | AI (Claude Opus 4.8) | Phase 3 — account/session management: 3 new event types, block metadata usage, account create/reset payloads (no new tables) |
| 1.3.0 | 2026-07-25 | AI (Claude Opus 4.8) | **Breaking:** English-only names — dropped the `_np`/`_romanized` columns and renamed `_en` fields to bare (User `full_name`). Taken in place on `/api/v1/`; see the iterations log 20260725_0037 |
| 1.5.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 2, migration `0007_staff_email_recovery_backup_codes`: User `email` lowercased and unique (case-insensitive, when set), `email_verified_at`, `pending_email`; UserSecurityState second-factor limit (`mfa_failures`, `mfa_failures_since`, `mfa_locked_until`); AuthSession `auth_time`; new `UserToken` (§6) and `MfaBackupCode` (§7); 8 new event types; derived `email_verified` on the User read shape |
| 1.4.0 | 2026-09-26 | AI (Claude Opus 5.5) | Two payload contracts, no schema change: **AccountAdmin** (the `users/*` read shape, User + block metadata) and **Own profile update** (`PATCH /me/` input) |
| 1.5.1 | 2026-09-27 | AI (Claude Opus 5.5) | AuthSession validation rules: the device cap counts live sessions only; `expires_at` wording. No schema change |
| 1.5.2 | 2026-09-27 | AI (Claude Opus 5.5) | No schema change. UserSecurityState: its row lock is the per-user mutex of the second-factor limit and of session issuance. AuthEvent: `session_revoked` from self-service carries `reason=self_revoked` and `metadata.count`/`scope`. `uniq_user_email_ci`: the lookup form that the index serves |
| 1.5.3 | 2026-12-09 | AI (Claude Opus 5.5) | Cross-App Dependencies: `User` is referenced by `backups.BackupRun.requested_by` (FK, SET_NULL). No schema change in this app |
| 1.6.0 | 2026-12-11 | AI (Claude Opus 5.5) | Migration `0008_tidy_fk_indexes` (index-only, reversible): drops the single-column index on 3 foreign keys that already lead a composite or unique index (§Foreign-Key Indexes). Adds `idx_authevent_subject_time` (`subject`, `created_at`) in place of the `subject` FK index, and `idx_usertoken_expires` (`expires_at`). No field, payload or API change. |

---

## Deliberate Deviations

The concept file (`concepts/authenticate.txt`) and the initial session plan are realized through the platform template's pre-existing human-approved design:

- Brute-force lockout uses `django-axes`, not a `failed_login_count` field on `User` — matches the approved `core/docs/THIRD_PARTY_LIBRARIES.md` entry; a custom counter was explicitly rejected there.
- Security state lives in a separate `UserSecurityState` model, not as columns on `User`.
- Authentication audit is an in-app append-only `AuthEvent` model (not deferred to structured logging), which `core/management/commands/reset_dev_data.py` already treats as immutable.
- MFA is deferred to a later phase; no MFA fields are stored (`mfa_enrolled` will be derived from `django-otp`'s `TOTPDevice.confirmed`, never stored here).

---

## 1. User

**Purpose:** The permanent login account and its authority level. Username is the immutable login identifier; the account carries a single English `full_name` and a required `display_name` (§39.1).
**Table:** `authenticate_user`
**`authority_type` choices:** `superadmin`, `admin`

A third value, `staff`, existed until 2026-08-18 and was removed: the store owner holds `superadmin` and everyone who works in the store holds `admin`, each with their own login. The migration promotes any surviving `staff` row to `admin` and sets `is_staff=True` on it. `audit.AuditEvent.actor_type` deliberately keeps its `staff` value — that log is append-only, so a value that was ever writable must stay decodable.

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Public primary key |
| username | CharField(150) | Yes | No | No | Unique, ASCII-only, normalized; immutable after creation |
| authority_type | CharField(20) | Yes | No | No | Platform authority level (choices above) |
| display_name | CharField(255) | Yes | No | No | Required human-facing label |
| full_name | CharField(255) | No | No | No | Roman-script name (blank allowed) |
| email | EmailField | No | No | No | Optional; lowercased; unique when set (case-insensitive). The address security mail goes to, once verified. Not a login field, but accepted as a reset identifier |
| email_verified_at | DateTime | No | Yes | No | When the current `email` was proven by a link; null = unverified (every address existing before 2026-09-26 starts null) |
| pending_email | EmailField | No | No | No | A proposed new address awaiting verification (blank when none). Never receives anything but its verification link |
| phone | CharField(32) | No | No | No | Optional contact phone (blank allowed) |
| is_active | Boolean | — | No | No | `False` == blocked; blocking never deletes |
| is_staff | Boolean | — | No | No | Django-admin access; `True` for every account since 2026-08-18. Carries only its Django meaning — it is **not** an authority level |
| is_superuser | Boolean | — | No | No | PermissionsMixin; `True` for superadmin |
| last_login | DateTime | No | Yes | Yes | Set on successful login |
| created_at | DateTime | — | No | Yes | Creation timestamp (UTC) |
| updated_at | DateTime | — | No | Yes | Last update timestamp (UTC) |

**Validation Rules:**
- `username`: ASCII-only (no Devanagari), normalized (case-folded, trimmed) before uniqueness check; immutable — write serializers reject changes.
- `full_name` / `full_name` / `display_name`: `normalize_unicode` applied on write (§39.2).
- `full_name`: a single optional English field, Unicode-normalized on write (§39.2).
- `email` / `pending_email`: lowercased on write. Set only through `services.request_email_change`, never directly by the API. `email` is unique when non-empty: DB `UniqueConstraint(Lower("email"), condition=~Q(email=""), name="uniq_user_email_ci")`; the service checks first and answers `AUTH_EMAIL_TAKEN`. `pending_email` is not unique; the check is repeated at verification.
- `authority_type`: must be one of the two choices. Only a higher authority may create a lower one, and the ladder is one rung deep — superadmin creates admins, an admin creates no one.

**Indexes:** `username` (unique); `authority_type` (filtering); `uniq_user_email_ci` — a partial unique index on `lower(email)` where `email <> ''`, supporting the uniqueness check (`selectors.email_in_use`) and the reset lookup by email (`selectors.get_user_by_login_identifier`). Both query `Lower("email") = <value>` together with `NOT (email = '')`, the index's expression and predicate; a plain `email = <value>` cannot use it (fixed 2026-09-27, asserted by `tests/test_transaction_safety.py::EmailLookupIndexTests`). Trigram GIN on `full_name` deferred to the search phase.

**Soft Delete:** N/A — accounts are never deleted; blocking sets `is_active=False` (see `UserSecurityState` block metadata). Historical attribution is preserved.

**Example:**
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
  "is_active": true,
  "created_at": "2026-07-22T09:15:00Z"
}
```

**Security Notes:** Password hash (Argon2id) is stored in the inherited `password` column and is never serialized, logged, or returned. `username` is stable and safe to log; the password never is.

---

## 2. UserSecurityState

**Purpose:** Per-account security/lifecycle state kept off the identity row: forced-password-change flag, password-change timestamp (drives immediate session revocation), provisioning provenance, and block metadata.
**Table:** `authenticate_usersecuritystate`
**`provisioned_via` choices:** `bootstrap_command`, `superadmin_created`, `admin_created`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| user | OneToOne(User) | Yes | No | No | Owning account (`related_name="security_state"`) |
| must_change_password | Boolean | — | No | No | `True` forces a password change before normal access |
| password_changed_at | DateTime | No | Yes | No | Last successful password change; sessions issued before this are invalid |
| provisioned_via | CharField(20) | Yes | No | No | How the account was created (choices above) |
| blocked_at | DateTime | No | Yes | No | When the account was blocked (`is_active=False`) |
| blocked_by | FK(User) | No | Yes | No | Actor who blocked (`on_delete=SET_NULL`, `related_name="blocks_performed"`) |
| blocked_reason | TextField | No | No | No | Reason for block (blank when active); normalized on write |
| mfa_failures | PositiveSmallInteger | — | No | No | Wrong second-factor codes (authenticator or backup) in the current window; default 0 |
| mfa_failures_since | DateTime | No | Yes | No | Start of the current 15-minute failure window |
| mfa_locked_until | DateTime | No | Yes | No | Second-factor step locked until then (set by the fifth failure in a window, for 15 minutes) |
| created_at | DateTime | — | No | Yes | Creation timestamp |
| updated_at | DateTime | — | No | Yes | Last update timestamp |

**Validation Rules:**
- Exactly one row per `User` (OneToOne). Created together with the `User` in the same `atomic()` block by the account-creation service.
- `password_changed_at` is set by the password-change service, never by clients.
- `blocked_reason` normalized via `normalize_unicode` (§39.2).
- The `mfa_*` fields are read and written only under `select_for_update` on this row (`services.check_second_factor`, and the login transaction): the lock check, the code verification and the failure count run under one lock, so parallel attempts are served one at a time. A password reset does not clear them.
- The row lock is the per-user mutex: `issue_session` takes it before counting devices, so two logins at once cannot both pass the device cap or collide on `uniq_active_session_per_device`. Lock order is this row, then the user's `AuthSession` rows.

**Indexes:** `user` (unique via OneToOne).

**Soft Delete:** N/A — deleted only by cascade when a `User` is hard-deleted (dev reset only); never soft-deleted in normal operation.

**Example:**
```json
{
  "must_change_password": true,
  "password_changed_at": null,
  "provisioned_via": "bootstrap_command",
  "blocked_at": null,
  "blocked_reason": ""
}
```

**Security Notes:** Never stores `failed_login_count` (owned by `django-axes`) or MFA secrets (owned by `django-otp`). `mfa_enrolled` is intentionally not stored — it will be derived live in the MFA phase.

---

## 3. AuthSession

**Purpose:** A server-known, device-bound, revocable refresh session. Its `id` is the `sid` claim carried by every access JWT; the opaque refresh credential is stored only as a hash. Enforces device limits and rotation/reuse detection.
**Table:** `authenticate_authsession`
**`revoked_reason` choices:** `logout`, `password_change`, `replaced_same_device`, `rotated`, `rotated_reuse`, `device_limit`, `blocked`, `admin_revoked`, `mfa_change`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key; used as the JWT `sid` claim |
| user | FK(User) | Yes | No | No | Session owner (`related_name="sessions"`) |
| device_id | CharField(255) | Yes | No | No | Client-supplied stable device identifier (indexed) |
| device_name | CharField(255) | No | No | No | Human label for the device (blank allowed) |
| refresh_token_hash | CharField(64) | Yes | No | Yes | SHA-256 hex of the opaque refresh token; unique |
| family_id | UUID | — | No | Yes | Rotation family; reuse of a retired token revokes the whole family |
| previous_session | FK(self) | No | Yes | No | Prior session in the rotation chain (`on_delete=SET_NULL`) |
| ip_address | GenericIPAddress | No | Yes | No | Source IP at issue/last use |
| user_agent | TextField | No | No | No | Source user agent (blank allowed) |
| is_active | Boolean | — | No | No | `True` while the session is usable (indexed) |
| revoked_at | DateTime | No | Yes | No | When revoked |
| revoked_reason | CharField(30) | No | No | No | Why revoked (choices above; blank while active) |
| last_used_at | DateTime | — | No | Yes | Last successful use (login/refresh) |
| auth_time | DateTime | No | Yes | Yes | When the credentials behind the session were proven (login). Copied unchanged through rotation. A session whose `auth_time` (or, for rows before 2026-09-26, `created_at`) precedes `password_changed_at` is refused by the authenticator and by refresh |
| idle_expires_at | DateTime | — | No | No | Sliding idle expiry (extended on refresh) |
| expires_at | DateTime | — | No | No | Absolute expiry (fixed at login, carried unchanged through every rotation) |
| created_at | DateTime | — | No | Yes | Issue timestamp |
| updated_at | DateTime | — | No | Yes | Last update timestamp |

**Validation Rules:**
- At most one **active** session per `(user, device_id)` — DB `UniqueConstraint` with `condition=Q(is_active=True)`.
- At most `AUTH_MAX_ACTIVE_DEVICES` (default 3) live sessions per user — enforced in the service inside `atomic()`; a new device beyond the cap is rejected (`AUTH_DEVICE_LIMIT_REACHED`). Live = `is_active` and within both expiries: an expired row keeps `is_active=True` until something revokes it, and holds no slot.
- A session is valid only while `is_active` and `now < idle_expires_at` and `now < expires_at`.
- On refresh: the presented token's hash must match an active session; a match on an already-rotated (inactive) token revokes every session sharing `family_id` (`rotated_reuse`).

**Indexes:** `device_id`; `is_active`; `refresh_token_hash` (unique); `family_id`; composite active-per-device unique constraint (above).

**Soft Delete:** Revocation is the soft-delete mechanism — `is_active=False` + `revoked_at`/`revoked_reason`. Rows are retained (never deleted in normal operation) so the rotation chain and audit remain intact.

**Example:**
```json
{
  "id": "b21e...","user": "6f1c...","device_id": "web-9f3a-uuid",
  "device_name": "Ramesh — Chrome/macOS","is_active": true,
  "last_used_at": "2026-07-22T09:20:00Z","expires_at": "2026-07-29T09:15:00Z"
}
```

**Security Notes:** The raw refresh token is returned to the client exactly once (body in dev, HttpOnly cookie in prod) and never stored — only its SHA-256 hash is persisted, so a DB leak does not expose reusable credentials. `refresh_token_hash`, `sid`, and IPs are never returned in the `me` payload.

---

## 4. AuthEvent

**Purpose:** Immutable, append-only authentication audit trail. One row per security-relevant event, carrying actor, subject, outcome, and source — never any secret.
**Table:** `authenticate_authevent`
**`event_type` choices:** `superadmin_bootstrap`, `login_success`, `login_failure`, `forced_password_change`, `password_change`, `logout`, `session_refreshed`, `session_revoked`, `account_created`, `account_updated`, `account_blocked`, `account_restored`, `admin_password_reset`, `mfa_enabled`, `mfa_disabled`, `mfa_verification_failure`, `mfa_reset`, `password_reset_requested`, `password_reset`, `email_change_requested`, `email_verified`, `email_change_reverted`, `backup_codes_issued`, `backup_code_used`, `mfa_locked`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| event_type | CharField(40) | Yes | No | No | Event kind (choices above) |
| actor | FK(User) | No | Yes | No | Who performed the action (`on_delete=SET_NULL`, `related_name="auth_events_performed"`); null for system/unknown |
| subject | FK(User) | No | Yes | No | Account acted upon (`on_delete=SET_NULL`, `related_name="auth_events_about"`); null when the username is unknown (failed login) |
| subject_username | CharField(150) | No | No | No | Attempted/target username as a string (always recorded; survives unknown-user failures) |
| success | Boolean | — | No | No | Whether the action succeeded |
| reason | CharField(100) | No | No | No | Short category (e.g. revocation reason, failure category) — never the password |
| ip_address | GenericIPAddress | No | Yes | No | Source IP |
| user_agent | TextField | No | No | No | Source user agent (blank allowed) |
| device_id | CharField(255) | No | No | No | Device identifier when applicable (blank allowed) |
| metadata | JSONField | — | No | No | Extra non-secret context (default `{}`) |
| created_at | DateTime | — | No | Yes | Event time (UTC) |

**Validation Rules:**
- Append-only: `AuthEvent.objects.delete()` and instance `delete()` raise `ImmutabilityError`; rows are never updated.
- `metadata`, `reason`, `subject_username` must never contain passwords, hashes, tokens, backup codes, or MFA secrets (§17).
- `password_reset_requested` has a blank `subject_username` and carries only `metadata.identifier_hmac` (HMAC-SHA256 of the normalized identifier under `SECRET_KEY`), identical in shape for known and unknown identifiers. `backup_code_used` carries `metadata.remaining`. `session_revoked` carries `metadata.count` and `metadata.scope` (`one` / `all` for the superadmin's action, `reason=admin_revoked`; `one` / `others` / `all` for the user's own, `reason=self_revoked`).

**Indexes:** `event_type`; `subject_username`; `created_at`; `idx_authevent_subject_time` (`subject`, `created_at`) — a user's event history, newest first (`selectors.get_events_for_user`); it replaces the single-column `subject` FK index (migration `0008`).

**Soft Delete:** N/A — append-only; rows are never deleted or soft-deleted. `reset_dev_data` detects the blocked bulk-`delete()` and preserves the table.

**Example:**
```json
{
  "id": "c9a1...","event_type": "login_failure","actor": null,"subject": null,
  "subject_username": "unknown.user","success": false,"reason": "invalid_credentials",
  "ip_address": "203.0.113.7","device_id": "web-9f3a-uuid","created_at": "2026-07-22T09:19:12Z"
}
```

**Security Notes:** Login-failure events are recorded even for unknown usernames (via `subject_username`) for security monitoring, but the API response to the caller stays generic (`AUTH_CREDENTIALS_INVALID`) — the audit row is internal and never disclosed to the failing caller.

---

## 5. MFA (django-otp `TOTPDevice` — external model)

**Purpose:** TOTP multi-factor auth. `authenticate` adds NO model of its own for MFA — django-otp's `otp_totp.TOTPDevice` is the single source of truth for the secret.
**Table:** `otp_totp_totpdevice` (owned by django-otp).

- One device per user under the fixed name `default`. `confirmed=False` while enrolling, `True` once activated.
- **Derived state (never stored on `authenticate` models):**
  - `mfa_enabled` = a confirmed `TOTPDevice` exists for the user.
  - `mfa_enrollment_required` = user is `superadmin` AND `mfa_enabled` is false (MFA is mandatory for superadmins).
  Both are computed live in selectors/serializers to avoid drift.
- **Secret at rest:** stored by django-otp (DB-level protection); no app-level field encryption. Returned to the client exactly once at `mfa/enroll` (base32 secret + otpauth URL) and never again — never logged, never in `AuthEvent`.
- **Backup codes live in this app's `MfaBackupCode` (§7), not in django-otp:** `otp_static` is not installed, because it stores codes in plain text and its device would open the OTP-protected Django admin. MFA loss → a backup code, else the reset hierarchy (superadmin resets an admin; a superadmin uses the `reset_superadmin_mfa` command).

**Soft Delete:** N/A — a disabled/reset device is hard-deleted from django-otp's table; the action is captured by an `AuthEvent` (`mfa_disabled`/`mfa_reset`).

**Cross-App Dependencies:** `django-otp` (`otp_totp.TOTPDevice`) — see Cross-App Dependencies below.

## 6. UserToken

**Purpose:** A one-time emailed link: password reset, email verification, or email-change revert. Created by the notifications worker at the moment the email is sent (through this app's renderers); only its hash is stored.
**Table:** `authenticate_usertoken`
**`purpose` choices:** `password_reset`, `email_verify`, `email_revert`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key |
| user | FK(User) | Yes | No | No | `on_delete=CASCADE`, `related_name="email_tokens"` |
| purpose | CharField(20) | Yes | No | No | Choices above |
| token_hash | CharField(64) | Yes | No | Yes | SHA-256 hex of the 32-byte URL-safe token; unique |
| target_email | EmailField | Yes | No | No | reset: the verified `email`; verify: the address being proven; revert: the address to restore |
| credential_epoch | DateTime | No | Yes | Yes | Copy of `password_changed_at` at mint time (reset and verify; null for revert) |
| expires_at | DateTime | Yes | No | Yes | Mint time + 30 min (reset), 24 h (verify), 7 days (revert) |
| used_at | DateTime | No | Yes | No | Set when consumed |
| created_at / updated_at | DateTime | — | No | Yes | |

**Validation Rules:**
- Valid only while unused, unexpired, and matching the account: active, `credential_epoch == password_changed_at`, and `target_email` equal to the current verified `email` (reset) or to `pending_email` / an unverified `email` (verify). Revert tokens check none of these.
- Consumed by `UPDATE … SET used_at WHERE used_at IS NULL` — works once under a race.
- Minting a reset or verify token deletes the unused one of the same purpose. Credential events (password change or reset, admin reset, email change, block, MFA change) delete every reset and verify token; revert tokens survive them and die only on use, expiry, or a revert.

**Indexes:** `token_hash` (unique); `idx_usertoken_user_purpose` (`user`, `purpose`) for the replace-on-mint and wipe deletes; `idx_usertoken_expires` (`expires_at`) — `services.purge_expired_tokens`' `expires_at < now` delete across every user (migration `0008`).

**Soft Delete:** N/A — rows are deleted when superseded or wiped; used and expired rows are inert. The events that created and used them are in `AuthEvent`.

**Example:**
```json
{ "purpose": "password_reset", "target_email": "ramesh@example.com", "expires_at": "2026-09-26T11:30:00Z", "used_at": null }
```

**Security Notes:** The raw token exists only in the email and the POST that presents it. It is never logged, audited, or stored.

---

## 7. MfaBackupCode

**Purpose:** One of the ten single-use backup codes that stand in for the authenticator at login.
**Table:** `authenticate_mfabackupcode`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key |
| user | FK(User) | Yes | No | No | `on_delete=CASCADE`, `related_name="mfa_backup_codes"` |
| code_hash | CharField(64) | Yes | No | Yes | HMAC-SHA256 hex of the normalized code (lowercase, no dash or spaces) under `settings.MFA_BACKUP_CODE_KEY` |
| key_id | CharField(16) | Yes | No | Yes | `settings.MFA_BACKUP_CODE_KEY_ID` at issue; codes under another key id do not work |
| used_at | DateTime | No | Yes | No | Set when spent |
| created_at / updated_at | DateTime | — | No | Yes | |

**Validation Rules:**
- Issued as a set of ten when enrollment is confirmed, and replaced as a set by the regenerate endpoint (password + live authenticator code). Deleted when MFA is disabled or reset.
- Each code is 10 characters from the base32 alphabet (50 bits), shown once as `xxxxx-xxxxx`.
- Spent by a conditional update, so a code works once under a race. Not accepted to disable MFA or to regenerate the set.

**Indexes:** `user` (FK index).

**Soft Delete:** N/A — spent codes keep `used_at`; the set is hard-deleted on regenerate, disable, or reset.

**Example:**
```json
{ "key_id": "1", "used_at": null }
```

**Security Notes:** Keyed with a dedicated secret so that rotating `SECRET_KEY` does not silently void every set, and so a database read alone cannot brute-force the 50-bit space offline without the key.

---

## Request/Response Payload Contracts

### Account create/reset result

**Purpose:** the non-model response from account creation and administrative password reset.
**Shape:**
```json
{ "user": { "…User…": "" }, "temporary_password": "<shown-once>" }
```
- `POST /users/` returns `{ user, temporary_password? }`; `POST /users/<id>/reset-password/` returns `{ temporary_password? }`.
- `temporary_password` is present ONLY when the server generated it (no `password` supplied). It is returned exactly once, never stored in retrievable form, and the account is flagged `must_change_password`.
**Produced by:** `authenticate.services.create_managed_account` / `admin_reset_password`.
**Consumed by:** the creating admin/superadmin UI (display once, deliver out-of-band).

### AccountAdmin

**Purpose:** the read shape of every account-management response (`users/*` list, create, read, update). It adds block metadata to the User shape (§1) for the superadmin who manages the account. It is never returned by `me` or `login`, so the reason an administrator recorded about an account is not shown to its holder.
**Shape:**
```json
{ "…User…": "", "blocked_at": "2026-09-26T07:10:00Z", "blocked_reason": "Shared the login with a courier." }
```
- `blocked_at`, `blocked_reason`: from `UserSecurityState` (§2). Both `null` unless `blocked_at` is set; `restore` clears them.
**Produced by:** `authenticate.serializers.AccountAdminSerializer`.
**Consumed by:** the admin portal's account screens.

### Own profile update (input)

**Purpose:** `PATCH /me/`, where the caller edits their own profile.
**Shape:**
```json
{ "display_name": "Owner", "full_name": "Ram Bahadur", "email": "owner@example.com", "phone": "9800000000", "current_password": "…" }
```
- Every field is optional. The editable set is the same allow-list as an administrative update (`display_name`, `full_name`, `email`, `phone`). Any other key is ignored.
- **Validation Rules:** `email` must be a valid address or empty. `display_name`/`full_name` ≤ 255 characters and Unicode-normalized (§39.2). `phone` ≤ 32 characters. `current_password` is write-only and required only when `email` differs from the stored value. If it is missing or wrong, the call fails with `AUTH_PASSWORD_INCORRECT` and nothing is written.
**Produced by:** the signed-in user.
**Consumed by:** `authenticate.services.update_own_profile`.

## Cross-App Dependencies

- **Depends on `django-axes`** (framework): the sole failed-login counter; the login service routes credential checks through `django.contrib.auth.authenticate()` so axes observes them. Axes' own tables (`AccessAttempt`/`AccessLog`/`AccessFailureLog`) are owned by axes, not modeled here.
- **Depends on `django-otp`** (framework): `otp_totp.TOTPDevice` stores the TOTP secret and verifies codes for the MFA endpoints and the login MFA step. No custom MFA model is defined; MFA state is derived from `TOTPDevice.confirmed`.
- **Depends on `audit`** (service call): `record_auth_event` also calls `audit.services.record_event` to federate each auth event into the central audit log. Best-effort — a failure is logged, never raised; `AuthEvent` remains this app's authoritative log. No model coupling (actor/subject are passed to audit as UUID values). Documented in `audit/docs/DATA_CONTRACT.md` and `INTEGRATION.md` §2.
- **Depends on `notifications`** (service call): security mail is queued through `notifications.services` (`queue_security_email`, `record_recovery_request`, `cancel_queued_for_account`, `render_email`) and this app registers its renderers and its reset resolver in `notifications.handlers` at start-up (`email_handlers.py`). No model coupling: messages name the account by `account_type="staff"` and the user id as a string. Documented in both apps' `INTEGRATION.md` §2.
- **Depends on `core`** (framework): `core.models.BaseModel` (UUID+timestamps) for `UserSecurityState`/`AuthSession`/`AuthEvent`; `core.nepal.text` for name normalization.
- **Referenced by:** `backups.BackupRun.requested_by` (FK, `on_delete=SET_NULL`, no reverse accessor; added 2026-12-09): the superadmin who asked for a database backup. Accounts are blocked rather than deleted, so the reference normally stays set. Other apps' FKs to `User` for ownership and attribution are recorded in their own contracts.

## Soft Delete

`User` and `UserSecurityState`: N/A (never deleted; blocking via `is_active`). `AuthSession`: revocation (`is_active=False` + `revoked_*`) is the retention-preserving soft delete. `AuthEvent`: N/A — append-only, immutable.

## Foreign-Key Indexes

These foreign keys have no single-column index of their own (`db_index=False`). Each is the leading column of a full B-tree index on the same table, and that index serves every lookup, join and `ON DELETE` check on the column. Migration `0008_tidy_fk_indexes` dropped the redundant single-column indexes. `core/tests/test_schema_indexes.py` fails if any of these foreign keys stops leading an index.

| Foreign key | Covering index | Main query served |
|---|---|---|
| `AuthSession.user` | the `(user, is_active)` index | the user's active-session list and revoke-all |
| `UserToken.user` | `idx_usertoken_user_purpose` (`user`, `purpose`) | replace-on-mint and wipe deletes |
| `AuthEvent.subject` | `idx_authevent_subject_time` (`subject`, `created_at`) — new in this migration | a user's event history, newest first (`selectors.get_events_for_user`) |

**Migration & rollback (0008):** index-only. Each `AlterField` changes Django's state only; the database drops exactly one index per row (`DROP INDEX IF EXISTS`), so no foreign-key constraint is re-validated and no other index is touched. No data change. Reversing recreates each single-column index.
