"""Drop foreign-key indexes that a composite or unique index already leads with.

Each foreign key below is the leading column of another full (non-partial)
btree index on its table, which serves every lookup, join and ON DELETE check
on that column, so its own single-column index only cost write time and space
(the 2026-12-11 index audit; DATA_CONTRACT.md Indexes). The covering index is
named in a comment on each field.

Hand-written, deliberately: the AlterField that makemigrations generates for
``db_index=False`` drops and re-adds every foreign-key constraint (a full
validation scan under lock per table) and, on inventory, also drops the
partial unique indexes on the same column (``uniq_primary_image_per_product``,
``uniq_default_variant_per_product``) without recreating them. Here the
AlterField only updates Django's state, and the database drops exactly the
one index by name. Reversible: the reverse recreates each index.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("promotions", "0002_coupons"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="campaignitem",
                    name="campaign",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="promotions.campaign",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "promotions_campaignitem_campaign_id_c1b6032b";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "promotions_campaignitem_campaign_id_c1b6032b" ON "promotions_campaignitem" ("campaign_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="couponredemption",
                    name="coupon",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="redemptions",
                        to="promotions.coupon",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "promotions_couponredemption_coupon_id_189ea887";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "promotions_couponredemption_coupon_id_189ea887" ON "promotions_couponredemption" ("coupon_id");',
                ),
            ],
        ),
    ]
