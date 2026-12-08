"""Order lines snapshot the regular price and the campaign behind a deal price
(ROADMAP.md §20, Phase 1).

Additive. ``regular_unit_price`` is added nullable, backfilled from
``unit_price`` (every existing line was charged its regular price: there were
no deals before this migration), then made required. Reversible: reversing
drops the three columns, and the backfill has nothing to undo.
"""

from django.db import migrations, models
from django.db.models import F


def backfill_regular_price(apps, schema_editor):  # noqa: ANN001, ANN201
    OrderItem = apps.get_model("orders", "OrderItem")
    OrderItem.objects.filter(regular_unit_price__isnull=True).update(regular_unit_price=F("unit_price"))


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0004_order_payment_status_and_number_search"),
    ]

    operations = [
        migrations.AddField(
            model_name="orderitem",
            name="regular_unit_price",
            field=models.DecimalField(decimal_places=2, max_digits=12, null=True),
        ),
        migrations.RunPython(backfill_regular_price, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="orderitem",
            name="regular_unit_price",
            field=models.DecimalField(decimal_places=2, max_digits=12),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="campaign_name",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="campaign_code",
            field=models.CharField(blank=True, max_length=40),
        ),
    ]
