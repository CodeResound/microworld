"""Run the queued database backup, if any (ROADMAP.md §21 Phase 7).

Started every minute by deploy/systemd/microworld-run-backups.timer, as the
service user. Each run: fail runs left ``running`` by a killed job, claim the
oldest queued run, have pg_dump write it to BACKUP_DIR, record the outcome, and
keep the newest BACKUP_KEEP dumps.

Background-task spec (§15):
- Name: run_backups (a management command on a systemd timer).
- Input: BackupRun rows with status=queued (at most one exists).
- Output / side effects: a file db-<stamp>-<id8>.dump (mode 600) in BACKUP_DIR;
  the run's status, file name, size and SHA-256; a backups audit event; older
  dumps beyond BACKUP_KEEP deleted and their runs marked.
- Retry: none. A failed run stays failed; the superadmin asks again.
- Failure: the run is marked failed with a fixed reason, the partial file is
  removed, pg_dump's stderr goes to the server log, and the command exits 1 so
  the unit shows as failed.
- Idempotency: the run is claimed under SELECT ... FOR UPDATE SKIP LOCKED, so
  two overlapping jobs never take the same run; retention only deletes files
  named like a dump.
- Timeout: pg_dump is stopped after 60 minutes; a run still running 90 minutes
  after it started is marked failed by the next job.
- Related app: backups.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from backups import services
from backups.constants import BackupStatus


class Command(BaseCommand):
    help = (
        "Run the queued database backup, if any: pg_dump into BACKUP_DIR, record the outcome, "
        "and keep the newest BACKUP_KEEP dumps. Exits 1 when the run fails."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        run = services.process_next_run()
        if run is None:
            if options["verbosity"] >= 2:
                self.stdout.write("No backup queued.")
            return
        if run.status != BackupStatus.SUCCEEDED:
            raise CommandError(f"Backup {run.id} failed: {run.error}")
        self.stdout.write(self.style.SUCCESS(f"Backup {run.id} written: {run.file_name} ({run.size_bytes} bytes)."))
