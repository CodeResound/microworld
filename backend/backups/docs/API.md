# API Documentation — Backups

**Owner app:** `backups`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-09
**Base prefix:** `/api/v1/backups/`
**Auth:** Bearer staff access token AND the superadmin tier on every endpoint (`IsStaff` plus `core.permissions.require_superadmin`, the interim access pattern of `CLAUDE.md` §9.3 with the project's superadmin distinction). Each endpoint declares `requires_superadmin` in `registry.py`.
**Throttle:** project default (`UserRateThrottle` 1000/hour). The trigger needs no scope of its own: at most one run is open at a time (§1.2).
**Access level:** Superadmin only.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-09 | AI (Claude Opus 5.5) | Initial API (ROADMAP.md §21 Phase 7, concepts/backups.txt): the run history, the trigger and one run |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "...", "data": { ... }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "ERROR_CODE", "message": "...", "details": {} }, "meta": {} }
```

The history is paginated with the standard `meta` (`count`, `page`, `page_size`, `next`, `previous`); page size 20, max 100.

**AI debugging notes (app-wide):**
- **Nothing here runs pg_dump.** The trigger inserts a `queued` row; the dump is taken by `python manage.py run_backups`, which `deploy/systemd/microworld-run-backups.timer` starts every minute. A run that stays `queued` means the timer is not enabled (deploy.md §13 (Scheduled jobs)).
- **No endpoint returns the dump, its directory or a restore.** The response carries the file name, size and SHA-256 only (`SECURITY.md` §1).
- A failed run carries a stable `error_code` (`constants.BackupFailure`) and its fixed sentence in `error`; pg_dump's own stderr is in the server log (logger `backups.clients.pg_dump`), never in the API.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401), `PERMISSION_DENIED` (403 — an admin, not the superadmin). The superadmin check runs before any lookup, so an admin gets 403, never 404.

---

## 1. Backup runs

### 1.1 History — `GET /api/v1/backups/admin/runs/`

**Policy key(s):** `backups.backup_run.list` (risk: medium, `requires_superadmin`)
**Access:** superadmin.
**Query parameters:** `page`, `page_size`. No filter or search.
**Response:** 200, paginated list of `BackupRun` (`DATA_CONTRACT.md` §1, read shape below), newest requested first.
**Error codes:** `NOT_FOUND` (404) for a page past the end; auth codes.
**Query access pattern:** `BackupRun` ordered by `-created_at, -id` with `select_related("requested_by")`: one query per page plus the count. No index: a handful of rows a day.

Read shape:
```json
{
  "id": "730fa259-2564-4c6a-84d8-7829e5ca1f94",
  "status": "succeeded",
  "requested_by": { "id": "5b1f0c2e-7d4a-4e1b-9c3f-2a6d8e0b4c71", "username": "owner" },
  "requested_at": "2026-12-09T04:15:02Z",
  "started_at": "2026-12-09T04:16:00Z",
  "finished_at": "2026-12-09T04:16:07Z",
  "duration_seconds": 7,
  "file_name": "db-20261209T041600Z-730fa259.dump",
  "size_bytes": 582052,
  "sha256": "08fa373693e57fa0fe525f47968f8c5d6c1eb1cf69adbe38e70cc010ce062207",
  "is_file_kept": true,
  "file_deleted_at": null,
  "error_code": "",
  "error": ""
}
```

### 1.2 Back up now — `POST /api/v1/backups/admin/runs/`

**Policy key(s):** `backups.backup_run.create` (risk: high, `requires_superadmin`; requires `backups.backup_run.list`)
**Access:** superadmin.
**Request:** no body; the view never reads it, so any body (even malformed JSON) is ignored.
**Response:** 202, `message: "Backup queued."`, `data` = the new `BackupRun` with `status: "queued"`.
**Validation rules:** none (no input).
**Error codes:**
- `BACKUPS_RUN_IN_PROGRESS` (409) — a run is already `queued` or `running`; `error.details.run` = `[<its id>]`
- `PERMISSION_DENIED` (403) — not the superadmin; auth codes
**Business rules:** runs left open past their limit are failed first (`fail_stale_runs`: `queued` for 30 minutes → `never_started`; `running` for 90 minutes → `interrupted`), each under `SELECT … FOR UPDATE SKIP LOCKED` so a run the job is claiming is skipped. Then at most one run is open: the service checks first, and the partial unique index `uniq_backup_one_open` refuses a second open row under a race (mapped to the same 409). An audit event `backup_requested` is written in the same transaction. The job then moves the run to `running`, writes `db-<UTC stamp>-<id8>.dump` (mode 600) into `BACKUP_DIR`, and ends it `succeeded` (file name, size, SHA-256; audit `backup_succeeded`) or `failed` (`error_code` and its sentence; audit `backup_failed`). After a success it keeps the newest `BACKUP_KEEP` (14) successful dumps and deletes older files, setting their runs' `file_deleted_at` only once the file is gone (a file that cannot be deleted is retried after the next backup).

### 1.3 One run — `GET /api/v1/backups/admin/runs/<id>/`

**Policy key(s):** `backups.backup_run.read` (risk: low, `requires_superadmin`; requires `backups.backup_run.list`)
**Access:** superadmin.
**Response:** 200, the `BackupRun`. Poll it every 10 seconds while `status` is `queued` or `running` (the staff budget is 1000 requests an hour).
**Error codes:** `NOT_FOUND` (404) — no run with this id, or a malformed id; auth codes.

---

## Error code reference

| Code | HTTP | Where |
|------|------|-------|
| `BACKUPS_RUN_IN_PROGRESS` | 409 | §1.2 |
