"""Seed (or remove) the demo store profile, imagery, and business hours.

Part of the demo dataset orchestrated by ``core.seed_demo_data``. The Company
row is a singleton, so the seed only fills fields that are still blank — a
value an operator already set is never overwritten. Removal is the mirror
image: it blanks only fields that still hold the seeded value, deletes only
seeded image files, and clears business hours only if they are exactly the
seeded week.
"""

from datetime import time
from decimal import Decimal
from typing import Any

from authenticate.selectors import get_first_active_staff_account, get_user_by_username
from core.demo_seed import DEMO_FILE_PREFIX, render_banner, render_wordmark, require_development
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from company import services
from company.models import BusinessHour

DEMO_PROFILE: dict[str, Any] = {
    "name": "Microworld",
    "tagline": "Tech that works",
    "description": (
        "Microworld is a New Road electronics store serving Kathmandu since 2009. We stock laptops, "
        "phones, tablets, audio and PC peripherals from the brands we trust, with official warranty "
        "on everything we sell.\n\nOrder online for delivery anywhere in Nepal, or visit the store for "
        "a hands-on demo and same-day setup."
    ),
    "pan_number": "609876543",
    "contact_email": "hello@microworld.example",
    "support_email": "support@microworld.example",
    "phone_primary": "01-4500000",
    "phone_secondary": "9801234567",
    "address": "Bishal Bazar, New Road, Kathmandu 44600",
    "latitude": Decimal("27.704100"),
    "longitude": Decimal("85.310800"),
    "facebook_url": "https://www.facebook.com/microworld.example",
    "instagram_url": "https://www.instagram.com/microworld.example",
    "tiktok_url": "https://www.tiktok.com/@microworld.example",
    "traffic_note": "New Road is one-way after 10 AM — park in the Bishal Bazar basement.",
}

# 0=Monday … 6=Sunday (company DATA_CONTRACT). Saturday is Nepal's weekly holiday.
DEMO_HOURS: list[dict[str, Any]] = [
    {"weekday": day, "opens_at": time(10, 0), "closes_at": time(19, 0), "is_closed": False} for day in (0, 1, 2, 3)
] + [
    {"weekday": 4, "opens_at": time(10, 0), "closes_at": time(17, 0), "is_closed": False},
    {"weekday": 5, "opens_at": None, "closes_at": None, "is_closed": True},
    {"weekday": 6, "opens_at": time(10, 0), "closes_at": time(19, 0), "is_closed": False},
]

# What an earlier, smaller revision of this seed wrote — recognised by --remove
# so an old demo database cleans up fully.
LEGACY_PROFILE: dict[str, Any] = {"address": "New Road, Kathmandu"}
LEGACY_HOURS: list[dict[str, Any]] = [
    {"weekday": day, "opens_at": time(10, 0), "closes_at": time(19, 0), "is_closed": False} for day in range(6)
] + [{"weekday": 6, "opens_at": None, "closes_at": None, "is_closed": True}]

_IMAGE_FIELDS = ("logo_light", "logo_dark", "hero_image")


def _render_media(field: str) -> Any:
    if field == "logo_light":
        return render_wordmark(dark_background=False, name="logo-light")
    if field == "logo_dark":
        return render_wordmark(dark_background=True, name="logo-dark")
    return render_banner(
        headline="Tech that works",
        subline="Laptops, phones, audio and more — delivered across Nepal",
        devices=[
            ("laptop", "#2B2F36", "#7C5CFF"),
            ("phone", "#1C1C1E", "#FF8A3D"),
            ("headphones", "#2A2A2E", "#E0B25C"),
        ],
        name="hero",
    )


def _hours_match_seed() -> bool:
    current = {row.weekday: (row.opens_at, row.closes_at, row.is_closed) for row in BusinessHour.objects.all()}
    return any(
        current == {row["weekday"]: (row["opens_at"], row["closes_at"], row["is_closed"]) for row in week}
        for week in (DEMO_HOURS, LEGACY_HOURS)
    )


class Command(BaseCommand):
    help = (
        "Fill the store profile's blank fields with demo values (contact details, map pin, social links), "
        "generate logo and hero imagery, and set weekly business hours — or undo exactly that with --remove. "
        "Development-only; idempotent; never overwrites a value an operator set."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--remove", action="store_true", help="Blank the seeded values and delete seeded images.")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        require_development("seed_demo_company")
        actor = get_user_by_username("demo.manager") or get_first_active_staff_account()
        if actor is None:
            raise CommandError("No active staff account. Run seed_demo_staff (or bootstrap_superadmin) first.")
        company = services.get_or_create_company()

        if options["remove"]:
            changes: dict[str, Any] = {
                field: (None if isinstance(value, Decimal) else "")
                for field, value in DEMO_PROFILE.items()
                if field != "name" and getattr(company, field) in (value, LEGACY_PROFILE.get(field, value))
            }
            for field in _IMAGE_FIELDS:
                stored = getattr(company, field)
                if stored and stored.name.rsplit("/", 1)[-1].startswith(DEMO_FILE_PREFIX):
                    stored.delete(save=False)
                    changes[field] = None
            if changes:
                services.update_company(actor=actor, **changes)
            hours_removed = _hours_match_seed()
            if hours_removed:
                BusinessHour.objects.all().delete()
            self.stdout.write(
                f"  company: cleared {len(changes)} seeded field(s)"
                f"{' and the seeded business hours' if hours_removed else ''}."
            )
            return

        updates: dict[str, Any] = {
            field: value for field, value in DEMO_PROFILE.items() if getattr(company, field) in ("", None)
        }
        for field in _IMAGE_FIELDS:
            if not getattr(company, field):
                updates[field] = _render_media(field)
        if updates:
            services.update_company(actor=actor, **updates)
        hours_set = not BusinessHour.objects.exists()
        if hours_set:
            services.set_business_hours(actor=actor, rows=[dict(row) for row in DEMO_HOURS])
        self.stdout.write(
            f"  company: filled {len(updates)} blank profile field(s){', set business hours' if hours_set else ''}."
        )
