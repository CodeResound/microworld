"""Deployed settings keep the probes reachable and log safely under many processes (deploy.md §10 (Process model), deploy.md §15 (Health endpoints)).

Subprocess-based, like test_production_throttle_cache: settings modules are
import-once state, so each environment boots in its own interpreter.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from core import __version__
from core.tests.test_production_throttle_cache import _BASE_ENV

BACKEND_DIR = Path(__file__).resolve().parents[2]

_PROBE = """
import json, django
django.setup()
from django.conf import settings
from django.test import Client
client = Client()
print(json.dumps({
    "health": client.get("/health/", HTTP_HOST="localhost").status_code,
    "ready_redirects": client.get("/ready/", HTTP_HOST="localhost").status_code == 301,
    "api": client.get("/api/v1/inventory/public/navigation/", HTTP_HOST="localhost").status_code,
    "root_handlers": settings.LOGGING["root"]["handlers"],
    "logger_handlers": sorted({h for lg in settings.LOGGING["loggers"].values() for h in lg["handlers"]}),
    "file_handler": "rotating_file" in settings.LOGGING["handlers"],
}))
"""


def _boot(environment: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "DJANGO_SETTINGS_MODULE")}
    env.update(_BASE_ENV)
    env.update(ENVIRONMENT=environment, CACHE_BACKEND="django.core.cache.backends.locmem.LocMemCache")
    env.update(THROTTLE_SINGLE_WORKER="true", DJANGO_SETTINGS_MODULE="core.settings")
    result = subprocess.run(
        [sys.executable, "-c", _PROBE], cwd=str(BACKEND_DIR), env=env, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


class DeployedSettingsTests(SimpleTestCase):
    def test_plain_http_probes_are_not_redirected_but_the_api_is(self) -> None:
        for environment in ("production", "staging"):
            with self.subTest(environment=environment):
                seen = _boot(environment)
                self.assertEqual(seen["health"], 200)
                self.assertFalse(seen["ready_redirects"])
                self.assertEqual(seen["api"], 301)

    def test_logging_goes_to_stdout_only(self) -> None:
        for environment in ("production", "staging"):
            with self.subTest(environment=environment):
                seen = _boot(environment)
                self.assertEqual(seen["root_handlers"], ["console"])
                self.assertEqual(seen["logger_handlers"], ["console"])
                self.assertFalse(seen["file_handler"])


class HealthVersionTests(APITestCase):
    def test_health_reports_the_running_version(self) -> None:
        version_file = (BACKEND_DIR.parent / "VERSION").read_text(encoding="utf-8").strip()
        body = self.client.get("/health/").json()
        self.assertEqual(body, {"status": "ok", "version": version_file})
        self.assertEqual(__version__, version_file)


class SecretKeyRotationTests(SimpleTestCase):
    def test_a_link_signed_with_the_previous_key_still_verifies(self) -> None:
        from django.core import signing
        from django.test import override_settings

        with override_settings(SECRET_KEY="old-key-for-this-test-only-0123456789"):
            token = signing.dumps({"c": 1}, salt="rotation-test")
        with override_settings(
            SECRET_KEY="new-key-for-this-test-only-0123456789",
            SECRET_KEY_FALLBACKS=["old-key-for-this-test-only-0123456789"],
        ):
            self.assertEqual(signing.loads(token, salt="rotation-test"), {"c": 1})
        with override_settings(SECRET_KEY="new-key-for-this-test-only-0123456789", SECRET_KEY_FALLBACKS=[]):
            with self.assertRaises(signing.BadSignature):
                signing.loads(token, salt="rotation-test")

    def test_fallbacks_are_read_from_the_environment(self) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "DJANGO_SETTINGS_MODULE")}
        env.update(_BASE_ENV, CACHE_BACKEND="django.core.cache.backends.db.DatabaseCache")
        env.update(SECRET_KEY_FALLBACKS="older-one,oldest-one")
        result = subprocess.run(
            [sys.executable, "-c", "import core.settings as s; print(s.SECRET_KEY_FALLBACKS)"],
            cwd=str(BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("['older-one', 'oldest-one']", result.stdout)


class CacheCapacityTests(SimpleTestCase):
    def test_the_cache_keeps_enough_entries_for_rate_limit_counters(self) -> None:
        from django.conf import settings

        self.assertGreaterEqual(settings.CACHES["default"]["OPTIONS"]["MAX_ENTRIES"], 10000)


class EmptyRequiredValueTests(SimpleTestCase):
    """A required line copied from the example but left blank refuses to start (deploy.md §7 (Environment contract))."""

    def _boot(self, environment: str, **overrides: str) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "DJANGO_SETTINGS_MODULE")}
        env.update(_BASE_ENV, ENVIRONMENT=environment, CACHE_BACKEND="django.core.cache.backends.db.DatabaseCache")
        env.update(overrides)
        return subprocess.run(
            [sys.executable, "-c", "import core.settings"],
            cwd=str(BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_each_blank_required_value_is_named(self) -> None:
        for environment in ("production", "staging"):
            for name in (
                "DEFAULT_FROM_EMAIL",
                "MFA_BACKUP_CODE_KEY",
                "CORS_ALLOWED_ORIGINS",
                "ALLOWED_HOSTS",
            ):
                with self.subTest(environment=environment, name=name):
                    result = self._boot(environment, **{name: ""})
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Required setting(s) empty", result.stderr)
                    self.assertIn(name, result.stderr)

    def test_smtp_is_optional(self) -> None:
        """No EMAIL_HOST boots with delivery off; DEFAULT_FROM_EMAIL is then not needed (2026-12-09)."""
        probe = (
            "import django; django.setup(); from django.conf import settings; print(settings.EMAIL_DELIVERY_ENABLED)"
        )
        cases = {
            "blank host": {"EMAIL_HOST": ""},
            "no host, no sender": {"EMAIL_HOST": None, "DEFAULT_FROM_EMAIL": None},
        }
        for environment in ("production", "staging"):
            for label, overrides in cases.items():
                with self.subTest(environment=environment, case=label):
                    env = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "DJANGO_SETTINGS_MODULE")}
                    env.update(_BASE_ENV, ENVIRONMENT=environment, DJANGO_SETTINGS_MODULE="core.settings")
                    env.update(CACHE_BACKEND="django.core.cache.backends.db.DatabaseCache")
                    for name, value in overrides.items():
                        if value is None:
                            env.pop(name, None)
                        else:
                            env[name] = value
                    result = subprocess.run(
                        [sys.executable, "-c", probe],
                        cwd=str(BACKEND_DIR),
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip().splitlines()[-1], "False")

    def test_delivery_off_passes_the_deploy_check_for_mail(self) -> None:
        """deploy.md §11 (Deploy sequence) step 5: a dummy mailer is not mail.E001 while SMTP is off (2026-12-12)."""
        probe = (
            "import json, django; django.setup(); from django.conf import settings; "
            "from django.core.checks import run_checks; "
            "ids = sorted({m.id for m in run_checks(include_deployment_checks=True) if m.id.startswith('mail.') and not m.is_silenced()}); "
            "print(json.dumps({'mail_ids': ids, 'silenced': 'mail.E001' in settings.SILENCED_SYSTEM_CHECKS}))"
        )
        expected = {"": {"mail_ids": [], "silenced": True}, "smtp.example.com": {"mail_ids": [], "silenced": False}}
        for environment in ("production", "staging"):
            for host, want in expected.items():
                with self.subTest(environment=environment, email_host=host or "blank"):
                    env = {k: v for k, v in os.environ.items() if k not in ("ENVIRONMENT", "DJANGO_SETTINGS_MODULE")}
                    env.update(_BASE_ENV, ENVIRONMENT=environment, DJANGO_SETTINGS_MODULE="core.settings")
                    env.update(CACHE_BACKEND="django.core.cache.backends.db.DatabaseCache", EMAIL_HOST=host)
                    result = subprocess.run(
                        [sys.executable, "-c", probe],
                        cwd=str(BACKEND_DIR),
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout.strip().splitlines()[-1]), want)

    def test_complete_values_boot(self) -> None:
        for environment in ("production", "staging"):
            with self.subTest(environment=environment):
                self.assertEqual(self._boot(environment).returncode, 0)
