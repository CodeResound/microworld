# Data Contract — Backups

**Owner app:** `backups`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-09
**Purpose:** On-demand database backups (concepts/backups.txt, ROADMAP.md §21 Phase 7). Owns `BackupRun`, one row per request; the dump itself is a file on the server's disk, never a database value and never served.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-09 | AI (Claude Opus 5.5) | Initial contract. Migration `backups.0001_initial` |

---

## Deliberate Deviations

- **`is_open` duplicates `status`.** It is true exactly while the run is `queued` or `running` (`chk_backup_open_matches_status`). It exists so that a partial unique index (`uniq_backup_one_open`) can hold "at most one open run" in the database itself, on PostgreSQL and SQLite alike, rather than in a check-then-insert that two concurrent requests could both pass.

---

## 1. BackupRun

**Purpose:** One request for an on-demand database backup, and its outcome.
**Table:** `backups_backuprun`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key; its first 8 hex digits are in the file name |
| requested_by | FK `authenticate.User`, SET_NULL | No | Yes | No | The superadmin who asked; null once that account is deleted |
| status | CharField(16) | — | No | Yes | `BackupStatus`; `queued` on create |
| is_open | Boolean | — | No | Yes | True while `queued` or `running` |
| started_at | DateTime | No | Yes | Yes | When the job claimed it |
| finished_at | DateTime | No | Yes | Yes | When it succeeded or failed |
| file_name | CharField(64), blank | No | No | Yes | `db-<YYYYMMDDTHHMMSSZ>-<id8>.dump` on success; blank otherwise. A name only, never a path |
| size_bytes | BigInteger | No | Yes | Yes | Size of the dump on success |
| sha256 | CharField(64), blank | No | No | Yes | Lower-case hex SHA-256 of the dump on success |
| error_code | CharField(32), blank | No | No | Yes | `BackupFailure` on failure; blank otherwise |
| error | CharField(255), blank | No | No | Yes | The failure's fixed sentence (`constants.failure_message`); never pg_dump output, a path or a credential |
| file_deleted_at | DateTime | No | Yes | Yes | When retention deleted the file; null while it is kept |
| created_at | DateTime | — | No | Yes | When it was requested (`requested_at` in the API) |
| updated_at | DateTime | — | No | Yes | Last change |

**`status` choices (`BackupStatus`):** `queued` | `running` | `succeeded` | `failed`.

**`error_code` choices (`BackupFailure`):** `not_postgres` | `pg_dump_missing` | `timed_out` | `directory_unwritable` | `dump_failed` | `interrupted` | `never_started`.

**Lifecycle:** `queued` → `running` (the job claims it under `SELECT … FOR UPDATE SKIP LOCKED`) → `succeeded` or `failed`. A `running` run older than 90 minutes is moved to `failed` / `interrupted`, and a `queued` run older than 30 minutes to `failed` / `never_started` (by the job, or by the next request), each locked with `SKIP LOCKED` first. No other transition; rows are never edited by hand (the Django admin is read-only).

**Validation Rules:**
- At most one row with `is_open = true` (`uniq_backup_one_open`, a partial unique index on `is_open` where it is true).
- `is_open` is true exactly when `status` is `queued` or `running` (`chk_backup_open_matches_status`).
- Retention deletes a file only if `file_name` matches `^db-\d{8}T\d{6}Z-[0-9a-f]{8}\.dump$`, and only inside `BACKUP_DIR`.

**Indexes:** none beyond the primary key and `uniq_backup_one_open`. The history reads newest first and the job reads the oldest queued row; at a handful of rows a day neither needs one.

**Soft Delete:** N/A — runs are never deleted; they are the history of what was backed up. Retention removes the dump file and sets `file_deleted_at`, keeping the row.

**Example payload:** see `API.md` §1.1.

**Cross-App Dependencies:**
- `authenticate.User` (FK `requested_by`, SET_NULL): deleting a staff account keeps its backup runs with `requested_by = null`. Also recorded in `authenticate/docs/DATA_CONTRACT.md` (inbound references).
- `audit` (service call `record_event`): `backup_requested` (actor superadmin), `backup_succeeded` and `backup_failed` (actor system, `run_backups`).

**Files on disk (§14):**
- Type: PostgreSQL custom-format dump (`pg_dump --format=custom --no-owner`), compressed by pg_dump.
- Size: the database's size compressed; no limit.
- Storage: `settings.BACKUP_DIR` (production `/var/lib/microworld/backups`), directory mode 700, file mode 600, owned by the service user. Written as `<name>.partial`, then renamed.
- Filename rule: as `file_name` above; no input from the request.
- Checksum: SHA-256, stored on the run.
- Ownership and access: the service user only; no HTTP access (`SECURITY.md` §1).
- Deletion: retention keeps the newest `BACKUP_KEEP` (default 14) successful dumps and sets `file_deleted_at` only once the file is gone; a failed run leaves no file.
