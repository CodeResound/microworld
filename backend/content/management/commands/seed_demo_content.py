"""Seed (or remove) the demo FAQ and blog posts.

Part of the demo dataset orchestrated by ``core.seed_demo_data``. Every row is
written through ``content.services``, so the Markdown safety check, the FAQ cap
and the audit trail all apply. The copy matches the MVP's way of selling:
orders are taken on WhatsApp, the storefront is a catalogue, returns follow the
3-day rule (``orders.constants.RETURN_WINDOW_DAYS``).

Seeded rows are recognised by natural key: an FAQ item by its exact question,
a post by its slug. Seeding skips what already exists; ``--remove`` deletes
exactly those rows (a post's generated cover goes with it), so hand-written
FAQ items and posts are never touched.
"""

from typing import Any

from authenticate.selectors import get_first_active_staff_account, get_user_by_username
from core.demo_seed import days_ago, render_banner, require_development
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from orders.constants import RETURN_WINDOW_DAYS

from content import services
from content.models import BlogPost, FaqItem

# (topic, question, answer). Answers are Markdown without HTML or links.
DEMO_FAQ: list[tuple[str, str, str]] = [
    (
        "Ordering",
        "How do I place an order?",
        "Find the product you want on this site and tap **Order on WhatsApp**. The chat opens with the product "
        "and variant already filled in. We confirm stock, the final price and delivery with you there, usually "
        "within a few minutes during opening hours.",
    ),
    (
        "Ordering",
        "Can I order outside opening hours?",
        "Yes. Send your WhatsApp message any time and we reply first thing when the store opens. Stock is "
        "only held for you once we confirm the order in the chat.",
    ),
    (
        "Ordering",
        "Are the prices on the website final?",
        "The listed price is what you pay for that variant. If a product is part of a running deal, the chat "
        "confirms the deal price before you commit to anything.",
    ),
    (
        "Payment",
        "How can I pay?",
        "Pay in the store with cash or card, or by bank transfer or mobile wallet QR. For deliveries you can pay "
        "on arrival in the Kathmandu Valley. We never ask for card details over chat.",
    ),
    (
        "Payment",
        "Do I get a VAT bill?",
        "Yes. Every sale comes with a VAT bill in the buyer's name, or the company's name and PAN if you ask for "
        "it when you order.",
    ),
    (
        "Delivery",
        "Where do you deliver?",
        "Anywhere in Nepal. Inside the Kathmandu Valley most orders arrive the same or the next working day. "
        "Outside the valley we ship by courier and share the tracking details on WhatsApp.",
    ),
    (
        "Delivery",
        "Can I pick my order up from the store?",
        "Yes. Choose pickup in the chat and collect it from New Road during opening hours. Bring the order "
        "number we send you.",
    ),
    (
        "Returns & warranty",
        "What is your return policy?",
        f"You can return an item within **{RETURN_WINDOW_DAYS} days** of receiving it if it is unused, complete "
        "and in its original box. Bring it to the store or message us to arrange a pickup. Opened software, "
        "earbuds and items with a broken seal can only be returned if they are faulty.",
    ),
    (
        "Returns & warranty",
        "Is everything under official warranty?",
        "Yes. Every product we sell carries the brand's official Nepal warranty. Keep your bill: the warranty "
        "period starts on its date.",
    ),
    (
        "Returns & warranty",
        "My device stopped working. What do I do?",
        "Message us on WhatsApp with your order number and a short description or video of the problem. We "
        "tell you whether to bring it in or send it straight to the brand's service centre.",
    ),
    (
        "Store",
        "Where is the store and when is it open?",
        "Bishal Bazar, New Road, Kathmandu. Sunday to Thursday 10 AM to 7 PM, Friday 10 AM to 5 PM, closed "
        "on Saturday. New Road is one-way after 10 AM, so park in the Bishal Bazar basement.",
    ),
    (
        "Store",
        "Can I try a product before buying?",
        "Yes. Most laptops, phones and audio products have a demo unit in the store. Message us before you "
        "come and we will have the one you want ready.",
    ),
]

# A short draft FAQ item, to show the admin portal an unpublished one.
DEMO_DRAFT_FAQ = (
    "Store",
    "Do you buy used devices?",
    "Not yet. We are working on an exchange offer for phones and laptops.",
)

# ``days`` is how long ago the post was published (None: a draft); ``cover`` is
# the short headline drawn on its generated cover image.
DEMO_POSTS: list[dict[str, Any]] = [
    {
        "slug": "choosing-a-laptop-for-college",
        "cover": "Laptops for college",
        "title": "Choosing a laptop for college in 2026",
        "excerpt": "What actually matters for four years of notes, assignments and the odd game, and what you "
        "can skip.",
        "days": 34,
        "devices": [("laptop", "#2B2F36", "#7C5CFF")],
        "body": """Buying a laptop for college is mostly about getting four good years out of one machine. Here is what to look at, in order.

## 1. Battery life first

Classes, the library and the bus home add up. Aim for a laptop that lasts a full day: 10 hours or more on the brand's own figure usually means 7 to 8 hours of real use.

## 2. 16 GB of memory

8 GB is fine today and tight in two years. Most of the laptops we sell for students now ship with 16 GB, and that is the one upgrade we would not skip.

## 3. An SSD of 512 GB

Notes and documents are small; photos, videos and games are not. 512 GB leaves room without paying for storage you will not use.

## 4. Weight and the charger

Under 1.6 kg is comfortable to carry every day. A USB-C charger is lighter and can also charge your phone.

## What you can skip

- A dedicated graphics card, unless your course needs one (architecture, engineering, design) or you game seriously.
- A 4K screen: it costs battery life for little gain on a 14-inch display.

Not sure? Message us on WhatsApp with your course and budget and we will shortlist three models.""",
    },
    {
        "slug": "five-ways-to-make-your-phone-battery-last",
        "cover": "Battery that lasts",
        "title": "Five ways to make your phone battery last longer",
        "excerpt": "Small habits that keep a phone's battery healthy for years, not months.",
        "days": 19,
        "devices": [("phone", "#1C1C1E", "#FF8A3D")],
        "body": """A phone battery wears out with heat and with time spent at 0% or 100%. These habits slow that down.

1. **Use the optimised charging setting.** Both iPhone and Android can hold the charge at 80% overnight and finish just before you wake up.
2. **Keep it cool.** Do not charge under a pillow or leave the phone on a car dashboard in the sun.
3. **Avoid running it flat.** Charging from 20% is gentler than charging from 0%.
4. **Use a good charger.** A certified charger and cable from a known brand protects the battery and the port.
5. **Turn down what you do not need.** Screen brightness and background location use the most power.

If your phone already drains in half a day, the battery may simply be worn. Bring it in and we will check its health for free.""",
    },
    {
        "slug": "wireless-earbuds-buying-guide",
        "cover": "Choosing earbuds",
        "title": "Wireless earbuds: what to look for",
        "excerpt": "Noise cancelling, fit, codecs and battery life, explained without the jargon.",
        "days": 6,
        "devices": [("earbuds", "#F2F2F5", "#2F6BFF"), ("headphones", "#2A2A2E", "#E0B25C")],
        "body": """Earbuds are personal: the best pair is the one that fits your ears and your day.

## Fit comes first

A good seal makes the bass fuller and the noise cancelling stronger. Try the different ear tips in the box before deciding a pair "does not fit".

## Noise cancelling

Worth it if you travel by bus or microbus every day, or work somewhere noisy. Look for a transparency mode too, so you can hear announcements without taking the buds out.

## Battery life

Look at two numbers: the hours from the buds alone (5 to 8 is good) and the total with the case (24 or more).

## Phone match

AirPods pair most smoothly with an iPhone; Galaxy Buds with a Samsung phone. Other brands work well with both.

You can try the demo pairs in the store before you buy.""",
    },
    {
        "slug": "festive-season-gift-guide",
        "cover": "Festive gift guide",
        "title": "Festive season gift guide",
        "excerpt": "Gift ideas for every budget, from power banks to tablets.",
        "days": None,
        "devices": [("tablet", "#3A3D44", "#3DDC97"), ("mouse", "#2B2F36", "#FF5C8A")],
        "body": """Draft. Gift ideas grouped by budget:

- Under Rs 5,000: power banks, wireless mice, phone cases.
- Under Rs 20,000: earbuds, keyboards, smartwatches.
- Over Rs 20,000: tablets and phones.

Add the products and prices before publishing.""",
    },
]

DEMO_AUTHOR = "Microworld Team"


class Command(BaseCommand):
    help = (
        "Seed the demo storefront content: 13 FAQ items (12 published across five topics, one draft) and "
        "4 blog posts (3 published with backdated dates, one draft) with generated cover images — or delete "
        "exactly those rows with --remove. Development-only; idempotent; hand-written content is never touched."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--remove", action="store_true", help="Delete the seeded FAQ items and blog posts.")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        require_development("seed_demo_content")
        actor = get_user_by_username("demo.manager") or get_first_active_staff_account()
        if actor is None:
            raise CommandError("No active staff account. Run seed_demo_staff (or bootstrap_superadmin) first.")

        questions = [question for _, question, _ in [*DEMO_FAQ, DEMO_DRAFT_FAQ]]
        slugs = [post["slug"] for post in DEMO_POSTS]

        if options["remove"]:
            faq = list(FaqItem.objects.filter(question__in=questions))
            posts = list(BlogPost.objects.filter(slug__in=slugs))
            for item in faq:
                services.delete_faq_item(actor=actor, item=item)
            for post in posts:
                services.delete_blog_post(actor=actor, post=post)
            self.stdout.write(f"  content: removed {len(faq)} FAQ item(s) and {len(posts)} blog post(s).")
            return

        existing = set(FaqItem.objects.filter(question__in=questions).values_list("question", flat=True))
        faq_added = 0
        for (topic, question, answer), published in [
            *((row, True) for row in DEMO_FAQ),
            (DEMO_DRAFT_FAQ, False),
        ]:
            if question in existing:
                continue
            services.create_faq_item(
                actor=actor, topic=topic, question=question, answer=answer, is_published=published
            )
            faq_added += 1

        taken = set(BlogPost.objects.filter(slug__in=slugs).values_list("slug", flat=True))
        posts_added = 0
        for spec in DEMO_POSTS:
            if spec["slug"] in taken:
                continue
            post = services.create_blog_post(
                actor=actor,
                slug=spec["slug"],
                title=spec["title"],
                excerpt=spec["excerpt"],
                body=spec["body"],
                author_name=DEMO_AUTHOR,
                is_published=spec["days"] is not None,
                cover_image=render_banner(
                    headline=spec["cover"],
                    subline="Microworld blog",
                    devices=spec["devices"],
                    name=f"blog-{spec['slug']}",
                    button=None,
                ),
            )
            if spec["days"] is not None:
                # Backdate so the blog list reads like a history, as the other seeds do.
                BlogPost.objects.filter(pk=post.pk).update(published_at=days_ago(spec["days"]))
            posts_added += 1

        self.stdout.write(f"  content: added {faq_added} FAQ item(s) and {posts_added} blog post(s).")
