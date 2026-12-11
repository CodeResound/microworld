"""Populate — or remove — the full demo dataset for local testing.

Core-level orchestration (§12) and nothing more: every row is written by the
owning app's own ``seed_demo_*`` command, through that app's services, so the
seeded data obeys the same rules as API-created data. This command only fixes
the dependency order:

    seed:   staff → company → catalogue → content → customers → orders
    remove: orders → customers → content → catalogue → company → staff

Both directions are idempotent, and removal touches only demo rows (the demo
admin usernames, the demo shopper email domain, the seeded catalogue slugs,
seeded store-profile values, the seeded FAQ questions and blog slugs) — hand-made data, the bootstrapped superadmin,
and the append-only auth/audit logs are left alone. Development-only.
"""

from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand

from core.demo_seed import require_development

# Printed in the summary only; each app's command owns its own default.
DEMO_STAFF_PASSWORD = "Demo-Admin-Pass-24"
DEMO_CUSTOMER_PASSWORD = "Demo-Shopper-Pass-24"

SEED_ORDER = (
    "seed_demo_staff",
    "seed_demo_company",
    "seed_demo_catalogue",
    "seed_demo_content",
    "seed_demo_customers",
    "seed_demo_orders",
)


class Command(BaseCommand):
    help = (
        "Seed the full demo dataset — 3 admins, the store profile with logo/hero images and hours, a "
        "16-product catalogue with generated images and stock history, 13 FAQ items and 4 blog posts, "
        "10 shoppers with addresses, wishlists and reviews, and 13 orders across every status plus open "
        "carts. --remove deletes exactly that data; --reset removes then re-seeds. Development-only; idempotent."
    )

    def add_arguments(self, parser: Any) -> None:
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--remove", action="store_true", help="Delete the demo dataset (demo rows only).")
        mode.add_argument("--reset", action="store_true", help="Remove the demo dataset, then seed it afresh.")
        parser.add_argument(
            "--customer-password",
            default=None,
            help="Password for every demo shopper (default: the documented dev-only value).",
        )
        parser.add_argument(
            "--staff-password",
            default=None,
            help="Password for the demo admin accounts (default: the documented dev-only value).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        require_development("seed_demo_data")
        if options["remove"] or options["reset"]:
            self.stdout.write("Removing demo data:")
            for command in reversed(SEED_ORDER):
                call_command(command, remove=True, stdout=self.stdout, stderr=self.stderr)
        if options["remove"]:
            self.stdout.write(self.style.SUCCESS("Demo data removed."))
            return

        self.stdout.write("Seeding demo data:")
        passwords = {
            "seed_demo_staff": options["staff_password"],
            "seed_demo_customers": options["customer_password"],
        }
        for command in SEED_ORDER:
            extra = {"password": passwords[command]} if passwords.get(command) else {}
            call_command(command, stdout=self.stdout, stderr=self.stderr, **extra)
        staff_password = options["staff_password"] or DEMO_STAFF_PASSWORD
        customer_password = options["customer_password"] or DEMO_CUSTOMER_PASSWORD
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready. Admin portal: demo.manager / {staff_password}. "
                f"Storefront: demo.shopper@example.com / {customer_password} "
                "(every demo shopper shares that password)."
            )
        )
