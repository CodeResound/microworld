"""Read and lock queries for the backups app (§6)."""

from __future__ import annotations

import uuid
from datetime import datetime

from django.db.models import QuerySet

from backups.constants import BackupStatus
from backups.models import BackupRun


def list_runs() -> QuerySet[BackupRun]:
    """Every run, newest first, with the requester (one query per page)."""
    return BackupRun.objects.select_related("requested_by").order_by("-created_at", "-id")


def get_run(pk: uuid.UUID) -> BackupRun | None:
    return BackupRun.objects.select_related("requested_by").filter(pk=pk).first()


def open_run() -> BackupRun | None:
    """The queued or running run, if there is one (at most one exists)."""
    return BackupRun.objects.filter(is_open=True).first()


def lock_oldest_queued() -> BackupRun | None:
    """The oldest queued run, locked; a run another worker holds is skipped.
    Call inside a transaction."""
    return (
        BackupRun.objects.select_for_update(skip_locked=True)
        .filter(status=BackupStatus.QUEUED)
        .order_by("created_at", "id")
        .first()
    )


def lock_stale_running_runs(started_before: datetime) -> list[BackupRun]:
    """Runs still ``running`` that started before the cutoff, locked; rows another
    transaction holds are skipped. Call inside a transaction."""
    return list(
        BackupRun.objects.select_for_update(skip_locked=True).filter(
            status=BackupStatus.RUNNING, started_at__lt=started_before
        )
    )


def lock_stale_queued_runs(created_before: datetime) -> list[BackupRun]:
    """Runs still ``queued`` that were requested before the cutoff, locked; a run
    the job is claiming right now is skipped. Call inside a transaction."""
    return list(
        BackupRun.objects.select_for_update(skip_locked=True).filter(
            status=BackupStatus.QUEUED, created_at__lt=created_before
        )
    )


def kept_backups() -> list[BackupRun]:
    """Successful runs whose dump is still on disk, newest first."""
    return list(
        BackupRun.objects.filter(status=BackupStatus.SUCCEEDED, file_deleted_at__isnull=True).order_by(
            "-finished_at", "-created_at"
        )
    )
