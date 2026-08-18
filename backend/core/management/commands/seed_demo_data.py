"""Populate a fresh database with a small, coherent demo catalogue and shopper.

Core-level orchestration (§12): it spans `inventory`, `customers`, `company`,
and `orders`, so it belongs here rather than in any one app. Every write goes
through the owning app's services, so the seeded data obeys exactly the same
rules as data created over the API — including the stock ledger and the order
status machine.

Idempotent: re-running finds the existing rows by their natural keys and
leaves them untouched rather than duplicating them.
"""

from decimal import Decimal
from typing import Any

from authenticate.selectors import get_first_active_staff_account
from company import services as company_services
from company.models import BusinessHour
from customers.models import Customer
from customers.services import create_address, register_customer
from django.core.management.base import BaseCommand
from django.db import transaction
from inventory.constants import StockMovementReason
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductImage,
    ProductType,
)
from inventory.services import (
    create_product,
    create_variant,
    publish_product,
    record_stock_movement,
    set_product_attribute_values,
    set_specifications,
)

DEMO_CUSTOMER_EMAIL = "demo.shopper@example.com"
DEMO_CUSTOMER_PASSWORD = "Demo-Shopper-Pass-24"

_PRODUCTS: list[dict[str, Any]] = [
    {
        "name": "Zephyrus G14 (2026)",
        "slug": "zephyrus-g14-2026",
        "brand": "Asus",
        "short": "14-inch gaming ultrabook, 120Hz OLED.",
        "ram": "16",
        "price": "285000.00",
        "stock": 6,
        "specs": [
            {"group": "Display", "label": "Panel", "value": "14-inch OLED 120Hz"},
            {"group": "Processor", "label": "CPU", "value": "Ryzen 9"},
        ],
    },
    {
        "name": "ProArt Studiobook 16",
        "slug": "proart-studiobook-16",
        "brand": "Asus",
        "short": "Colour-accurate 16-inch workstation.",
        "ram": "32",
        "price": "412000.00",
        "stock": 3,
        "specs": [
            {"group": "Display", "label": "Panel", "value": "16-inch OLED 4K"},
            {"group": "Memory", "label": "Type", "value": "DDR5"},
        ],
    },
    {
        "name": "TUF Gaming A15",
        "slug": "tuf-gaming-a15",
        "brand": "Asus",
        "short": "Durable 15-inch gaming laptop.",
        "ram": "16",
        "price": "198000.00",
        "stock": 0,  # deliberately out of stock, to exercise availability in the UI
        "specs": [{"group": "Display", "label": "Panel", "value": "15.6-inch IPS 144Hz"}],
    },
]


class Command(BaseCommand):
    help = (
        "Seed a small demo dataset: one department/category/brand/product type with "
        "typed attributes, three published products (one out of stock), a demo customer "
        "with an address, and the store profile. Idempotent — safe to re-run. Requires "
        "an existing staff account (run bootstrap_superadmin first)."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--customer-password",
            default=DEMO_CUSTOMER_PASSWORD,
            help="Password for the demo shopper account (default: a fixed dev-only value).",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        actor = get_first_active_staff_account()
        if actor is None:
            self.stderr.write(
                self.style.ERROR(
                    "No active staff account found. Run `python manage.py bootstrap_superadmin` "
                    "first — seeded catalogue rows record their author."
                )
            )
            raise SystemExit(1)

        department, _ = Department.objects.get_or_create(
            slug="computing", defaults={"name": "Computing", "display_order": 1}
        )
        product_type, _ = ProductType.objects.get_or_create(name="Laptop")
        category, _ = Category.objects.get_or_create(
            slug="laptops",
            defaults={"name": "Laptops", "department": department, "product_type": product_type},
        )
        brand, _ = Brand.objects.get_or_create(slug="asus", defaults={"name": "Asus"})

        ram, _ = Attribute.objects.get_or_create(
            product_type=product_type,
            code="ram",
            defaults={"name": "RAM", "value_type": "integer", "unit": "GB", "is_variant_axis": True},
        )
        panel, _ = Attribute.objects.get_or_create(
            product_type=product_type,
            code="panel",
            defaults={"name": "Panel", "value_type": "text", "is_variant_axis": False},
        )
        ram_values = {
            size: AttributeValue.objects.get_or_create(
                attribute=ram, value_text=size, defaults={"value_number": Decimal(size)}
            )[0]
            for size in ("16", "32")
        }
        panel_oled, _ = AttributeValue.objects.get_or_create(attribute=panel, value_text="OLED")

        created_products = 0
        for spec in _PRODUCTS:
            if Product.objects.filter(slug=spec["slug"]).exists():
                continue
            product = create_product(
                actor=actor,
                name=spec["name"],
                slug=spec["slug"],
                brand=brand,
                category=category,
                short_description=spec["short"],
                tags=["laptop", "demo"],
            )
            variant = create_variant(
                actor=actor,
                product=product,
                sku=spec["slug"].upper().replace("-", "_")[:40],
                price=Decimal(spec["price"]),
                attribute_values=[ram_values[spec["ram"]]],
            )
            set_specifications(actor=actor, product=product, rows=spec["specs"])
            set_product_attribute_values(actor=actor, product=product, attribute_values=[panel_oled])
            # A published product needs at least one image; a 1x1 placeholder keeps
            # the seed dependency-free (real imagery is uploaded through the API).
            ProductImage.objects.create(
                product=product,
                image=self._placeholder_image(spec["slug"]),
                alt_text=f"{spec['name']} placeholder image",
                is_primary=True,
            )
            if spec["stock"]:
                record_stock_movement(
                    actor=actor,
                    variant=variant,
                    quantity=spec["stock"],
                    reason=StockMovementReason.INITIAL,
                    note="Demo seed",
                )
            publish_product(actor=actor, product=product)
            created_products += 1

        customer = Customer.objects.filter(email=DEMO_CUSTOMER_EMAIL).first()
        if customer is None:
            customer = register_customer(
                email=DEMO_CUSTOMER_EMAIL,
                password=options["customer_password"],
                name="Demo Shopper",
                phone="9800000000",
            )
            create_address(
                customer=customer,
                label="Home",
                recipient_name="Demo Shopper",
                phone="9800000000",
                street="Baluwatar-4",
                city="Kathmandu",
                district="Kathmandu",
            )

        company = company_services.get_or_create_company()
        if not company.tagline:
            company_services.update_company(
                actor=actor,
                name="Microworld",
                tagline="Tech that works",
                address="New Road, Kathmandu",
                contact_email="hello@microworld.example",
                phone_primary="01-4500000",
            )
        if not BusinessHour.objects.exists():
            company_services.set_business_hours(
                actor=actor,
                rows=[
                    {
                        "weekday": day,
                        "opens_at": "10:00",
                        "closes_at": "19:00",
                        "is_closed": False,
                    }
                    for day in range(6)
                ]
                + [{"weekday": 6, "opens_at": None, "closes_at": None, "is_closed": True}],
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready: {created_products} product(s) created, "
                f"customer {DEMO_CUSTOMER_EMAIL}, store profile and hours set."
            )
        )

    @staticmethod
    def _placeholder_image(name: str):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "gray").save(buffer, format="PNG")
        return SimpleUploadedFile(f"{name}.png", buffer.getvalue(), content_type="image/png")
