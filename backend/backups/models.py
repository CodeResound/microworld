"""Data models for the backups app. See ``backups/docs/DATA_CONTRACT.md``.

A BackupRun is one request for an on-demand database backup: who asked, its
progress, and the dump it produced. The dump itself lives on the server's disk
(``settings.BACKUP_DIR``) and is never served over HTTP (``concepts/backups.txt``).
"""

from __future__ import annotations

from core.models import BaseModel
from django.conf import settings
from django.db import models
from django.db.models import Q

from backups.constants import (
    ERROR_CODE_MAX_LENGTH,
    ERROR_MAX_LENGTH,
    FILE_NAME_MAX_LENGTH,
    OPEN_STATUSES,
    SHA256_HEX_LENGTH,
    BackupFailure,
    BackupStatus,
)


class BackupRun(BaseModel):
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    status = models.CharField(max_length=16, choices=BackupStatus.choices, default=BackupStatus.QUEUED)
    # True exactly while the run is queued or running; the unique constraint on
    # it is what keeps a second open run out, even under concurrent requests.
    is_open = models.BooleanField(default=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    file_name = models.CharField(max_length=FILE_NAME_MAX_LENGTH, blank=True, default="")
    size_bytes = models.BigIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=SHA256_HEX_LENGTH, blank=True, default="")
    error_code = models.CharField(
        max_length=ERROR_CODE_MAX_LENGTH, choices=BackupFailure.choices, blank=True, default=""
    )
    error = models.CharField(max_length=ERROR_MAX_LENGTH, blank=True, default="")
    file_deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["is_open"], condition=Q(is_open=True), name="uniq_backup_one_open"),
            models.CheckConstraint(
                condition=(
                    Q(is_open=True, status__in=OPEN_STATUSES) | (Q(is_open=False) & ~Q(status__in=OPEN_STATUSES))
                ),
                name="chk_backup_open_matches_status",
            ),
        ]

    def __str__(self) -> str:
        return f"Backup {self.created_at:%Y-%m-%d %H:%M} ({self.status})"
