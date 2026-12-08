"""Regression test: ``reset_dev_data`` must refuse outside development settings.

Until 2026-09-27 the guard read ``os.environ.get("ENVIRONMENT", "development")``.
A production process started with ``DJANGO_SETTINGS_MODULE=core.settings.production``
and no ``ENVIRONMENT`` variable therefore passed it, and ``reset_dev_data --force``
wiped the live database — every ``User`` included. The guard now reads the loaded
settings (``settings.DEBUG``), the same check every ``seed_demo_*`` command uses.

See ``core/docs/DEBUG_HISTORY.md`` (2026-09-27).
"""

from __future__ import annotations

import os
from io import StringIO
from unittest import mock

from authenticate.constants import AuthorityType
from authenticate.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from inventory.tests.factories import make_user


def _environ_without(name: str) -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if key != name}


class TestResetDevDataGuard(TestCase):
    def setUp(self) -> None:
        make_user("owner", AuthorityType.SUPERADMIN)

    @override_settings(DEBUG=False)
    def test_production_settings_with_environment_unset_refuse_and_delete_nothing(self) -> None:
        with mock.patch.dict(os.environ, _environ_without("ENVIRONMENT"), clear=True):
            with self.assertRaises(CommandError):
                call_command("reset_dev_data", "--force", stdout=StringIO())
        self.assertEqual(User.objects.count(), 1)

    @override_settings(DEBUG=False)
    def test_a_stale_development_environment_variable_does_not_override_settings(self) -> None:
        with mock.patch.dict(os.environ, {"ENVIRONMENT": "development"}):
            with self.assertRaises(CommandError):
                call_command("reset_dev_data", "--force", stdout=StringIO())
        self.assertEqual(User.objects.count(), 1)

    @override_settings(DEBUG=True)
    def test_development_settings_still_run(self) -> None:
        out = StringIO()
        call_command("reset_dev_data", "--dry-run", stdout=out)
        self.assertIn("[DRY RUN]", out.getvalue())
        self.assertEqual(User.objects.count(), 1)


class TestResetDevDataProtectedRows(TestCase):
    """ROADMAP.md §3.13 item 6: a populated catalogue holds PROTECT references
    (category → department, product → brand/category/type). The reset used to
    stop at the first one with ProtectedError, half-wiped."""

    @override_settings(DEBUG=True)
    def test_a_populated_catalogue_is_cleared_completely(self) -> None:
        from inventory.models import Brand, Category, Department, Product, ProductType
        from inventory.tests.factories import make_product, make_taxonomy

        owner = make_user("owner", AuthorityType.SUPERADMIN)
        make_product(make_taxonomy(), owner, stock=0)

        call_command("reset_dev_data", "--force", stdout=StringIO())

        for model in (Product, Brand, Category, Department, ProductType, User):
            self.assertEqual(model.objects.count(), 0, model.__name__)
