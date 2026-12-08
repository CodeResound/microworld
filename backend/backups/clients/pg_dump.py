"""The pg_dump client (CLAUDE.md §16): the one place this app runs an outside program.

Contract:
- Request: ``dump_database(destination)`` runs
  ``pg_dump --format=custom --no-owner --file=<destination>`` against the
  ``default`` database, with the host, port, user and database name from
  ``settings.DATABASES`` as arguments. The password is passed in the
  ``PGPASSWORD`` environment variable of the child process only: never on the
  command line (other users on the host can read argv), never logged.
- Response: nothing; the dump is the file at ``destination``.
- Failure: ``PgDumpError`` with a fixed, secret-free reason. pg_dump's own
  stderr goes to the server log (truncated), never to the API.
- Timeout: ``PG_DUMP_TIMEOUT_SECONDS``; the connection attempt gives up after
  10 seconds (``PGCONNECT_TIMEOUT``).
- Retry: none here. A failed run stays failed; the superadmin asks again.
- Security: no shell; the argument list is built from settings, never from a
  request. SDK: none (the PostgreSQL client binary on the host).
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from django.conf import settings

from backups.constants import PG_DUMP_EXECUTABLE, PG_DUMP_TIMEOUT_SECONDS, BackupFailure, failure_message

logger = logging.getLogger(__name__)

_STDERR_LOG_LIMIT = 2000


class PgDumpError(Exception):
    """pg_dump could not produce the dump. ``code`` is a ``BackupFailure`` value;
    ``reason`` is its secret-free sentence, safe to store and show."""

    def __init__(self, code: str, *, exit_status: int | None = None) -> None:
        self.code = code
        self.reason = failure_message(code, exit_status)
        super().__init__(self.reason)


def build_command(destination: Path, db: dict[str, Any] | None = None) -> tuple[list[str], dict[str, str]]:
    """The argument list and child environment for one dump of ``db`` (default:
    the ``default`` database settings)."""
    db = settings.DATABASES["default"] if db is None else db
    if "postgresql" not in db.get("ENGINE", ""):
        raise PgDumpError(BackupFailure.NOT_POSTGRES)
    executable = shutil.which(PG_DUMP_EXECUTABLE)
    if executable is None:
        raise PgDumpError(BackupFailure.PG_DUMP_MISSING)
    command = [executable, "--format=custom", "--no-owner", f"--file={destination}"]
    if db.get("HOST"):
        command.append(f"--host={db['HOST']}")
    if db.get("PORT"):
        command.append(f"--port={db['PORT']}")
    if db.get("USER"):
        command.append(f"--username={db['USER']}")
    command.append("--no-password")
    command.append(f"--dbname={db['NAME']}")
    env = {**os.environ, "PGCONNECT_TIMEOUT": "10"}
    env.pop("PGPASSWORD", None)
    if db.get("PASSWORD"):
        env["PGPASSWORD"] = str(db["PASSWORD"])
    return command, env


def dump_database(
    destination: Path, *, timeout: int = PG_DUMP_TIMEOUT_SECONDS, db: dict[str, Any] | None = None
) -> None:
    """Write a custom-format dump of the database (default: ``default``) to ``destination``."""
    command, env = build_command(destination, db)
    try:
        result = subprocess.run(  # noqa: S603 — fixed argv built from settings, no shell
            command, env=env, capture_output=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise PgDumpError(BackupFailure.TIMED_OUT) from exc
    except OSError as exc:
        raise PgDumpError(BackupFailure.PG_DUMP_MISSING) from exc
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace")[-_STDERR_LOG_LIMIT:]
        logger.error("pg_dump exited with status %s: %s", result.returncode, stderr.strip())
        raise PgDumpError(BackupFailure.DUMP_FAILED, exit_status=result.returncode)
