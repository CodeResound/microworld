"""The demo dataset: seed coverage, idempotency, ledger integrity, and removal
that deletes demo rows only (hand-made data and the taxonomy it uses survive)."""

from __future__ import annotations

from io import StringIO

from authenticate.constants import AuthorityType
from authenticate.models import User
from company.models import BusinessHour
from company.services import get_or_create_company
from customers.models import Address, Customer, Review, WishlistItem
from customers.tests.factories import make_customer
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from inventory.models import Brand, Category, Department, Product, ProductImage, ProductVariant, StockMovement
from inventory.services import rebuild_stock_cache
from inventory.tests.factories import make_product, make_taxonomy, make_user
from orders.constants import OrderChannel, OrderStatus, PaymentStatus
from orders.models import Cart, Order
from orders.services import place_order_for_customer, snapshot_address


def _seed(*args: str) -> str:
    out = StringIO()
    call_command("seed_demo_data", *args, stdout=out)
    return out.getvalue()


# The test runner forces DEBUG=False; the seed is development-only, so opt in.
@override_settings(DEBUG=True)
class SeedDemoDataTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        # Hand-made data that predates the seed and must survive its removal —
        # including taxonomy the seed reuses by natural key (computing, laptops, asus).
        cls.owner = make_user("owner", AuthorityType.SUPERADMIN)
        cls.taxonomy = make_taxonomy()
        cls.own_product, _ = make_product(cls.taxonomy, cls.owner)
        cls.own_customer = make_customer("real.person@example.com", "Real Person")
        _seed()

    def test_every_app_is_populated(self) -> None:
        self.assertEqual(User.objects.filter(username__startswith="demo.").count(), 3)
        self.assertEqual(Product.objects.count(), 17)  # 16 demo + 1 hand-made
        self.assertEqual(Customer.objects.count(), 11)
        self.assertEqual(Order.objects.count(), 13)
        self.assertEqual(Brand.objects.count(), 10)
        self.assertEqual(Category.objects.count(), 10)
        self.assertEqual(BusinessHour.objects.count(), 7)
        self.assertGreaterEqual(Review.objects.count(), 10)
        self.assertGreaterEqual(WishlistItem.objects.count(), 10)
        self.assertEqual(Cart.objects.filter(items__isnull=False).distinct().count(), 3)
        company = get_or_create_company()
        self.assertTrue(company.logo_light and company.logo_dark and company.hero_image)
        self.assertTrue(all(brand.logo for brand in Brand.objects.all()))

    def test_images_are_real_and_every_listed_product_has_one(self) -> None:
        for product in Product.objects.exclude(pk=self.own_product.pk):
            self.assertTrue(product.images.filter(is_primary=True).exists(), product.slug)
        image = ProductImage.objects.filter(product__slug="iphone-17", variant__isnull=False).first()
        self.assertIsNotNone(image)
        with image.image.open("rb") as handle:
            self.assertEqual(handle.read(3), b"\xff\xd8\xff")  # JPEG magic

    def test_orders_cover_every_status_channel_and_payment_state(self) -> None:
        self.assertEqual(set(Order.objects.values_list("status", flat=True)), set(OrderStatus.values))
        self.assertEqual(set(Order.objects.values_list("channel", flat=True)), set(OrderChannel.values))
        self.assertEqual(set(Order.objects.values_list("payment_status", flat=True)), set(PaymentStatus.values))
        # Spread over time, oldest first ~7 weeks back.
        dates = sorted(Order.objects.values_list("created_at", flat=True))
        self.assertGreater((dates[-1] - dates[0]).days, 45)

    def test_stock_cache_matches_the_ledger_and_availability_states_exist(self) -> None:
        self.assertEqual(rebuild_stock_cache(), 0)  # no variant's cache drifted from its ledger
        self.assertEqual(ProductVariant.objects.get(sku="ASUS-TUF-A15-16-512").stock_cached, 0)
        low = ProductVariant.objects.get(sku="XMI-RN15P-128-BLU")
        self.assertLessEqual(low.stock_cached, low.low_stock_threshold)
        self.assertGreater(low.stock_cached, 0)

    def test_reseeding_is_idempotent(self) -> None:
        counts = (
            Product.objects.count(),
            Customer.objects.count(),
            Order.objects.count(),
            StockMovement.objects.count(),
        )
        _seed()
        self.assertEqual(
            (Product.objects.count(), Customer.objects.count(), Order.objects.count(), StockMovement.objects.count()),
            counts,
        )

    def test_remove_deletes_only_demo_rows(self) -> None:
        image_names = list(ProductImage.objects.exclude(product=self.own_product).values_list("image", flat=True))
        storage = ProductImage._meta.get_field("image").storage
        _seed("--remove")

        self.assertEqual(list(Product.objects.all()), [self.own_product])
        self.assertEqual(list(Customer.objects.all()), [self.own_customer])
        self.assertFalse(Order.objects.exists())
        self.assertFalse(User.objects.filter(username__startswith="demo.").exists())
        self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())
        self.assertFalse(BusinessHour.objects.exists())
        self.assertFalse(get_or_create_company().hero_image)
        # Taxonomy the hand-made product still uses is kept; the rest is gone.
        self.assertEqual(list(Department.objects.values_list("slug", flat=True)), ["computing"])
        self.assertEqual(list(Category.objects.values_list("slug", flat=True)), ["laptops"])
        self.assertEqual(list(Brand.objects.values_list("slug", flat=True)), ["asus"])
        self.assertFalse(Brand.objects.get(slug="asus").logo)  # the seed's logo is taken back
        self.assertFalse(any(storage.exists(name) for name in image_names))

    def test_remove_keeps_a_demo_product_a_real_customer_ordered(self) -> None:
        variant = ProductVariant.objects.get(sku="KEY-K2PRO-RED")
        address = Address.objects.create(
            customer=self.own_customer,
            label="Home",
            recipient_name="Real Person",
            phone="9800000001",
            street="Thamel",
            city="Kathmandu",
            district="Kathmandu",
        )
        place_order_for_customer(
            actor=self.owner,
            customer=self.own_customer,
            items=[(variant, 1)],
            shipping_address=snapshot_address(address),
            channel=OrderChannel.WALK_IN,
        )
        output = _seed("--remove")
        self.assertTrue(Product.objects.filter(slug="keychron-k2-pro").exists())
        self.assertIn("keychron-k2-pro", output)
        self.assertEqual(Order.objects.count(), 1)

    def test_reset_rebuilds_the_same_dataset(self) -> None:
        _seed("--reset")
        self.assertEqual(Product.objects.count(), 17)
        self.assertEqual(Order.objects.count(), 13)
        self.assertEqual(rebuild_stock_cache(), 0)

    @override_settings(DEBUG=False)
    def test_refuses_outside_development(self) -> None:
        with self.assertRaises(CommandError):
            _seed()
        with self.assertRaises(CommandError):
            _seed("--remove")
