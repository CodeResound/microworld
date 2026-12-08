# Security — Backups

**Owner app:** `backups`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-09

This document is required per project rulebook §19 (Documentation Requirements) because `backups` makes its own security-relevant decisions beyond the project's standard auth pattern: it writes a full copy of the database to disk and runs an outside program.

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-09 | AI (Claude Opus 5.5) | Initial security documentation |

---

## 1. Trigger-only: the dump never leaves the server over HTTP

A dump holds every customer's details and every password hash. The owner decided (ROADMAP.md §1.1, 2026-08-18; confirmed 2026-12-08) that the API may **start** a backup but never **return** one, so a single leaked superadmin token cannot exfiltrate the database in one request.

- No endpoint returns the file, a URL to it, its directory, or a restore action. The response carries the file name, size and SHA-256 only.
- `BACKUP_DIR` is outside `MEDIA_ROOT`, and no URL pattern or web-server alias maps to it (`deploy.md` §9 (Filesystem contract)).
- The worst a stolen superadmin token can do here is queue backups. Only one can be open at a time, and retention keeps 14 files, so it cannot fill the disk faster than one dump at a time with old ones deleted.

## 2. Superadmin only

All three endpoints call `core.permissions.require_superadmin` before any lookup and declare `requires_superadmin` in `registry.py`. `core/policy_engine/tests/test_superadmin_enforcement.py` drives each route as an admin and expects 403.

## 3. Files on disk

- The directory is created mode 700 and each dump is chmod 600 before it is renamed into place, owned by the service user. The job runs as the service user (`microworld-job@.service`), not root.
- A dump is written as `<name>.partial` and renamed only after pg_dump exits 0, so a half-written file never carries a final name. A failed or interrupted run's partial file is deleted.
- Names are generated (`db-<UTC stamp>-<id8>.dump`), never taken from input. Retention deletes only names matching that pattern, joined to `BACKUP_DIR`, so a tampered `file_name` cannot delete anything elsewhere.

## 4. Running pg_dump

- `subprocess.run` with an argument list and no shell; every argument comes from `settings.DATABASES`, none from the request.
- The database password is passed in `PGPASSWORD` in the child's environment only — not on the command line (readable by other host users through the process list) and never logged. `--no-password` stops pg_dump from prompting.
- pg_dump's stderr goes to the server log, truncated to 2,000 characters; the API shows a fixed sentence. Connection errors can name the host and database but never the password.
- The dump runs as the application's own database role, which owns every table, so it needs no superuser. `--no-owner` keeps the dump restorable under another role (`deploy.md` §17 (Backup and restore)).
- Timeouts: 60 minutes for the dump, 10 seconds to connect.

## 5. Audit

Every request (`backup_requested`, actor: the superadmin) and every outcome (`backup_succeeded` / `backup_failed`, actor: system) is a central audit event, which nobody can delete.
