"""Environment selection must fail closed (security audit S4).

`core.settings.__init__` auto-selects a settings module from ENVIRONMENT. A
process that never states its environment, or states an unknown one, must not
silently boot development settings (DEBUG=True). Each case runs in a
subprocess because settings modules are import-once state.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from django.test import SimpleTestCase

BACKEND_DIR = Path(__file__).resolve().parents[2]

# The repo-root .env is a local-tooling convenience and is deliberately untracked
# (§10 keeps every .env out of git, examples included), so it is present on a
# developer's machine and absent in CI. Both states are legitimate and each makes
# a *different* assertion true about an unset ENVIRONMENT, so the two cases below
# are selected on the fixture rather than one of them being left to fail wherever
# the fixture does not match. The security-relevant half -- fail closed with no
# .env to fall back on -- is the one that runs in CI.
ROOT_DOTENV = BACKEND_DIR.parent / ".env"
HAS_ROOT_DOTENV = ROOT_DOTENV.exists()


def _import_settings(environment: str | None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "DJANGO_SETTINGS_MODULE")}
    if environment is not None:
        env["ENVIRONMENT"] = environment
    return subprocess.run(
        [sys.executable, "-c", "import core.settings as s; print('DEBUG=%s' % s.DEBUG)"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


class SettingsSelectionTests(SimpleTestCase):
    def test_unknown_environment_refuses_to_boot(self) -> None:
        result = _import_settings("bogus")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)
        self.assertIn("'bogus'", result.stderr)

    @unittest.skipUnless(HAS_ROOT_DOTENV, "no repo-root .env on this machine (expected in CI)")
    def test_unset_environment_falls_back_to_repo_root_dotenv(self) -> None:
        # The repo-root .env pins ENVIRONMENT=development for local tooling; an
        # unset process env resolves through it instead of a hardcoded default.
        result = _import_settings(None)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("DEBUG=True", result.stdout)

    @unittest.skipIf(HAS_ROOT_DOTENV, "repo-root .env present, so the fallback resolves it")
    def test_unset_environment_without_dotenv_refuses_to_boot(self) -> None:
        # The S4 property itself: with nothing stating the environment and no .env
        # to fall back on, settings must refuse to boot rather than quietly serving
        # development defaults (DEBUG=True) to whatever imported them.
        result = _import_settings(None)
        self.assertNotEqual(result.returncode, 0, msg=result.stdout)
        self.assertIn("ImproperlyConfigured", result.stderr)
        self.assertIn("ENVIRONMENT is unset or invalid", result.stderr)

    def test_testing_environment_selects_testing_settings(self) -> None:
        result = _import_settings("testing")
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("DEBUG=True", result.stdout)
