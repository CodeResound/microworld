"""PostgreSQL-backed variant of the testing settings (§18).

``core.settings.testing`` runs the suite on in-memory SQLite, which is fast and
needs no service — but SQLite does not share PostgreSQL's semantics for the two
things this project's transaction-sensitive code depends on:

* a failed statement aborts the *enclosing* transaction until a savepoint is
  rolled back (SQLite absorbs it, so a missing savepoint is invisible), and
* ``SELECT ... FOR UPDATE`` actually locks a row (on SQLite it compiles to
  nothing, so a row-lock race passes just as happily against unlocked code).

Both have already produced real defects in ``authenticate`` — see that app's
``docs/DEBUG_HISTORY.md`` (2026-08-01) — and both were fixed with the fix
unprovable by the suite. This module is what makes them provable. Tests that
need it guard themselves with ``connection.vendor == "postgresql"`` and skip
under the default SQLite run, so the same files are safe in both jobs.

Usage: ``pytest --ds=core.settings.testing_postgres`` (or ``scripts/ci.sh
test-postgres``). Connection settings come from ``TEST_DB_*``/``DB_*`` in the
process environment, falling back to the repo-root ``.env.development``. Django
prefixes the database it creates with ``test_``, so a local developer database
is never touched.
"""

import os
from pathlib import Path

import decouple

_env_file = Path(__file__).resolve().parents[3] / ".env.development"
_file_config = decouple.Config(decouple.RepositoryEnv(str(_env_file))) if _env_file.exists() else None


def _db_setting(key: str, default: str) -> str:
    """Resolve one connection setting before ``.testing`` installs its placeholders.

    ``core.settings.testing`` calls ``os.environ.setdefault("DB_NAME", "test")``
    et al. so that ``base.py`` can import without a database. Those placeholders
    would resolve here too, so every lookup must happen *before* that import —
    hence this function runs at module top level, above the star import.
    """
    value = os.environ.get(f"TEST_{key}") or os.environ.get(key)
    if value:
        return value
    if _file_config is not None:
        return _file_config(key, default=default)
    return default


_POSTGRES = {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": _db_setting("DB_NAME", "microworld_dev"),
    "USER": _db_setting("DB_USER", "microworld"),
    "PASSWORD": _db_setting("DB_PASSWORD", ""),
    "HOST": _db_setting("DB_HOST", "localhost"),
    "PORT": _db_setting("DB_PORT", "5432"),
    # Per-test-case connection reuse is pointless here and interferes with the
    # multi-threaded TransactionTestCase cases, which open their own.
    "CONN_MAX_AGE": 0,
}

from .testing import *  # noqa: F401, F403, E402

DATABASES = {"default": _POSTGRES}
