"""The backup endpoints through HTTP (ROADMAP.md §21 Phase 7): superadmin-only
trigger, history and run detail, with the standard envelopes."""

from __future__ import annotations

from audit.models import AuditEvent
from authenticate.constants import AuthorityType
from customers.tests.factories import customer_client, make_customer
from django.urls import reverse
from inventory.tests.factories import make_user, token_for
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from backups.constants import BackupStatus, ErrorCode
from backups.models import BackupRun

_RUN_KEYS = {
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
}


def _client(user) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(user)}")
    return client


class BackupEndpointTests(APITestCase):
    def setUp(self) -> None:
        self.owner = make_user("backup-owner", AuthorityType.SUPERADMIN)
        self.root = _client(self.owner)
        self.admin = _client(make_user("backup-admin"))
        self.runs_url = reverse("v1:backups:admin-runs")

    def assert_error(self, response, http_status: int, code: str) -> None:
        self.assertEqual(response.status_code, http_status, response.data)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], code)
        self.assertIn("meta", response.data)

    def test_queue_a_backup(self) -> None:
        response = self.root.post(self.runs_url, format="json")
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.data)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["message"], "Backup queued.")
        data = response.data["data"]
        self.assertEqual(set(data), _RUN_KEYS)
        self.assertEqual(data["status"], BackupStatus.QUEUED)
        self.assertEqual(data["requested_by"], {"id": str(self.owner.id), "username": "backup-owner"})
        self.assertIsNone(data["started_at"])
        self.assertIsNone(data["duration_seconds"])
        self.assertEqual(data["file_name"], "")
        self.assertFalse(data["is_file_kept"])
        self.assertTrue(
            AuditEvent.objects.filter(app_label="backups", action="backup_requested", entity_id=data["id"]).exists()
        )

    def test_a_second_request_is_refused_while_one_is_open(self) -> None:
        first = self.root.post(self.runs_url, format="json").data["data"]
        second = self.root.post(self.runs_url, format="json")
        self.assert_error(second, status.HTTP_409_CONFLICT, ErrorCode.RUN_IN_PROGRESS)
        self.assertEqual(second.data["error"]["details"], {"run": [first["id"]]})
        self.assertEqual(BackupRun.objects.count(), 1)
        BackupRun.objects.filter(pk=first["id"]).update(status=BackupStatus.RUNNING)
        self.assert_error(
            self.root.post(self.runs_url, format="json"), status.HTTP_409_CONFLICT, ErrorCode.RUN_IN_PROGRESS
        )
        BackupRun.objects.filter(pk=first["id"]).update(status=BackupStatus.FAILED, is_open=False)
        self.assertEqual(self.root.post(self.runs_url, format="json").status_code, status.HTTP_202_ACCEPTED)

    def test_body_is_ignored(self) -> None:
        # The trigger takes no input; whatever is sent cannot shape the dump.
        response = self.root.post(
            self.runs_url, {"file_name": "../../etc/passwd", "status": "succeeded"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(response.data["data"]["status"], BackupStatus.QUEUED)
        self.assertEqual(response.data["data"]["file_name"], "")

    def test_history_newest_first_and_detail(self) -> None:
        older = BackupRun.objects.create(requested_by=self.owner, status=BackupStatus.FAILED, is_open=False, error="x")
        newer = BackupRun.objects.create(requested_by=None)
        listed = self.root.get(self.runs_url)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual([row["id"] for row in listed.data["data"]], [str(newer.id), str(older.id)])
        self.assertEqual(listed.data["meta"]["count"], 2)
        self.assertIn("page_size", listed.data["meta"])
        self.assertIsNone(listed.data["data"][0]["requested_by"])

        detail = self.root.get(reverse("v1:backups:admin-run-detail", args=[older.id]))
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["data"]["error"], "x")

    def test_not_found(self) -> None:
        for pk in ("nope", "00000000-0000-0000-0000-000000000000"):
            response = self.root.get(reverse("v1:backups:admin-run-detail", args=[pk]))
            self.assert_error(response, status.HTTP_404_NOT_FOUND, "NOT_FOUND")

    def test_auth_failure(self) -> None:
        for response in (APIClient().get(self.runs_url), APIClient().post(self.runs_url, format="json")):
            self.assert_error(response, status.HTTP_401_UNAUTHORIZED, "AUTHENTICATION_REQUIRED")

    def test_admin_and_customer_are_refused(self) -> None:
        run = BackupRun.objects.create(requested_by=self.owner)
        for response in (
            self.admin.get(self.runs_url),
            self.admin.post(self.runs_url, format="json"),
            self.admin.get(reverse("v1:backups:admin-run-detail", args=[run.id])),
        ):
            self.assert_error(response, status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")
        self.assertEqual(BackupRun.objects.count(), 1)
        shopper = customer_client(make_customer("backup-shopper@example.com"))
        refused = shopper.get(self.runs_url)
        self.assertIn(refused.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertFalse(refused.data["success"])
