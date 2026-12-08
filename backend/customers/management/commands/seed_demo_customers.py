"""Seed (or remove) the demo shoppers and their storefront footprint.

Part of the demo dataset orchestrated by ``core.seed_demo_data``; runs after
the catalogue (wishlists and reviews reference its products by slug) and before
the orders (which ship to these shoppers' addresses). Ten shoppers across the
country, created through the customers services:

- addresses (home / office) with the first one as default shipping + billing;
- wishlists and browsing/search activity, backdated over the last ~2 months;
- reviews written by the shoppers who bought the product in the demo orders —
  published, still pending moderation, and one rejected spam review;
- one blocked account (the spammer), so the admin block/restore path has data.

Every shopper is on the reserved ``demo.microworld.test`` domain (plus the
legacy ``demo.shopper@example.com`` login), which is how ``--remove`` finds
them. Their orders must be removed first (``seed_demo_orders --remove``);
``core.seed_demo_data --remove`` runs the two in that order.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from authenticate.selectors import get_first_active_staff_account, get_user_by_username
from core.demo_seed import DEMO_EMAIL_DOMAIN, LEGACY_DEMO_EMAIL, days_ago, is_demo_email, require_development
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError, Q
from inventory.selectors import get_published_product_by_slug

from customers import services
from customers.constants import ActivityEventType, Gender, PreferredChannel
from customers.models import ActivityEvent, Customer, Review, WishlistItem
from customers.selectors import get_customer_by_email

DEMO_CUSTOMER_PASSWORD = "Demo-Shopper-Pass-24"


def _email(local: str) -> str:
    return f"{local}@{DEMO_EMAIL_DOMAIN}"


# Keys: email, name, phone, gender, dob, joined (days ago), newsletter, marketing,
# channel, addresses, wishlist (slugs), views (slugs), searches, reviews, blocked.
# Review tuples: (slug, rating, title, body, decision, days ago) where decision is
# "publish" | "reject" | "pending". Reviewers match the buyers in the demo orders.
CUSTOMERS: list[dict[str, Any]] = [
    {
        "email": LEGACY_DEMO_EMAIL,
        "name": "Demo Shopper",
        "phone": "9800000000",
        "joined": 70,
        "addresses": [("Home", "Baluwatar-4", "Kathmandu", "Kathmandu", "Opposite the Chinese embassy gate")],
        "wishlist": ["zephyrus-g14-2026", "sony-wh-1000xm6"],
        "views": ["zephyrus-g14-2026", "legion-5-pro-gen-10", "macbook-air-13-m4", "sony-wh-1000xm6"],
        "searches": ["gaming laptop", "rtx 5070"],
    },
    {
        "email": _email("sita.sharma"),
        "name": "Sita Sharma",
        "phone": "9841234501",
        "gender": Gender.FEMALE,
        "dob": date(1994, 3, 12),
        "joined": 64,
        "newsletter": True,
        "marketing": True,
        "addresses": [
            ("Home", "Jhamsikhel-3, Sanepa Road", "Lalitpur", "Lalitpur", "Behind Moksh"),
            ("Office", "Hattisar Road, Kamalpokhari", "Kathmandu", "Kathmandu", "4th floor, Trade Tower"),
        ],
        "wishlist": ["iphone-17", "sony-wh-1000xm6"],
        "views": ["macbook-air-13-m4", "ipad-air-11-m3", "logitech-mx-master-3s", "iphone-17", "sony-wf-1000xm5"],
        "searches": ["macbook air", "wireless mouse"],
        "reviews": [
            (
                "macbook-air-13-m4",
                5,
                "Silent and fast",
                "Coming from an old Intel laptop, the difference is night and day. No fan, lasts my whole "
                "working day, and the screen is lovely.",
                "publish",
                45,
            ),
            (
                "logitech-mx-master-3s",
                5,
                "Best mouse I have owned",
                "The scroll wheel alone is worth it. Switching between my laptop and office PC is instant.",
                "publish",
                44,
            ),
            (
                "sony-wf-1000xm5",
                3,
                "Great sound, loose fit",
                "Noise cancelling is excellent but the right bud keeps slipping out. Requested a return.",
                "pending",
                8,
            ),
        ],
    },
    {
        "email": _email("ram.thapa"),
        "name": "Ram Thapa",
        "phone": "9851234502",
        "gender": Gender.MALE,
        "dob": date(1988, 11, 2),
        "joined": 58,
        "channel": PreferredChannel.PHONE,
        "addresses": [("Home", "Maharajgunj-3, Chakrapath", "Kathmandu", "Kathmandu", "Near Teaching Hospital")],
        "wishlist": ["galaxy-s26-ultra", "lg-ultragear-27gs95qe"],
        "views": ["sony-wh-1000xm6", "lg-ultragear-27gs95qe", "dell-ultrasharp-u2724d", "keychron-k2-pro"],
        "searches": ["noise cancelling headphones", "oled monitor"],
        "reviews": [
            (
                "sony-wh-1000xm6",
                5,
                "Worth every rupee",
                "Wore them on a Kathmandu–Doha flight and heard nothing but my music. Comfortable for hours.",
                "publish",
                40,
            ),
        ],
    },
    {
        "email": _email("bikash.gurung"),
        "name": "Bikash Gurung",
        "phone": "9861234503",
        "gender": Gender.MALE,
        "dob": date(2001, 6, 21),
        "joined": 50,
        "addresses": [("Home", "Lakeside-6, Baidam Road", "Pokhara", "Kaski", "Next to Hotel Barahi")],
        "wishlist": ["zephyrus-g14-2026", "legion-5-pro-gen-10"],
        "views": ["tuf-gaming-a15", "legion-5-pro-gen-10", "zephyrus-g14-2026"],
        "searches": ["tuf a15", "gaming laptop under 2 lakh"],
        "reviews": [
            (
                "tuf-gaming-a15",
                4,
                "Great value, gets loud",
                "Runs everything I play at high settings. Fans are loud under load, but for the price it is "
                "hard to beat.",
                "publish",
                33,
            ),
        ],
    },
    {
        "email": _email("anjali.shrestha"),
        "name": "Anjali Shrestha",
        "phone": "9801234504",
        "gender": Gender.FEMALE,
        "dob": date(1997, 1, 30),
        "joined": 44,
        "newsletter": True,
        "addresses": [
            ("Home", "Suryabinayak-4, Araniko Highway", "Bhaktapur", "Bhaktapur", "Opposite Sallaghari bus stop")
        ],
        "wishlist": ["macbook-air-13-m4"],
        "views": ["iphone-17", "galaxy-s26-ultra", "sony-wf-1000xm5", "ipad-air-11-m3"],
        "searches": ["iphone 17 white", "earbuds"],
        "reviews": [
            (
                "iphone-17",
                4,
                "Finally 120Hz",
                "The display is so smooth now. Battery easily lasts a day. Wish it came with a charger.",
                "publish",
                28,
            ),
            (
                "sony-wf-1000xm5",
                4,
                "Tiny and quiet",
                "Much smaller than my old earbuds and the noise cancelling on the bus is impressive.",
                "pending",
                27,
            ),
        ],
    },
    {
        "email": _email("prakash.adhikari"),
        "name": "Prakash Adhikari",
        "phone": "9845234505",
        "gender": Gender.MALE,
        "dob": date(1991, 8, 15),
        "joined": 36,
        "marketing": True,
        "addresses": [("Home", "Bharatpur-10, Narayangarh Chowk", "Bharatpur", "Chitwan", "Above Everest Bank")],
        "wishlist": ["logitech-mx-master-3s"],
        "views": ["legion-5-pro-gen-10", "dell-ultrasharp-u2724d", "logitech-mx-master-3s"],
        "searches": ["legion 5 pro", "27 inch monitor"],
        "reviews": [
            (
                "legion-5-pro-gen-10",
                5,
                "Delivered to Chitwan in two days",
                "Packed well, set up in minutes. Stays cool even after hours of rendering.",
                "publish",
                20,
            ),
        ],
    },
    {
        "email": _email("sunita.rai"),
        "name": "Sunita Rai",
        "phone": "9842234506",
        "gender": Gender.FEMALE,
        "dob": date(1999, 12, 5),
        "joined": 30,
        "channel": PreferredChannel.SMS,
        "addresses": [("Home", "Dharan-8, Bhanu Chowk", "Dharan", "Sunsari", "Near the clock tower")],
        "wishlist": ["iphone-17"],
        "views": ["galaxy-s26-ultra", "iphone-17", "redmi-note-15-pro"],
        "searches": ["s26 ultra violet"],
        "reviews": [
            (
                "galaxy-s26-ultra",
                2,
                "Colour not as pictured",
                "Phone itself is excellent but the violet is much greyer in person. Returned it — the store "
                "handled the refund quickly.",
                "publish",
                10,
            ),
        ],
    },
    {
        "email": _email("nabin.kc"),
        "name": "Nabin KC",
        "phone": "9857234507",
        "gender": Gender.MALE,
        "dob": date(2003, 4, 18),
        "joined": 26,
        "addresses": [("Home", "Butwal-11, Traffic Chowk", "Butwal", "Rupandehi", "")],
        "wishlist": ["redmi-note-15-pro", "sony-wf-1000xm5"],
        "views": ["redmi-note-15-pro", "sony-wf-1000xm5"],
        "searches": ["redmi note 15", "phone under 50000"],
    },
    {
        "email": _email("kabita.tamang"),
        "name": "Kabita Tamang",
        "phone": "9818234508",
        "gender": Gender.FEMALE,
        "dob": date(1995, 9, 9),
        "joined": 19,
        "newsletter": True,
        "marketing": True,
        "addresses": [
            ("Home", "Boudha-6, Phulbari", "Kathmandu", "Kathmandu", "Behind Boudha stupa north gate"),
            ("Office", "Pulchowk, Lalitpur", "Lalitpur", "Lalitpur", "Opposite the engineering campus"),
        ],
        "wishlist": ["iphone-17", "ipad-air-11-m3"],
        "views": ["keychron-k2-pro", "tuf-gaming-a15", "iphone-17", "ipad-air-11-m3"],
        "searches": ["mechanical keyboard", "keychron"],
        "reviews": [
            (
                "keychron-k2-pro",
                5,
                "Lovely to type on",
                "Brown switches are tactile without being loud. Works great with my Mac over Bluetooth.",
                "pending",
                6,
            ),
        ],
    },
    {
        "email": _email("rohan.maharjan"),
        "name": "Rohan Maharjan",
        "phone": "9803234509",
        "gender": Gender.MALE,
        "joined": 15,
        "addresses": [("Home", "Kupondole-2", "Lalitpur", "Lalitpur", "")],
        "views": ["redmi-note-15-pro"],
        "reviews": [
            (
                "redmi-note-15-pro",
                1,
                "CHEAP PHONES HERE",
                "Buy the same phone for half price at cheap-phones dot example, message me on WhatsApp!!!",
                "reject",
                12,
            ),
        ],
        "blocked": "Posted spam links in product reviews.",
    },
]


class Command(BaseCommand):
    help = (
        "Seed ten demo shoppers with addresses, wishlists, reviews (published / pending / rejected), "
        "browsing activity, and one blocked account — or remove every demo shopper with --remove "
        "(remove their orders first). Development-only; idempotent."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--remove", action="store_true", help="Delete every demo shopper and their data.")
        parser.add_argument(
            "--password",
            default=DEMO_CUSTOMER_PASSWORD,
            help="Password for every demo shopper (default: a fixed dev-only value).",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        require_development("seed_demo_customers")
        if options["remove"]:
            self._remove()
            return
        self.moderator = get_user_by_username("demo.sales") or get_first_active_staff_account()
        if self.moderator is None:
            raise CommandError("No active staff account. Run seed_demo_staff (or bootstrap_superadmin) first.")
        self._products: dict[str, Any] = {}
        created = sum(self._seed_customer(spec, options["password"]) for spec in CUSTOMERS)
        self.stdout.write(f"  customers: {created} shopper(s) created ({len(CUSTOMERS)} total).")

    def _product(self, slug: str) -> Any:
        if slug not in self._products:
            self._products[slug] = get_published_product_by_slug(slug)
            if self._products[slug] is None:
                self.stdout.write(f"  customers: skipping references to '{slug}' (not a published product).")
        return self._products[slug]

    def _seed_customer(self, spec: dict[str, Any], password: str) -> bool:
        if get_customer_by_email(spec["email"]) is not None:
            return False
        joined = days_ago(spec["joined"], hour=19)
        # Created directly rather than through public registration, which would
        # queue a verification email per shopper; demo shoppers are verified so
        # the order seed can check out for them.
        customer = services.create_customer_account(
            email=spec["email"],
            password_hash=make_password(password),
            name=spec["name"],
            phone=spec["phone"],
            gender=spec.get("gender", Gender.UNSPECIFIED),
            date_of_birth=spec.get("dob"),
            newsletter_opt_in=spec.get("newsletter", False),
            marketing_opt_in=spec.get("marketing", False),
            preferred_channel=spec.get("channel", PreferredChannel.EMAIL),
        )
        Customer.objects.filter(pk=customer.pk).update(
            created_at=joined, last_login_at=days_ago(1, hour=20), email_verified_at=joined
        )
        ActivityEvent.objects.filter(customer=customer).update(created_at=joined)

        for label, street, city, district, landmark in spec["addresses"]:
            services.create_address(
                customer=customer,
                label=label,
                recipient_name=spec["name"],
                phone=spec["phone"],
                street=street,
                city=city,
                district=district,
                landmark=landmark,
            )

        # Browsing: views and searches spread between joining and today.
        span = max(spec["joined"] - 1, 1)
        for index, slug in enumerate(spec.get("views", [])):
            product = self._product(slug)
            if product is not None:
                event = services.log_activity(
                    customer=customer, event_type=ActivityEventType.PRODUCT_VIEWED, product=product
                )
                self._backdate(event, spec["joined"] - span * (index + 1) / (len(spec["views"]) + 1))
        for index, query in enumerate(spec.get("searches", [])):
            event = services.log_activity(
                customer=customer, event_type=ActivityEventType.PRODUCT_SEARCHED, search_query=query
            )
            self._backdate(event, spec["joined"] - 0.5 - index)

        for index, slug in enumerate(spec.get("wishlist", [])):
            product = self._product(slug)
            if product is None:
                continue
            services.add_to_wishlist(customer=customer, product=product)
            moment = spec["joined"] - 2 - index * 3
            WishlistItem.objects.filter(customer=customer, product=product).update(created_at=days_ago(moment))
            ActivityEvent.objects.filter(
                customer=customer, product=product, event_type=ActivityEventType.WISHLIST_ADDED
            ).update(created_at=days_ago(moment))

        for slug, rating, title, body, decision, written in spec.get("reviews", []):
            product = self._product(slug)
            if product is None:
                continue
            review = services.submit_review(customer=customer, product=product, rating=rating, title=title, body=body)
            if decision != "pending":
                services.moderate_review(
                    actor=self.moderator,
                    review=review,
                    approve=decision == "publish",
                    note="" if decision == "publish" else "Spam: external links and solicitation.",
                )
            Review.objects.filter(pk=review.pk).update(
                created_at=days_ago(written, hour=21),
                moderated_at=days_ago(written - 1, hour=11) if decision != "pending" else None,
            )
            ActivityEvent.objects.filter(
                customer=customer, product=product, event_type=ActivityEventType.REVIEW_SUBMITTED
            ).update(created_at=days_ago(written, hour=21))

        if spec.get("blocked"):
            services.block_customer(actor=self.moderator, customer=customer, reason=spec["blocked"])
        return True

    @staticmethod
    def _backdate(event: ActivityEvent, days: float) -> None:
        ActivityEvent.objects.filter(pk=event.pk).update(created_at=days_ago(max(days, 0.2), hour=20))

    def _remove(self) -> None:
        demo = Customer.objects.filter(
            Q(email__iendswith=f"@{DEMO_EMAIL_DOMAIN}") | Q(email__iexact=LEGACY_DEMO_EMAIL)
        )
        removed, kept = 0, []
        for customer in demo:
            if not is_demo_email(customer.email):
                continue
            try:
                with transaction.atomic():
                    reviewed = set(customer.reviews.values_list("product_id", flat=True))
                    customer.delete()  # cascades addresses, sessions, wishlist, reviews, activity, cart
                    for product_id in reviewed:
                        services.refresh_rating_copy(product_id)
            except ProtectedError:
                kept.append(customer.email)
                continue
            removed += 1
        self.stdout.write(f"  customers: removed {removed} demo shopper(s).")
        if kept:
            self.stdout.write(
                "  customers: kept (still have orders — run seed_demo_orders --remove first): " + ", ".join(kept)
            )
