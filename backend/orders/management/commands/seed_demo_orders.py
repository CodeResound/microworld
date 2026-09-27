"""Seed (or remove) demo orders, payments, and open carts.

Part of the demo dataset orchestrated by ``core.seed_demo_data``; runs last,
after the catalogue and the demo shoppers. Every order goes through the real
placement path — online orders through the cart and ``checkout``, phone and
walk-in orders through ``place_order_for_customer`` — so stock is consumed
from the ledger, totals and VAT are computed by the service, and each order
walks the status machine one legal transition at a time with its log. The
result covers every status (pending → returned), every channel, every payment
method, and every derived payment status (unpaid / partial / paid / refunded),
spread over the last ~8 weeks so sales views have a real time series.

Idempotent: a seeded order carries ``demo-seed:<key>`` in its staff note and is
skipped when present. ``--remove`` deletes every order belonging to a demo
shopper (including ones placed by hand while testing), first returning the
stock each still holds through ``restore_stock`` — the same compensating
ledger entry a cancellation writes — so stock returns to what the catalogue
seeded.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from authenticate.selectors import get_first_active_staff_account, get_user_by_username
from core.demo_seed import DEMO_EMAIL_DOMAIN, LEGACY_DEMO_EMAIL, days_ago, require_development
from customers.selectors import get_addresses, get_customer_by_email
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from inventory.selectors import get_variant_by_sku
from inventory.services import restore_stock

from orders import mail as order_mail
from orders import services
from orders.constants import STOCK_RESTORING_STATUSES, LogActorType, OrderChannel, OrderStatus, PaymentMethod
from orders.models import Order, OrderStatusLog, PaymentRecord
from orders.selectors import get_cart_with_items

SEED_NOTE_PREFIX = "demo-seed:"

_HAPPY_PATH = [OrderStatus.CONFIRMED, OrderStatus.PROCESSING, OrderStatus.SHIPPED, OrderStatus.DELIVERED]


def _email(local: str) -> str:
    return f"{local}@{DEMO_EMAIL_DOMAIN}"


# Keys: key, customer, channel, days (placed N days ago), lines [(sku, qty)],
# fee (delivery fee), path (statuses after pending, in order), payments
# [(amount | "full", method, reference)], note (customer note), address (index).
ORDERS: list[dict[str, Any]] = [
    {
        "key": "o01",
        "customer": _email("sita.sharma"),
        "channel": OrderChannel.ONLINE,
        "days": 52,
        "lines": [("APL-MBA13-M4-16-256", 1), ("LOGI-MXM3S-GRA", 1)],
        "path": _HAPPY_PATH,
        "payments": [("full", PaymentMethod.COD, "")],
        "note": "Please call before delivery.",
    },
    {
        "key": "o02",
        "customer": _email("ram.thapa"),
        "channel": OrderChannel.ONLINE,
        "days": 46,
        "lines": [("SONY-WH1000XM6-BLK", 1)],
        "path": _HAPPY_PATH,
        "payments": [("full", PaymentMethod.BANK_TRANSFER, "NIC-ASIA-778120")],
    },
    {
        "key": "o03",
        "customer": _email("bikash.gurung"),
        "channel": OrderChannel.WALK_IN,
        "days": 40,
        "lines": [("ASUS-TUF-A15-16-512", 1)],
        "path": _HAPPY_PATH,
        "payments": [("full", PaymentMethod.CASH, "")],
    },
    {
        "key": "o04",
        "customer": _email("anjali.shrestha"),
        "channel": OrderChannel.PHONE,
        "days": 34,
        "lines": [("APL-IP17-256-WHT", 1), ("SONY-WF1000XM5-SLV", 1)],
        "path": _HAPPY_PATH,
        "payments": [("full", PaymentMethod.BANK_TRANSFER, "GLOBAL-IME-55120")],
    },
    {
        "key": "o05",
        "customer": _email("prakash.adhikari"),
        "channel": OrderChannel.ONLINE,
        "days": 27,
        "lines": [("LEN-LEGION5P-16-1TB", 1)],
        "fee": "250",
        "path": _HAPPY_PATH,
        "payments": [("full", PaymentMethod.COD, "")],
    },
    {
        "key": "o06",
        "customer": _email("nabin.kc"),
        "channel": OrderChannel.ONLINE,
        "days": 22,
        "lines": [("XMI-RN15P-256-BLK", 2)],
        "fee": "200",
        "path": [(OrderStatus.CANCELLED, "customer", "Ordered twice by mistake.")],
    },
    {
        "key": "o07",
        "customer": _email("sunita.rai"),
        "channel": OrderChannel.ONLINE,
        "days": 18,
        "lines": [("SAM-S26U-256-VIO", 1)],
        "fee": "300",
        "path": [
            *_HAPPY_PATH,
            (OrderStatus.RETURN_REQUESTED, "customer", "Colour differs from the photos."),
            (OrderStatus.RETURNED, "staff", "Unopened; accepted for return."),
        ],
        "payments": [
            ("full", PaymentMethod.BANK_TRANSFER, "NABIL-903311"),
            ("refund", PaymentMethod.BANK_TRANSFER, "NABIL-REFUND-903311"),
        ],
    },
    {
        "key": "o08",
        "customer": _email("kabita.tamang"),
        "channel": OrderChannel.WALK_IN,
        "days": 14,
        "lines": [("ASUS-TUF-A15-16-512", 1), ("KEY-K2PRO-BRN", 1)],
        "path": _HAPPY_PATH,
        "payments": [("full", PaymentMethod.CASH, "")],
    },
    {
        "key": "o09",
        "customer": _email("sita.sharma"),
        "channel": OrderChannel.ONLINE,
        "days": 11,
        "address": 1,
        "lines": [("SONY-WF1000XM5-BLK", 1)],
        "path": [*_HAPPY_PATH, (OrderStatus.RETURN_REQUESTED, "customer", "Right earbud does not stay in.")],
        "payments": [("full", PaymentMethod.COD, "")],
    },
    {
        "key": "o10",
        "customer": _email("ram.thapa"),
        "channel": OrderChannel.PHONE,
        "days": 7,
        "lines": [("LG-27GS95QE", 1), ("KEY-K2PRO-RED", 1)],
        "path": [OrderStatus.CONFIRMED, OrderStatus.PROCESSING, OrderStatus.SHIPPED],
        "payments": [("50000", PaymentMethod.BANK_TRANSFER, "NIC-ASIA-781004")],
        "note": "Advance paid; balance on delivery.",
    },
    {
        "key": "o11",
        "customer": _email("anjali.shrestha"),
        "channel": OrderChannel.ONLINE,
        "days": 4,
        "lines": [("APL-IPADAIR11-128-WIFI", 1)],
        "path": [OrderStatus.CONFIRMED, OrderStatus.PROCESSING],
    },
    {
        "key": "o12",
        "customer": _email("prakash.adhikari"),
        "channel": OrderChannel.ONLINE,
        "days": 2,
        "lines": [("DELL-U2724D", 1)],
        "fee": "250",
        "path": [OrderStatus.CONFIRMED],
    },
    {
        "key": "o13",
        "customer": LEGACY_DEMO_EMAIL,
        "channel": OrderChannel.ONLINE,
        "days": 0.3,
        "lines": [("ASUS-G14-16-1TB", 1), ("LOGI-MXM3S-GRA", 1)],
        "path": [],
    },
]

# Open carts — shoppers mid-session, for testing the cart and checkout screens.
CARTS: list[tuple[str, list[tuple[str, int]]]] = [
    (_email("kabita.tamang"), [("APL-IP17-256-BLK", 1)]),
    (_email("nabin.kc"), [("XMI-RN15P-128-BLU", 1), ("SONY-WF1000XM5-BLK", 1)]),
    (LEGACY_DEMO_EMAIL, [("APL-MBA13-M4-16-256", 1)]),
]


class Command(BaseCommand):
    help = (
        "Seed 13 demo orders across every status, channel, and payment state (placed through checkout / "
        "staff placement and walked through the status machine, backdated over ~8 weeks) plus three open "
        "carts — or remove every demo shopper's orders with --remove. Development-only; idempotent."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--remove", action="store_true", help="Delete every order placed by a demo shopper.")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        require_development("seed_demo_orders")
        if options["remove"]:
            self._remove()
            return
        self.staff = get_user_by_username("demo.sales") or get_first_active_staff_account()
        if self.staff is None:
            raise CommandError("No active staff account. Run seed_demo_staff (or bootstrap_superadmin) first.")
        seeded = {
            note.removeprefix(SEED_NOTE_PREFIX)
            for note in Order.objects.filter(staff_note__startswith=SEED_NOTE_PREFIX).values_list(
                "staff_note", flat=True
            )
        }
        # Replaying a made-up history must not email the demo shoppers.
        with order_mail.suppressed():
            created = sum(self._seed_order(spec) for spec in ORDERS if spec["key"] not in seeded)
        carts = sum(self._seed_cart(email, lines) for email, lines in CARTS)
        self.stdout.write(f"  orders: {created} order(s) created ({len(ORDERS)} total), {carts} open cart(s) filled.")

    def _resolve(self, spec_lines: list[tuple[str, int]], label: str) -> list[tuple[Any, int]] | None:
        lines = []
        for sku, quantity in spec_lines:
            variant = get_variant_by_sku(sku)
            if variant is None:
                self.stdout.write(f"  orders: skipping {label} — SKU {sku} is not in the catalogue.")
                return None
            lines.append((variant, quantity))
        return lines

    def _seed_order(self, spec: dict[str, Any]) -> bool:
        customer = get_customer_by_email(spec["customer"])
        lines = self._resolve(spec["lines"], spec["key"])
        if customer is None or lines is None:
            if customer is None:
                self.stdout.write(f"  orders: skipping {spec['key']} — {spec['customer']} is not seeded.")
            return False
        address = list(get_addresses(customer))[spec.get("address", 0)]

        if spec["channel"] == OrderChannel.ONLINE:
            cart = get_cart_with_items(customer)
            for item in list(cart.items.all()) if cart else []:
                services.remove_cart_item(item=item)  # start from an empty cart
            for variant, quantity in lines:
                services.add_cart_item(customer=customer, variant=variant, quantity=quantity)
            order = services.checkout(
                customer=customer,
                address=address,
                customer_note=spec.get("note", ""),
                expected_total=services.lines_total((variant.price, quantity) for variant, quantity in lines),
            )
        else:
            order = services.place_order_for_customer(
                actor=self.staff,
                customer=customer,
                items=lines,
                shipping_address=services.snapshot_address(address),
                channel=spec["channel"],
                customer_note=spec.get("note", ""),
            )

        if spec.get("fee"):
            order = services.set_delivery_fee(actor=self.staff, order=order, delivery_fee=Decimal(spec["fee"]))
        # Money received is recorded before the walk (a cancelled or returned
        # order takes no further payments), refunds after it. The derived payment
        # status depends only on the final status and the payment sum, and the
        # timestamps are backdated below.
        payments = spec.get("payments", [])
        self._record_payments(order, [p for p in payments if p[0] != "refund"])
        for step in spec.get("path", []):
            to_status, who, note = step if isinstance(step, tuple) else (step, "staff", "")
            if who == "customer":
                order = services.transition_order(
                    order=order,
                    to_status=to_status,
                    actor_type=LogActorType.CUSTOMER,
                    actor_label=customer.email,
                    note=note,
                )
            else:
                order = services.transition_order(
                    order=order,
                    to_status=to_status,
                    actor_type=LogActorType.STAFF,
                    actor_label=self.staff.username,
                    actor=self.staff,
                    note=note,
                )
        self._record_payments(order, [p for p in payments if p[0] == "refund"])

        self._backdate(order, spec["days"], spec["key"])
        return True

    def _record_payments(self, order: Order, payments: list[tuple[str, str, str]]) -> None:
        order.refresh_from_db()
        for amount, method, reference in payments:
            value = {"full": order.grand_total, "refund": -order.grand_total}.get(amount) or Decimal(amount)
            services.record_payment(actor=self.staff, order=order, amount=value, method=method, reference=reference)

    def _backdate(self, order: Order, days: float, key: str) -> None:
        """Place the order ``days`` ago and space its history out over the following days."""
        placed = days_ago(days, hour=10 + int(days) % 8)
        logs = list(OrderStatusLog.objects.filter(order=order).order_by("created_at"))
        step = min(timedelta(days=1), (timezone.now() - placed) / (len(logs) + 1))
        moments = [placed + step * index for index in range(len(logs))]
        for log, moment in zip(logs, moments, strict=True):
            OrderStatusLog.objects.filter(pk=log.pk).update(created_at=moment)
        delivered = next(
            (m for log, m in zip(logs, moments, strict=True) if log.to_status == OrderStatus.DELIVERED), None
        )
        last = moments[-1] if moments else placed
        for payment in PaymentRecord.objects.filter(order=order).order_by("created_at"):
            PaymentRecord.objects.filter(pk=payment.pk).update(
                created_at=(last if payment.amount < 0 else (delivered or placed + step / 2))
            )
        Order.objects.filter(pk=order.pk).update(
            created_at=placed,
            updated_at=last,
            delivered_at=delivered if order.delivered_at else None,
            closed_at=last if order.closed_at else None,
            staff_note=f"{SEED_NOTE_PREFIX}{key}",
        )

    def _seed_cart(self, email: str, spec_lines: list[tuple[str, int]]) -> bool:
        customer = get_customer_by_email(email)
        lines = self._resolve(spec_lines, f"cart for {email}")
        if customer is None or lines is None:
            return False
        cart = get_cart_with_items(customer)
        if cart is not None and cart.items.exists():
            return False
        for variant, quantity in lines:
            services.add_cart_item(customer=customer, variant=variant, quantity=quantity)
        return True

    def _remove(self) -> None:
        orders = Order.objects.filter(
            Q(customer__email__iendswith=f"@{DEMO_EMAIL_DOMAIN}") | Q(customer__email__iexact=LEGACY_DEMO_EMAIL)
        ).prefetch_related("items__variant")
        count = 0
        for order in orders:
            # Give back the stock an open or completed order still holds, through the
            # same compensating ledger entry a cancellation writes, so re-seeding
            # starts from the catalogue's stock levels.
            if order.status not in STOCK_RESTORING_STATUSES:
                # Lock order shared with placement and cancellation (deadlock-safe).
                for item in sorted(order.items.all(), key=lambda item: services.variant_lock_key(item.variant_id)):
                    restore_stock(variant=item.variant, quantity=item.quantity, order_reference=order.order_number)
            # A linked refund PROTECTs the payment it reverses, so it goes first.
            PaymentRecord.objects.filter(order=order, reverses__isnull=False).delete()
            order.delete()  # cascades items, status logs, payments
            count += 1
        self.stdout.write(f"  orders: removed {count} demo order(s) and returned their stock.")
