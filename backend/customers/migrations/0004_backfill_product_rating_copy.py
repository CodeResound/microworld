"""Backfill inventory's copy of each product's published-review summary.

`inventory.0004` adds `Product.rating_average` / `rating_count`, written from
here on by `customers.services.refresh_rating_copy`. This fills them for the
reviews that already exist. It lives in customers because customers owns
reviews. Reversing it is a no-op: reversing `inventory.0004` drops the columns.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import migrations
from django.db.models import Avg, Count


def backfill(apps, schema_editor) -> None:
    Review = apps.get_model("customers", "Review")
    Product = apps.get_model("inventory", "Product")
    summaries = (
        Review.objects.filter(status="published")
        .values("product_id")
        .annotate(average=Avg("rating"), count=Count("id"))
    )
    for row in summaries:
        average = Decimal(str(row["average"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        Product.objects.filter(pk=row["product_id"]).update(rating_average=average, rating_count=row["count"])


class Migration(migrations.Migration):
    dependencies = [
        ("customers", "0003_customer_email_security"),
        ("inventory", "0004_product_rating_copy"),
    ]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
