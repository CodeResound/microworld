"""The backup job (ROADMAP.md §21 Phase 7): claiming, running, failing,
recovering interrupted runs and retention, with pg_dump replaced by a fake."""

from __future__ import annotations

import hashlib
import shutil
import stat
import subprocess
import tempfile
from contextlib import nullcontext
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

from audit.models import AuditEvent
from authenticate.constants import AuthorityType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from inventory.tests.factories import make_user

from backups import services
from backups.clients import pg_dump
from backups.constants import BackupFailure, BackupStatus
from backups.exceptions import BackupsError
from backups.models import BackupRun

_DUMP = b"PGDMP fake custom-format dump"


def _fake_dump(destination: Path, **_: object) -> None:
    Path(destination).write_bytes(_DUMP)


class _Base(TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="backups-test-")) / "store"
        self.addCleanup(shutil.rmtree, self.dir.parent, ignore_errors=True)
        override = override_settings(BACKUP_DIR=str(self.dir), BACKUP_KEEP=3)
        override.enable()
        self.addCleanup(override.disable)
        self.owner = make_user("backup-svc-owner", AuthorityType.SUPERADMIN)


class RequestTests(_Base):
    def test_one_open_run_at_a_time(self) -> None:
        run = services.request_backup(actor=self.owner)
        self.assertEqual(run.status, BackupStatus.QUEUED)
        self.assertTrue(run.is_open)
        with self.assertRaises(BackupsError) as caught:
            services.request_backup(actor=self.owner)
        self.assertEqual(caught.exception.http_status, 409)
        self.assertEqual(caught.exception.details, {"run": [str(run.id)]})

    def test_the_database_refuses_a_second_open_run(self) -> None:
        # The constraint, not the pre-check, is what holds under a race.
        services.request_backup(actor=self.owner)
        with mock.patch("backups.services.selectors.open_run", side_effect=[None, BackupRun.objects.get()]):
            with self.assertRaises(BackupsError):
                services.request_backup(actor=self.owner)
        self.assertEqual(BackupRun.objects.count(), 1)


@mock.patch("backups.services.dump_database", side_effect=_fake_dump)
class ProcessTests(_Base):
    def test_nothing_queued(self, dump: mock.Mock) -> None:
        self.assertIsNone(services.process_next_run())
        dump.assert_not_called()

    def test_success_records_the_file(self, dump: mock.Mock) -> None:
        queued = services.request_backup(actor=self.owner)
        run = services.process_next_run()
        self.assertEqual(run.pk, queued.pk)
        self.assertEqual(run.status, BackupStatus.SUCCEEDED)
        self.assertFalse(run.is_open)
        self.assertRegex(run.file_name, rf"^db-\d{{8}}T\d{{6}}Z-{queued.id.hex[:8]}\.dump$")
        path = self.dir / run.file_name
        self.assertEqual(path.read_bytes(), _DUMP)
        self.assertEqual(run.size_bytes, len(_DUMP))
        self.assertEqual(run.sha256, hashlib.sha256(_DUMP).hexdigest())
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.dir.stat().st_mode), 0o700)
        self.assertEqual(list(self.dir.glob("*.partial")), [])
        self.assertIsNotNone(run.started_at)
        self.assertGreaterEqual(run.finished_at, run.started_at)
        self.assertTrue(AuditEvent.objects.filter(action="backup_succeeded", entity_id=str(run.id)).exists())
        # The slot is free again.
        self.assertTrue(services.request_backup(actor=self.owner).is_open)

    def test_failure_keeps_no_partial_file(self, dump: mock.Mock) -> None:
        def broken(destination: Path, **_: object) -> None:
            Path(destination).write_bytes(b"half")
            raise pg_dump.PgDumpError(BackupFailure.DUMP_FAILED, exit_status=1)

        dump.side_effect = broken
        services.request_backup(actor=self.owner)
        run = services.process_next_run()
        self.assertEqual(run.status, BackupStatus.FAILED)
        self.assertEqual(run.error_code, BackupFailure.DUMP_FAILED)
        self.assertEqual(run.error, "pg_dump failed (exit status 1); see the server log.")
        self.assertEqual(run.file_name, "")
        self.assertEqual(list(self.dir.iterdir()), [])
        event = AuditEvent.objects.get(action="backup_failed", entity_id=str(run.id))
        self.assertFalse(event.success)

    def test_unwritable_directory(self, dump: mock.Mock) -> None:
        self.dir.parent.chmod(0o500)
        self.addCleanup(self.dir.parent.chmod, 0o700)
        services.request_backup(actor=self.owner)
        run = services.process_next_run()
        self.assertEqual(run.status, BackupStatus.FAILED)
        self.assertEqual(run.error_code, BackupFailure.DIRECTORY_UNWRITABLE)
        self.assertEqual(run.error, BackupFailure.DIRECTORY_UNWRITABLE.label)
        dump.assert_not_called()

    def test_an_interrupted_run_is_failed_and_the_next_one_runs(self, dump: mock.Mock) -> None:
        stale = services.request_backup(actor=self.owner)
        BackupRun.objects.filter(pk=stale.pk).update(
            status=BackupStatus.RUNNING, started_at=timezone.now() - timedelta(hours=3)
        )
        stale.refresh_from_db()
        self.dir.mkdir(parents=True)
        partial = self.dir / (services.backup_file_name(stale) + ".partial")
        partial.write_bytes(b"half")
        self.assertIsNone(services.process_next_run())
        stale.refresh_from_db()
        self.assertEqual(stale.status, BackupStatus.FAILED)
        self.assertEqual(stale.error_code, BackupFailure.INTERRUPTED)
        self.assertFalse(partial.exists())

    def test_a_never_started_run_stops_blocking_the_button(self, dump: mock.Mock) -> None:
        old = services.request_backup(actor=self.owner)
        BackupRun.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(minutes=31))
        fresh = services.request_backup(actor=self.owner)  # the request itself clears the stale run
        old.refresh_from_db()
        self.assertEqual(old.status, BackupStatus.FAILED)
        self.assertEqual(old.error_code, BackupFailure.NEVER_STARTED)
        self.assertIsNone(old.started_at)
        self.assertTrue(fresh.is_open)

    def test_a_recent_queued_run_still_blocks(self, dump: mock.Mock) -> None:
        services.request_backup(actor=self.owner)
        with self.assertRaises(BackupsError):
            services.request_backup(actor=self.owner)

    def test_a_recent_running_run_is_left_alone(self, dump: mock.Mock) -> None:
        run = services.request_backup(actor=self.owner)
        BackupRun.objects.filter(pk=run.pk).update(status=BackupStatus.RUNNING, started_at=timezone.now())
        self.assertIsNone(services.process_next_run())
        run.refresh_from_db()
        self.assertEqual(run.status, BackupStatus.RUNNING)

    def test_retention_keeps_the_newest(self, dump: mock.Mock) -> None:
        runs = []
        for _ in range(5):
            services.request_backup(actor=self.owner)
            runs.append(services.process_next_run())
        stray = self.dir / "notes.txt"
        stray.write_text("operator's file")
        for run in runs:
            run.refresh_from_db()
        kept = [run for run in runs if run.file_deleted_at is None]
        self.assertEqual(kept, runs[-3:])
        for run in runs[:2]:
            self.assertFalse((self.dir / run.file_name).exists())
            self.assertIsNotNone(run.file_deleted_at)
        for run in runs[-3:]:
            self.assertTrue((self.dir / run.file_name).exists())
        self.assertTrue(stray.exists())
        self.assertEqual(services.prune_backups(), 0)

    def test_a_file_that_cannot_be_deleted_stays_kept(self, dump: mock.Mock) -> None:
        for _ in range(2):
            services.request_backup(actor=self.owner)
            services.process_next_run()
        with mock.patch("backups.services._remove", return_value=False):
            self.assertEqual(services.prune_backups(keep=1), 0)
        self.assertEqual(BackupRun.objects.filter(file_deleted_at__isnull=True).count(), 2)
        self.assertEqual(services.prune_backups(keep=1), 1)

    def test_retention_never_deletes_outside_the_directory(self, dump: mock.Mock) -> None:
        outside = self.dir.parent / "precious.dump"
        outside.write_bytes(b"keep me")
        for name in ("../precious.dump", "precious.dump"):
            BackupRun.objects.create(
                status=BackupStatus.SUCCEEDED, is_open=False, file_name=name, finished_at=timezone.now()
            )
        self.assertEqual(services.prune_backups(keep=1), 1)
        self.assertTrue(outside.exists())

    def test_command(self, dump: mock.Mock) -> None:
        out = StringIO()
        call_command("run_backups", verbosity=2, stdout=out)
        self.assertIn("No backup queued.", out.getvalue())
        services.request_backup(actor=self.owner)
        call_command("run_backups", stdout=out)
        self.assertIn("written", out.getvalue())
        dump.side_effect = pg_dump.PgDumpError(BackupFailure.TIMED_OUT)
        services.request_backup(actor=self.owner)
        with self.assertRaises(CommandError):
            call_command("run_backups", stdout=out)


_PG = {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": "microworld",
    "USER": "microworld",
    "PASSWORD": "s3cret-not-on-argv",
    "HOST": "localhost",
    "PORT": "5432",
}


@mock.patch("backups.clients.pg_dump.shutil.which", return_value="/usr/bin/pg_dump")
class PgDumpClientTests(SimpleTestCase):
    def test_command_keeps_the_password_off_argv(self, which: mock.Mock) -> None:
        command, env = pg_dump.build_command(Path("/backups/db.dump.partial"), _PG)
        self.assertEqual(command[0], "/usr/bin/pg_dump")
        self.assertIn("--format=custom", command)
        self.assertIn("--no-owner", command)
        self.assertIn("--no-password", command)
        self.assertIn("--file=/backups/db.dump.partial", command)
        self.assertIn("--dbname=microworld", command)
        self.assertNotIn("s3cret-not-on-argv", " ".join(command))
        self.assertEqual(env["PGPASSWORD"], "s3cret-not-on-argv")

    def test_refusals(self, which: mock.Mock) -> None:
        with self.assertRaises(pg_dump.PgDumpError) as caught:
            pg_dump.build_command(Path("x"), {**_PG, "ENGINE": "django.db.backends.sqlite3"})
        self.assertEqual(caught.exception.code, BackupFailure.NOT_POSTGRES)
        which.return_value = None
        with self.assertRaises(pg_dump.PgDumpError) as caught:
            pg_dump.build_command(Path("x"), _PG)
        self.assertEqual(caught.exception.code, BackupFailure.PG_DUMP_MISSING)

    def test_run_failures(self, which: mock.Mock) -> None:
        cases = [
            (subprocess.TimeoutExpired("pg_dump", 1), BackupFailure.TIMED_OUT),
            (subprocess.CompletedProcess([], 1, b"", b"connection refused"), BackupFailure.DUMP_FAILED),
        ]
        for outcome, reason in cases:
            kwargs = {"side_effect": outcome} if isinstance(outcome, Exception) else {"return_value": outcome}
            with (
                self.subTest(reason=reason),
                mock.patch("backups.clients.pg_dump.subprocess.run", **kwargs),
                self.assertLogs("backups.clients.pg_dump", "ERROR")
                if reason == BackupFailure.DUMP_FAILED
                else nullcontext(),
                self.assertRaises(pg_dump.PgDumpError) as caught,
            ):
                pg_dump.dump_database(Path("x"), db=_PG)
            self.assertEqual(caught.exception.code, reason)

    def test_success(self, which: mock.Mock) -> None:
        done = subprocess.CompletedProcess([], 0, b"", b"")
        with (
            mock.patch("backups.clients.pg_dump.subprocess.run", return_value=done) as run,
        ):
            pg_dump.dump_database(Path("x"), timeout=5, db=_PG)
        self.assertEqual(run.call_args.kwargs["timeout"], 5)
        self.assertNotIn("shell", run.call_args.kwargs)
