"""``DB_STATEMENT_TIMEOUT_MS`` bounds a query in PostgreSQL, not only in gunicorn.

gunicorn kills a worker that runs past its 30-second timeout, but the query that
worker started keeps running in PostgreSQL, holding locks and a connection
nobody is waiting for. The setting passes ``-c statement_timeout=<ms>`` in the
connection ``options`` so the server cancels the statement itself.

Off by default (``0``): the variable is set only on the web unit
(deploy/systemd/microworld-web.service), so migrations, the email worker and
scheduled jobs are never cut short. A negative value refuses to start rather
than being read as "off".

Subprocess-based, like test_deploy_settings: settings are import-once state.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

from core.tests.test_production_throttle_cache import _BASE_ENV

BACKEND_DIR = Path(__file__).resolve().parents[2]

_PRINT_OPTIONS = "import json, core.settings as s; print(json.dumps(s.DATABASES['default'].get('OPTIONS', 'absent')))"


def _boot(environment: str, **overrides: str) -> subprocess.CompletedProcess:
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("ENVIRONMENT", "DJANGO_SETTINGS_MODULE", "DB_STATEMENT_TIMEOUT_MS")
    }
    env.update(_BASE_ENV, ENVIRONMENT=environment, CACHE_BACKEND="django.core.cache.backends.db.DatabaseCache")
    env.update(overrides)
    return subprocess.run(
        [sys.executable, "-c", _PRINT_OPTIONS],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _options(environment: str, **overrides: str) -> object:
    result = _boot(environment, **overrides)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


class StatementTimeoutSettingTests(SimpleTestCase):
    def test_unset_leaves_the_connection_options_untouched(self) -> None:
        for environment in ("production", "staging"):
            with self.subTest(environment=environment):
                self.assertEqual(_options(environment), "absent")

    def test_zero_means_off(self) -> None:
        self.assertEqual(_options("production", DB_STATEMENT_TIMEOUT_MS="0"), "absent")

    def test_a_positive_value_sets_the_server_side_timeout(self) -> None:
        for environment in ("production", "staging"):
            with self.subTest(environment=environment):
                self.assertEqual(
                    _options(environment, DB_STATEMENT_TIMEOUT_MS="25000"),
                    {"options": "-c statement_timeout=25000"},
                )

    def test_a_negative_value_refuses_to_start(self) -> None:
        result = _boot("production", DB_STATEMENT_TIMEOUT_MS="-1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DB_STATEMENT_TIMEOUT_MS", result.stderr)
