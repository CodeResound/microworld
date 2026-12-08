# Session 20261209_0058 — audit, authenticate, backups, core

Branch: `feature/database_backups_20261209_0058`
Scope: ROADMAP.md §21 Phase 7 — on-demand database backups in the new `backups` app, per `concepts/backups.txt` (2026-12-09).

## Audit

## 1. Module

- Name: Audit
- Base path: unchanged this session.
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

## Authenticate

## 1. Module

- Name: Authenticate
- Base path: unchanged this session.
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

## Backups

## 1. Module

- Name: Backups
- Base path: `/api/v1/backups/`
- Auth: a Bearer staff token from a superadmin account on every endpoint; an admin gets 403.

## 2. Conventions

- Response: `{ success, message, data, meta }`; `message` is `Backup queued.` on the trigger, empty on reads.
- Error: `{ success: false, error: { code, message, details }, meta }`; `BACKUPS_RUN_IN_PROGRESS` carries `details.run: [<open run id>]`.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401, `details.reason`), `PERMISSION_DENIED` (403) for an admin, before any lookup.
- Pagination: `?page=` / `?page_size=` (default 20, max 100) on the history; `data` is a bare array, `meta` is `{ count, page, page_size, next, previous }`.
- IDs: UUID strings; a malformed id is `NOT_FOUND`.
- Times: ISO 8601 UTC; no BS fields.
- List/search/filter/order params: none; newest requested first.

## 3. Models

**BackupRun** `{ id, status[enum], requested_by?:json, requested_at, started_at?, finished_at?, duration_seconds?, file_name, size_bytes?, sha256, is_file_kept, file_deleted_at?, error_code[enum], error }`
- At most one run is `queued` or `running`.
- `file_name`, `size_bytes`, `sha256` are set on `succeeded`; `error_code` and its sentence `error` on `failed`.
- A run queued 30 minutes without starting fails as `never_started`.
- `is_file_kept` turns false when retention (newest 14) deletes the file.

## 4. Enums

- `BackupRun.status`: queued | running | succeeded | failed
- `BackupRun.error_code`: not_postgres | pg_dump_missing | timed_out | directory_unwritable | dump_failed | interrupted | never_started

## 5. Dependency order

- `BackupRun` needs a superadmin account (external module: authenticate).

**Start here:** `POST /api/v1/backups/admin/runs/` as the superadmin.

## 6. Endpoints

### Backup runs — `/api/v1/backups/admin/runs/`

**Use it when:** the superadmin's Backups screen: the history and the "Back up now" button.
**Methods:**
- `GET /api/v1/backups/admin/runs/`
- `GET /api/v1/backups/admin/runs/<id>/`
**Send (create/update):** none
**Returns:** BackupRun | list[BackupRun]
**Errors:**
- `NOT_FOUND` (404) — unknown or malformed id, or a page past the end

### Back up now — `POST /api/v1/backups/admin/runs/`

**Use it when:** the "Back up now" button.
**Methods:**
- `POST /api/v1/backups/admin/runs/`
**Send (create/update):**
- none; any body is ignored
**Returns:** BackupRun (202, `status: queued`)
**Notes:**
- A server job starts it within about a minute; poll the run until `succeeded` or `failed`.
- The dump stays on the server; no endpoint downloads or restores it.
**Errors:**
- `BACKUPS_RUN_IN_PROGRESS` (409) — a run is already queued or running

## 7. Flows

**Take a backup now**
1. `POST /api/v1/backups/admin/runs/` → BackupRun `queued`; keep `id`.
   - `BACKUPS_RUN_IN_PROGRESS` → poll `error.details.run[0]` instead.
2. `GET /api/v1/backups/admin/runs/<id>/` every 10 seconds → `succeeded` (file name, size, SHA-256) or `failed` (`error`).
   - Still `queued` after five minutes → the server job is not running.

## 8. Gaps

- No download, location or restore over HTTP, by design.
- No cancel, no progress figure, no notification when a run ends.
- Database only; media is in the host's nightly backup.

## Core

## 1. Module

- Name: Core
- Base path: unchanged this session.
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

- None new this session. The project contract lists the new `backups` app, its dependencies, and its three endpoints among the superadmin-only set.
