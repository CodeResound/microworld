"""Enums and constants for the backups app (ROADMAP.md §21 Phase 7)."""

from __future__ import annotations

import re
from datetime import timedelta

from django.db import models


class BackupStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


# A run in one of these is "open": at most one exists at a time.
OPEN_STATUSES = (BackupStatus.QUEUED, BackupStatus.RUNNING)

# `db-<UTC stamp>-<first 8 hex of the run id>.dump`, e.g.
# db-20261209T101500Z-3e2d1c0b.dump. Retention deletes only names of this shape.
BACKUP_FILE_PATTERN = re.compile(r"^db-\d{8}T\d{6}Z-[0-9a-f]{8}\.dump$")
PARTIAL_SUFFIX = ".partial"
BACKUP_FILE_MODE = 0o600
BACKUP_DIR_MODE = 0o700

# Looked up on PATH: the PostgreSQL client package of the host (deploy.md §4).
PG_DUMP_EXECUTABLE = "pg_dump"

# pg_dump is stopped after this long; a run still `running` well past it was
# interrupted (the job was killed or the host restarted) and is marked failed.
PG_DUMP_TIMEOUT_SECONDS = 60 * 60
STALE_RUN_AFTER = timedelta(seconds=PG_DUMP_TIMEOUT_SECONDS) + timedelta(minutes=30)

FILE_NAME_MAX_LENGTH = 64
ERROR_MAX_LENGTH = 255
ERROR_CODE_MAX_LENGTH = 32
SHA256_HEX_LENGTH = 64


# A queued run the job has not picked up within this long is failed, so a
# stopped job cannot hold the one open slot (and the button) forever.
STALE_QUEUED_AFTER = timedelta(minutes=30)


class BackupFailure(models.TextChoices):
    """Why a run failed: the stable machine code stored in ``error_code``."""

    NOT_POSTGRES = "not_postgres", "The database is not PostgreSQL; pg_dump cannot back it up."
    PG_DUMP_MISSING = "pg_dump_missing", "pg_dump is not installed on the server."
    TIMED_OUT = "timed_out", "pg_dump did not finish within 60 minutes."
    DIRECTORY_UNWRITABLE = "directory_unwritable", "The backup directory could not be written."
    DUMP_FAILED = "dump_failed", "pg_dump failed; see the server log."
    INTERRUPTED = "interrupted", "Interrupted before it finished."
    NEVER_STARTED = "never_started", "Never started: the server's backup job did not pick it up within 30 minutes."


def failure_message(code: str, exit_status: int | None = None) -> str:
    """The secret-free sentence stored in ``error`` for a failure code."""
    if code == BackupFailure.DUMP_FAILED and exit_status is not None:
        return f"pg_dump failed (exit status {exit_status}); see the server log."
    return str(BackupFailure(code).label)


class ErrorCode:
    RUN_IN_PROGRESS = "BACKUPS_RUN_IN_PROGRESS"
