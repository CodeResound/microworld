# Integration — Backups

**Owner app:** `backups`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-09

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-09 | AI (Claude Opus 5.5) | Initial integration contract (ROADMAP.md §21 Phase 7): the superadmin backup history, "back up now" and one run. A §19.5 consumer review was run before release; its findings are folded in (`error_code`, the never-started expiry, polling interval, worked examples) |

---

## 1. Module

- **Name:** Backups — on-demand database backups for the store owner. The superadmin presses "Back up now"; the request is queued; a job on the server takes a `pg_dump` of the whole database within about a minute and records the outcome, the file's name, size and SHA-256. The dump stays on the server: **no endpoint downloads, lists the location of, or restores a backup.** Copying a dump off the host and restoring one are operator tasks over SSH. A separate nightly backup of the database and the media runs on the host regardless; it is not visible here.
- **Base path:** `/api/v1/backups/`
- **Auth:** every endpoint needs a Bearer **staff** access token issued by the authenticate module, from an account of the **superadmin** tier. An admin is refused with 403.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, pagination, the superadmin check | Responses lose their shape; the tier check stops working |
| `authenticate` | FK + framework | Supplies the request user and its authority tier; `requested_by` references the staff account (kept as `null` if the account is deleted) | Every endpoint returns 401/403; runs cannot record who asked |
| `audit` | service call | The request, success and failure each write one central audit event (`backup_requested`, `backup_succeeded`, `backup_failed`) | Requests and job outcomes fail (the event is written in the same transaction) |
| `run_backups` job + `pg_dump` | external | The job, started every minute by the host's timer, runs the PostgreSQL client `pg_dump` against the store database | Runs stay `queued` (job not running) or end `failed` (pg_dump missing or failing); nothing is backed up |

**Consumed by (inbound):** none. No other module calls this one.

## 3. Conventions

- **Response:** project envelope `{ success: true, message, data, meta }`. `message` is `"Backup queued."` on the trigger and `""` on reads. Messages are informative, not contractual.
- **Error:** `{ success: false, error: { code, message, details }, meta }`. On `BACKUPS_RUN_IN_PROGRESS`, `details` is `{ "run": ["<id of the open run>"] }`.

```json
{ "success": false, "error": { "code": "BACKUPS_RUN_IN_PROGRESS", "message": "A backup is already queued or running.", "details": { "run": ["730fa259-2564-4c6a-84d8-7829e5ca1f94"] } }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) — no token; `AUTHENTICATION_FAILED` (401) — bad, expired or revoked token, or a customer token (`error.details.reason`, the project contract §3); `PERMISSION_DENIED` (403, message `"Superadmin access required."`, `details: {}`) — a staff account that is not the superadmin. The tier is checked before any lookup, so an admin gets 403 even for an unknown run id. A customer token is `AUTHENTICATION_FAILED` with the `details.reason` the project contract §3 lists for a token of the wrong kind. The project's credential gates (`AUTH_PASSWORD_CHANGE_REQUIRED`, `AUTH_MFA_ENROLLMENT_REQUIRED`, 403) apply as on every staff endpoint; a superadmin without a confirmed authenticator always meets the MFA one first.
- **Superadmin-only:** all three endpoints declare `requires_superadmin` in the registry (project contract §4); hide the Backups screen from an admin session.
- **Pagination:** the history. `?page=` and `?page_size=` (default 20, max 100, larger is capped); `data` is a bare array and `meta` is `{ count, page, page_size, next, previous }` with absolute URLs or `null`. A page past the end or a non-numeric `page` is `NOT_FOUND` (404); a `page_size` of 0 or below falls back to 20; the first page of an empty history is 200 with `data: []`.

```json
{ "success": true, "message": "", "data": [ { "id": "730fa259-2564-4c6a-84d8-7829e5ca1f94", "status": "queued", "requested_by": { "id": "5b1f0c2e-7d4a-4e1b-9c3f-2a6d8e0b4c71", "username": "owner" }, "requested_at": "2026-12-09T04:15:02Z", "started_at": null, "finished_at": null, "duration_seconds": null, "file_name": "", "size_bytes": null, "sha256": "", "is_file_kept": false, "file_deleted_at": null, "error_code": "", "error": "" } ], "meta": { "count": 1, "page": 1, "page_size": 20, "next": null, "previous": null } }
```

- **Throttling:** the project default for authenticated callers (1000/hour, shared by the whole staff session). Poll a run every **10 seconds** (360 requests an hour): a dump of this store's database takes seconds to a few minutes, and pg_dump is stopped after 60 minutes. Only one run can be open at a time.
- **IDs:** UUID strings; a malformed id is `NOT_FOUND` (404).
- **Times:** ISO 8601 UTC (`…Z`). No BS calendar fields (an operational log).
- **List/search/filter/order params:** none. The history is newest requested first.

## 4. Models

**BackupRun** — `{ id, status[enum], requested_by?:{ id, username }, requested_at, started_at?, finished_at?, duration_seconds?:int, file_name, size_bytes?:int, sha256, is_file_kept:bool, file_deleted_at?, error_code[enum], error }`
- `status` moves `queued` → `running` → `succeeded` or `failed`, or `queued` → `failed` for a run the server job never picked up (`error_code: never_started`, `started_at: null`). It never moves back. A run is **open** while `queued` or `running`; at most one run is open, and it is always the newest row of the history.
- `requested_by` is `null` only when the requesting account was later deleted; runs are only ever created through this API.
- `started_at` is set when the job picks the run up; `finished_at` and `duration_seconds` (whole seconds, `finished_at − started_at`) when it ends. For an interrupted run, `finished_at` is when it was marked failed, so its duration is about 90 minutes; for a never-started run `duration_seconds` is `null`.
- On `succeeded`: `file_name` (`db-<YYYYMMDDTHHMMSSZ>-<first 8 hex of id>.dump`, the UTC start time), `size_bytes` and `sha256` (64 lower-case hex) are set; an operator matches a copied file to its run by them. Otherwise they are `""` / `null`.
- `is_file_kept` is true while a succeeded run's file is still on the server. The server keeps the newest 14 successful dumps; when an older one is deleted, `file_deleted_at` is set and `is_file_kept` turns false. Use `file_deleted_at != null` to label a run "removed from the server": `is_file_kept` is also false on queued, running and failed runs. A file an operator removes by hand is not noticed. The run itself is never deleted.
- On `failed`: `error_code` is a stable machine code and `error` its sentence for display; both are `""` otherwise. Branch on `error_code`, never on `error`:
  - `not_postgres` — "The database is not PostgreSQL; pg_dump cannot back it up."
  - `pg_dump_missing` — "pg_dump is not installed on the server."
  - `timed_out` — "pg_dump did not finish within 60 minutes."
  - `directory_unwritable` — "The backup directory could not be written."
  - `dump_failed` — "pg_dump failed (exit status <n>); see the server log." pg_dump could not connect or write; a full disk is reported this way.
  - `interrupted` — "Interrupted before it finished." The job was stopped or the server restarted; marked 90 minutes after the start.
  - `never_started` — "Never started: the server's backup job did not pick it up within 30 minutes." Marked when the next request or job finds it, so a stopped job never blocks the button for good.
  - Every failure except `never_started` happens after the job picked the run up, so `started_at` is set.

### Worked examples

`POST /api/v1/backups/admin/runs/` (no body) → 202:

```json
{ "success": true, "message": "Backup queued.", "data": { "id": "730fa259-2564-4c6a-84d8-7829e5ca1f94", "status": "queued", "requested_by": { "id": "5b1f0c2e-7d4a-4e1b-9c3f-2a6d8e0b4c71", "username": "owner" }, "requested_at": "2026-12-09T04:15:02Z", "started_at": null, "finished_at": null, "duration_seconds": null, "file_name": "", "size_bytes": null, "sha256": "", "is_file_kept": false, "file_deleted_at": null, "error_code": "", "error": "" }, "meta": {} }
```

`GET /api/v1/backups/admin/runs/<id>/` → 200 while it runs:

```json
{ "success": true, "message": "", "data": { "id": "730fa259-2564-4c6a-84d8-7829e5ca1f94", "status": "running", "requested_by": { "id": "5b1f0c2e-7d4a-4e1b-9c3f-2a6d8e0b4c71", "username": "owner" }, "requested_at": "2026-12-09T04:15:02Z", "started_at": "2026-12-09T04:16:00Z", "finished_at": null, "duration_seconds": null, "file_name": "", "size_bytes": null, "sha256": "", "is_file_kept": false, "file_deleted_at": null, "error_code": "", "error": "" }, "meta": {} }
```

`GET /api/v1/backups/admin/runs/<id>/` → 200 after a success (`data` only; the envelope is as above):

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

`GET /api/v1/backups/admin/runs/<id>/` → 200 after a failure:

```json
{ "success": true, "message": "", "data": { "id": "9c41d7e2-0b3a-4f8e-a1d6-5e2c7b9f0a13", "status": "failed", "requested_by": { "id": "5b1f0c2e-7d4a-4e1b-9c3f-2a6d8e0b4c71", "username": "owner" }, "requested_at": "2026-12-09T05:00:11Z", "started_at": "2026-12-09T05:01:00Z", "finished_at": "2026-12-09T05:01:10Z", "duration_seconds": 10, "file_name": "", "size_bytes": null, "sha256": "", "is_file_kept": false, "file_deleted_at": null, "error_code": "dump_failed", "error": "pg_dump failed (exit status 1); see the server log." }, "meta": {} }
```

## 5. Enums

- `BackupRun.status`: `queued | running | succeeded | failed`.
- `BackupRun.error_code`: `"" | not_postgres | pg_dump_missing | timed_out | directory_unwritable | dump_failed | interrupted | never_started` (`""` unless `failed`).

## 6. Dependency order

- A backup run needs a superadmin account `(external module: authenticate)` and nothing else.

**Start here:** `POST /api/v1/backups/admin/runs/` as the superadmin, then poll `GET /api/v1/backups/admin/runs/<id>/`.

## 7. Endpoints

### Backup history — `/api/v1/backups/admin/runs/`

**Use it when:** the superadmin's Backups screen — the table of runs, newest first.
**Methods:**
- `GET /api/v1/backups/admin/runs/` — paginated, newest first (permission: `backups.backup_run.list`, risk: medium, superadmin only)
**Send (create/update):** none.
**Returns:** list[BackupRun].
**Requires state:** a superadmin token.
**Side effects:** none.
**Errors:**
- `PERMISSION_DENIED` (403) — an admin, not the superadmin.
- `NOT_FOUND` (404) — a page past the end.

### Back up now — `/api/v1/backups/admin/runs/`

**Use it when:** the "Back up now" button.
**Methods:**
- `POST /api/v1/backups/admin/runs/` (permission: `backups.backup_run.create`, risk: high, superadmin only)
**Send (create/update):** none — no body. Any body is ignored unread, so even malformed JSON or another content type is accepted. No `Location` header; the run's `id` is in `data`.
**Returns:** BackupRun with `status: "queued"`, HTTP **202**.
**Requires state:** a superadmin token; no run is `queued` or `running` (a run queued more than 30 minutes ago without being picked up does not count: it is failed as `never_started` first).
**Side effects:**
- Any run left open past its limit is failed first (`never_started` or `interrupted`).
- One run queued and one central audit event `backup_requested` `(audit module)`.
- Within about a minute the server job starts it (`running`), writes the dump on the server and ends it `succeeded` or `failed`, with one more audit event (`backup_succeeded` / `backup_failed`). The job takes the database's normal read load for the dump's duration; the store keeps serving.
- After a success, dumps older than the newest 14 successful ones are deleted from the server and their runs get `file_deleted_at`.
**Notes:**
- Disable the button while the newest run in the history is `queued` or `running`, except a `queued` one requested more than 30 minutes ago, which the next request clears.
- A run that stays `queued` for several minutes means the server job is not running: tell the operator.
**Errors:**
- `BACKUPS_RUN_IN_PROGRESS` (409) — a run is already open; `error.details.run[0]` is its id: poll that one instead.
- `PERMISSION_DENIED` (403) — an admin, not the superadmin.

### One backup run — `/api/v1/backups/admin/runs/<id>/`

**Use it when:** polling a run after "Back up now", every 10 seconds until it is `succeeded` or `failed`.
**Methods:**
- `GET /api/v1/backups/admin/runs/<id>/` (permission: `backups.backup_run.read`, risk: low, superadmin only)
**Send (create/update):** none.
**Returns:** BackupRun.
**Requires state:** a superadmin token; the run exists.
**Side effects:** none.
**Errors:**
- `NOT_FOUND` (404) — no run with this id, or a malformed id.
- `PERMISSION_DENIED` (403) — an admin, not the superadmin.

## 8. Flows

**Take a backup now (superadmin)**
1. Backups screen: `GET /api/v1/backups/admin/runs/` → if the newest run is `queued` or `running`, disable the button and poll it (step 3).
2. "Back up now" → `POST /api/v1/backups/admin/runs/` → 202 BackupRun `{ id, status: "queued" }`; keep `id`.
   - `BACKUPS_RUN_IN_PROGRESS` → poll `error.details.run[0]` instead.
3. Every 10 seconds: `GET /api/v1/backups/admin/runs/<id>/` until `status` is `succeeded` (show `file_name`, `size_bytes`, a short `sha256`) or `failed` (show `error`; for `dump_failed`, `pg_dump_missing` and `never_started`, say the operator should look at the server).
   - Still `queued` after five minutes → the server job is not running; tell the operator. After 30 minutes the next request fails it as `never_started`.

**Check the history (superadmin)**
1. `GET /api/v1/backups/admin/runs/?page=1` → the table; badge each row by `status`, and mark rows with `file_deleted_at` set "removed from the server".

## 9. Gaps

- **No download, location or restore over HTTP**, by design (ROADMAP.md §1.1): getting a dump off the host and restoring it are operator tasks (the deployment contract's backup and restore section).
- **No cancel.** A queued or running run cannot be stopped from here.
- **Database only.** Media files are in the host's nightly backup, which this module does not show.
- **No progress figure.** `running` has no percentage or estimated end.
- **No notification.** The owner is not emailed when a run ends; poll the run.
- **No retention setting over HTTP.** The count (14) is server configuration.
