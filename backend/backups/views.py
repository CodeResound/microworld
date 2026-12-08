"""Thin views for the backups app (§6): queue a database backup and read the
run history. Every endpoint is superadmin-only (``core.permissions.
require_superadmin``, declared ``requires_superadmin`` in ``registry.py``).
No endpoint returns a dump, a path or a way to restore (concepts/backups.txt).
"""

from __future__ import annotations

import uuid
from typing import Any

from core.pagination import StandardPagination
from core.permissions import IsStaff, require_superadmin
from core.responses import error_response, success_response
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from backups import selectors, services
from backups.exceptions import BackupsError
from backups.models import BackupRun
from backups.serializers import BackupRunSerializer


def _run_or_404(pk: Any) -> BackupRun:
    try:
        run_id = uuid.UUID(str(pk))
    except (TypeError, ValueError) as exc:
        raise NotFound from exc
    run = selectors.get_run(run_id)
    if run is None:
        raise NotFound
    return run


class BackupRunListView(APIView):
    """GET/POST /api/v1/backups/admin/runs/ — the run history, and queue a run (superadmin)."""

    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        require_superadmin(request)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.list_runs(), request)
        return paginator.get_paginated_response(BackupRunSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        require_superadmin(request)
        try:
            run = services.request_backup(actor=request.user)
        except BackupsError as exc:
            return error_response(exc.code, exc.message, details=exc.details or None, http_status=exc.http_status)
        return success_response(
            BackupRunSerializer(selectors.get_run(run.pk)).data,
            message="Backup queued.",
            http_status=status.HTTP_202_ACCEPTED,
        )


class BackupRunDetailView(APIView):
    """GET /api/v1/backups/admin/runs/<id>/ — one run, for polling (superadmin)."""

    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        require_superadmin(request)
        return success_response(BackupRunSerializer(_run_or_404(pk)).data)
