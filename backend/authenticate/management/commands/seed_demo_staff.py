"""Seed (or remove) the demo admin accounts.

Part of the demo dataset orchestrated by ``core.seed_demo_data``. The accounts
are ordinary ``admin``-tier staff (no MFA mandate), provisioned through
``create_account`` with a known development password and no forced change, so
the admin portal can be exercised immediately. They are also the actors the
other seed commands record as authors of catalogue rows, stock movements,
moderation decisions, and payments.

Removal deletes exactly these usernames — never the bootstrapped superadmin.
Rows that referenced them (``created_by``, ``recorded_by``, ...) are SET_NULL by
the schema; append-only auth and audit events are left intact.
"""

from typing import Any

from core.demo_seed import require_development
from django.core.management.base import BaseCommand
from django.db import transaction

from authenticate.constants import AuthorityType, ProvisionedVia
from authenticate.models import User
from authenticate.selectors import get_user_by_username
from authenticate.services import create_account

DEMO_STAFF_PASSWORD = "Demo-Admin-Pass-24"

DEMO_STAFF: list[dict[str, str]] = [
    {
        "username": "demo.manager",
        "display_name": "Aarav Joshi",
        "full_name": "Aarav Joshi",
        "email": "aarav.joshi@microworld.example",
        "phone": "9851012345",
    },
    {
        "username": "demo.sales",
        "display_name": "Priya Karki",
        "full_name": "Priya Karki",
        "email": "priya.karki@microworld.example",
        "phone": "9841023456",
    },
    {
        "username": "demo.inventory",
        "display_name": "Suman Bhandari",
        "full_name": "Suman Bhandari",
        "email": "suman.bhandari@microworld.example",
        "phone": "9861034567",
    },
]


class Command(BaseCommand):
    help = (
        "Seed three demo admin accounts (demo.manager, demo.sales, demo.inventory) with a known "
        "development password, or remove them with --remove. Development-only; idempotent."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--remove", action="store_true", help="Delete the demo admin accounts.")
        parser.add_argument(
            "--password",
            default=DEMO_STAFF_PASSWORD,
            help="Password for the demo admin accounts (default: a fixed dev-only value).",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        require_development("seed_demo_staff")
        if options["remove"]:
            usernames = [row["username"] for row in DEMO_STAFF]
            deleted = User.objects.filter(username__in=usernames).exclude(authority_type=AuthorityType.SUPERADMIN)
            count = deleted.count()
            deleted.delete()
            self.stdout.write(f"  staff: removed {count} demo admin account(s).")
            return

        created = 0
        for row in DEMO_STAFF:
            if get_user_by_username(row["username"]) is not None:
                continue
            create_account(
                password=options["password"],
                authority_type=AuthorityType.ADMIN,
                provisioned_via=ProvisionedVia.SUPERADMIN_CREATED,
                must_change_password=False,
                **row,
            )
            created += 1
        self.stdout.write(f"  staff: {created} demo admin account(s) created ({len(DEMO_STAFF)} total).")
