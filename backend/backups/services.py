"""Business logic for the backups app (ROADMAP.md §21 Phase 7; concepts/backups.txt).

A superadmin queues a run (``request_backup``). The ``run_backups`` job, started
every minute by a systemd timer, calls ``process_next_run``: it fails runs left
``running`` by a killed job, claims the oldest queued run, has pg_dump write the
dump into ``settings.BACKUP_DIR``, records the outcome, then keeps the newest
``settings.BACKUP_KEEP`` dumps and deletes older ones (``prune_backups``).

The dump never leaves the server through this app: nothing here returns a path
or the file's bytes.
"""

from __future__ import annotations

import hashlib
import logging
import os
from datetime import UTC
from pathlib import Path
from typing import Any

from audit.services import record_event
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status

from backups import selectors
from backups.clients.pg_dump import PgDumpError, dump_database
from backups.constants import (
    BACKUP_DIR_MODE,
    BACKUP_FILE_MODE,
    BACKUP_FILE_PATTERN,
    PARTIAL_SUFFIX,
    STALE_QUEUED_AFTER,
    STALE_RUN_AFTER,
    BackupFailure,
    BackupStatus,
    ErrorCode,
    failure_message,
)
from backups.exceptions import BackupsError
from backups.models import BackupRun

logger = logging.getLogger(__name__)

_HASH_CHUNK = 1024 * 1024


def _audit(action: str, run: BackupRun, summary: str, *, actor: Any = None, success: bool = True) -> None:
    record_event(
        app_label="backups",
        action=action,
        entity_type="backup_run",
        entity_id=str(run.id),
        actor_type="superadmin" if actor is not None else "system",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", "") if actor is not None else "run_backups",
        success=success,
        summary=summary,
    )


def _in_progress(run: BackupRun | None) -> BackupsError:
    return BackupsError(
        "A backup is already queued or running.",
        code=ErrorCode.RUN_IN_PROGRESS,
        details={"run": [str(run.id)]} if run is not None else {},
        http_status=status.HTTP_409_CONFLICT,
    )


def backup_dir() -> Path:
    return Path(settings.BACKUP_DIR)


def backup_file_name(run: BackupRun) -> str:
    """``db-<UTC start stamp>-<first 8 hex of the id>.dump``."""
    started = run.started_at or timezone.now()
    return f"db-{started.astimezone(UTC):%Y%m%dT%H%M%SZ}-{run.id.hex[:8]}.dump"


def request_backup(*, actor: Any) -> BackupRun:
    """Queue a run. Refused while another run is queued or running; a run left
    open past its limits is failed first, so it cannot block the button."""
    fail_stale_runs()
    existing = selectors.open_run()
    if existing is not None:
        raise _in_progress(existing)
    try:
        with transaction.atomic():
            run = BackupRun.objects.create(requested_by=actor)
            _audit("backup_requested", run, "Requested a database backup.", actor=actor)
    except IntegrityError as exc:
        # Another request won the race for the one open slot.
        raise _in_progress(selectors.open_run()) from exc
    return run


def fail_stale_runs() -> int:
    """Fail every run left open past its limit: ``running`` past
    ``STALE_RUN_AFTER`` (its job was killed or the host restarted; its partial
    file is removed) and ``queued`` past ``STALE_QUEUED_AFTER`` (the job is not
    running). Called by the job and by every new request."""
    now = timezone.now()
    count = 0
    with transaction.atomic():
        for run in selectors.lock_stale_running_runs(now - STALE_RUN_AFTER):
            _remove(backup_dir() / (backup_file_name(run) + PARTIAL_SUFFIX))
            _fail(run, BackupFailure.INTERRUPTED)
            count += 1
        for run in selectors.lock_stale_queued_runs(now - STALE_QUEUED_AFTER):
            _fail(run, BackupFailure.NEVER_STARTED)
            count += 1
    return count


def _fail(run: BackupRun, code: str, exit_status: int | None = None) -> BackupRun:
    return _finish(run, status_=BackupStatus.FAILED, error_code=code, error=failure_message(code, exit_status))


def _claim() -> BackupRun | None:
    with transaction.atomic():
        run = selectors.lock_oldest_queued()
        if run is None:
            return None
        run.status = BackupStatus.RUNNING
        run.started_at = timezone.now()
        run.save(update_fields=["status", "started_at", "updated_at"])
    return run


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_HASH_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _remove(path: Path) -> bool:
    """Delete ``path`` if it exists; False (and a log line) if it could not be."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove %s", path.name)
        return False
    return True


@transaction.atomic
def _finish(run: BackupRun, *, status_: str, error: str = "", error_code: str = "", **fields: Any) -> BackupRun:
    run.status = status_
    run.is_open = False
    run.finished_at = timezone.now()
    run.error = error
    run.error_code = error_code
    for name, value in fields.items():
        setattr(run, name, value)
    run.save()
    if status_ == BackupStatus.SUCCEEDED:
        _audit("backup_succeeded", run, f"Database backup {run.file_name} written ({run.size_bytes} bytes).")
    else:
        _audit("backup_failed", run, f"Database backup failed: {error}", success=False)
    return run


def _execute(run: BackupRun) -> BackupRun:
    directory = backup_dir()
    name = backup_file_name(run)
    final = directory / name
    partial = directory / (name + PARTIAL_SUFFIX)
    try:
        directory.mkdir(mode=BACKUP_DIR_MODE, parents=True, exist_ok=True)
        os.chmod(directory, BACKUP_DIR_MODE)
    except OSError:
        logger.exception("Backup directory %s is not writable", directory)
        return _fail(run, BackupFailure.DIRECTORY_UNWRITABLE)
    try:
        dump_database(partial)
        os.chmod(partial, BACKUP_FILE_MODE)
        os.replace(partial, final)
        size = final.stat().st_size
        checksum = _sha256(final)
    except PgDumpError as exc:
        _remove(partial)
        return _finish(run, status_=BackupStatus.FAILED, error_code=exc.code, error=exc.reason)
    except OSError:
        logger.exception("Writing backup %s failed", name)
        _remove(partial)
        _remove(final)
        return _fail(run, BackupFailure.DIRECTORY_UNWRITABLE)
    return _finish(run, status_=BackupStatus.SUCCEEDED, file_name=name, size_bytes=size, sha256=checksum)


def prune_backups(*, keep: int | None = None) -> int:
    """Keep the newest ``keep`` (default ``settings.BACKUP_KEEP``) successful
    dumps on disk; delete the older files and mark their runs. Only files named
    like a dump inside ``BACKUP_DIR`` are ever deleted."""
    keep = settings.BACKUP_KEEP if keep is None else keep
    directory = backup_dir()
    pruned = 0
    for run in selectors.kept_backups()[max(keep, 1) :]:
        if BACKUP_FILE_PATTERN.match(run.file_name) and not _remove(directory / run.file_name):
            continue  # still on disk: try again after the next backup
        run.file_deleted_at = timezone.now()
        run.save(update_fields=["file_deleted_at", "updated_at"])
        pruned += 1
    return pruned


def process_next_run() -> BackupRun | None:
    """One job cycle: recover stale runs, run the oldest queued one, prune.
    Returns the run processed, or None when nothing was queued."""
    fail_stale_runs()
    run = _claim()
    if run is None:
        return None
    run = _execute(run)
    if run.status == BackupStatus.SUCCEEDED:
        prune_backups()
    return run
