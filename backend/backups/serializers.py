"""Response shaping for the backups app. The trigger takes no body, so there is
no write serializer."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from backups.constants import BackupStatus
from backups.models import BackupRun


class BackupRunSerializer(serializers.ModelSerializer):
    requested_by = serializers.SerializerMethodField()
    requested_at = serializers.DateTimeField(source="created_at", read_only=True)
    duration_seconds = serializers.SerializerMethodField()
    is_file_kept = serializers.SerializerMethodField()

    class Meta:
        model = BackupRun
        fields = [
            "id",
            "status",
            "requested_by",
            "requested_at",
            "started_at",
            "finished_at",
            "duration_seconds",
            "file_name",
            "size_bytes",
            "sha256",
            "is_file_kept",
            "file_deleted_at",
            "error_code",
            "error",
        ]
        read_only_fields = fields

    def get_requested_by(self, obj: BackupRun) -> dict[str, Any] | None:
        user = obj.requested_by
        if user is None:
            return None
        return {"id": str(user.id), "username": user.username}

    def get_duration_seconds(self, obj: BackupRun) -> int | None:
        if obj.started_at is None or obj.finished_at is None:
            return None
        return max(0, round((obj.finished_at - obj.started_at).total_seconds()))

    def get_is_file_kept(self, obj: BackupRun) -> bool:
        return obj.status == BackupStatus.SUCCEEDED and obj.file_deleted_at is None
