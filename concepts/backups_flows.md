# FLOWS — Backups

**Owner app:** `backups`
**Updated:** 2026-12-09
**Purpose:** The user-flow binding layer for the backups app — connects the product intent in
`concepts/backups.txt` to the callable endpoints in `backend/backups/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **Superadmin only, and trigger only.** Every step here is refused for an admin (403), so the Backups
> screen is hidden from admin sessions. No step downloads or restores a backup: that is an operator
> task on the server (`deploy.md` §17 (Backup and restore)).

---

## Flow: Take a backup now

- **Actor:** Superadmin
- **Goal:** Get a fresh copy of the database onto the server's disk, and see that it worked.
- **Entry point:** Backups (admin portal)

**Steps:**

1. **Backups** — open the screen →
   `GET /api/v1/backups/admin/runs/` (`backups.backup_run.list`)
   - **Requires state:** a superadmin token.
   - **Side effects:** none.
   - *Outcome — the newest run is `queued` or `running`:* disable "Back up now" and poll it (step 3).
   - *Failure — `PERMISSION_DENIED`:* an admin opened a superadmin screen — hide it for admins.
2. **Backups** — "Back up now" →
   `POST /api/v1/backups/admin/runs/` (`backups.backup_run.create`)
   - **Requires state:** a superadmin token; no run is `queued` or `running`.
   - **Side effects:** one run queued; one audit event **(cross-app: audit)**. Answers 202 at once; the server job starts the dump within about a minute, records the outcome with another audit event, and deletes dumps beyond the newest 14.
   - *Failure — `BACKUPS_RUN_IN_PROGRESS`:* poll the run named in `error.details.run[0]` instead.
3. **Backups** — poll the run every 10 seconds until it ends →
   `GET /api/v1/backups/admin/runs/<id>/` (`backups.backup_run.read`)
   - **Requires state:** the id from step 2 (or step 1).
   - **Side effects:** none.
   - *Outcome — `succeeded`:* show the file name, size and a shortened, copyable SHA-256.
   - *Outcome — `failed`:* show `error`; branch on `error_code` (for `dump_failed`, `pg_dump_missing` or `never_started`, tell the operator).
   - *Outcome — still `queued` after about five minutes:* the server job is not running — an operator problem. After 30 minutes the next request fails it as `never_started`, so the button is never blocked for good.

## Flow: Check the backup history

- **Actor:** Superadmin
- **Goal:** See when backups were taken, by whom, and which files are still on the server.
- **Entry point:** Backups (admin portal)

**Steps:**

1. **Backups** — the history table, newest first →
   `GET /api/v1/backups/admin/runs/?page=<n>` (`backups.backup_run.list`)
   - **Requires state:** a superadmin token.
   - **Side effects:** none.
   - *Outcome — `file_deleted_at` set:* label it "removed from the server" (retention).

## Endpoint coverage

| permission_key | Endpoint | Used in flow(s) | Notes |
|---|---|---|---|
| `backups.backup_run.list` | `GET /api/v1/backups/admin/runs/` | Take a backup now; Check the backup history | Superadmin only; paginated |
| `backups.backup_run.create` | `POST /api/v1/backups/admin/runs/` | Take a backup now | Superadmin only; 202; one open run at a time; audited |
| `backups.backup_run.read` | `GET /api/v1/backups/admin/runs/<id>/` | Take a backup now | Superadmin only; poll until it ends |

## Cross-app dependencies

- **This app references (outbound):**
  - **authenticate** — the superadmin token and tier; the requester is kept on each run **(cross-app: authenticate)**.
  - **audit** — the request and each outcome emit one audit event **(cross-app: audit)**.
- **Referenced by other apps (inbound):** none.

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule).

## Open questions

- None blocking. Cancel, a progress figure and an email when a run ends are later options.
