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
        ("customers", "0008_customer_contact_search_indexes"),
        ("inventory", "0008_tidy_fk_indexes"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="activityevent",
                    name="customer",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="activity_events",
                        to="customers.customer",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "customers_activityevent_customer_id_30398b6a";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "customers_activityevent_customer_id_30398b6a" ON "customers_activityevent" ("customer_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="customersession",
                    name="customer",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sessions",
                        to="customers.customer",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "customers_customersession_customer_id_15dd7ce1";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "customers_customersession_customer_id_15dd7ce1" ON "customers_customersession" ("customer_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="customertoken",
                    name="customer",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tokens",
                        to="customers.customer",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "customers_customertoken_customer_id_cdd4be69";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "customers_customertoken_customer_id_cdd4be69" ON "customers_customertoken" ("customer_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="emailchallenge",
                    name="customer",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="challenges",
                        to="customers.customer",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "customers_emailchallenge_customer_id_24bc340f";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "customers_emailchallenge_customer_id_24bc340f" ON "customers_emailchallenge" ("customer_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="review",
                    name="customer",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="reviews",
                        to="customers.customer",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "customers_review_customer_id_f8bde77f";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "customers_review_customer_id_f8bde77f" ON "customers_review" ("customer_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="review",
                    name="product",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="reviews",
                        to="inventory.product",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "customers_review_product_id_6a9702a5";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "customers_review_product_id_6a9702a5" ON "customers_review" ("product_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="trusteddevice",
                    name="customer",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="trusted_devices",
                        to="customers.customer",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "customers_trusteddevice_customer_id_a74ae88a";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "customers_trusteddevice_customer_id_a74ae88a" ON "customers_trusteddevice" ("customer_id");',
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="emailchallenge",
            index=models.Index(fields=["expires_at"], name="idx_challenge_expires"),
        ),
    ]
