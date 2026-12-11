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
        ("content", "0004_hero_slides"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="collectionitem",
                    name="collection",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="content.collection",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "content_collectionitem_collection_id_5bf77c2f";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "content_collectionitem_collection_id_5bf77c2f" ON "content_collectionitem" ("collection_id");',
                ),
            ],
        ),
    ]
