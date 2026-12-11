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
        ("inventory", "0007_product_published_index"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="attribute",
                    name="product_type",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="attributes",
                        to="inventory.producttype",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_attribute_product_type_id_ad95d56c";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_attribute_product_type_id_ad95d56c" ON "inventory_attribute" ("product_type_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="attributevalue",
                    name="attribute",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="values",
                        to="inventory.attribute",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_attributevalue_attribute_id_5c9c07d0";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_attributevalue_attribute_id_5c9c07d0" ON "inventory_attributevalue" ("attribute_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="category",
                    name="department",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="categories",
                        to="inventory.department",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_category_department_id_590a0ec6";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_category_department_id_590a0ec6" ON "inventory_category" ("department_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="category",
                    name="parent",
                    field=models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="children",
                        to="inventory.category",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_category_parent_id_557e1977";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_category_parent_id_557e1977" ON "inventory_category" ("parent_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="product",
                    name="brand",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="products",
                        to="inventory.brand",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_product_brand_id_764cdfc1";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_product_brand_id_764cdfc1" ON "inventory_product" ("brand_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="product",
                    name="category",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="products",
                        to="inventory.category",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_product_category_id_c907876e";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_product_category_id_c907876e" ON "inventory_product" ("category_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="productattributevalue",
                    name="attribute_value",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="product_links",
                        to="inventory.attributevalue",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_productattributevalue_attribute_value_id_cd571a6a";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_productattributevalue_attribute_value_id_cd571a6a" ON "inventory_productattributevalue" ("attribute_value_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="productattributevalue",
                    name="product",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="attribute_links",
                        to="inventory.product",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_productattributevalue_product_id_b24ac027";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_productattributevalue_product_id_b24ac027" ON "inventory_productattributevalue" ("product_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="productimage",
                    name="product",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="images",
                        to="inventory.product",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_productimage_product_id_7c2089a0";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_productimage_product_id_7c2089a0" ON "inventory_productimage" ("product_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="productspecification",
                    name="product",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="specifications",
                        to="inventory.product",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_productspecification_product_id_61f8fba8";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_productspecification_product_id_61f8fba8" ON "inventory_productspecification" ("product_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="productvariant",
                    name="product",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="variants",
                        to="inventory.product",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_productvariant_product_id_dc26f45e";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_productvariant_product_id_dc26f45e" ON "inventory_productvariant" ("product_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="productviewdaily",
                    name="product",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="daily_views",
                        to="inventory.product",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_productviewdaily_product_id_146f203d";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_productviewdaily_product_id_146f203d" ON "inventory_productviewdaily" ("product_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="relatedproduct",
                    name="from_product",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="related_links",
                        to="inventory.product",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_relatedproduct_from_product_id_a296b48f";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_relatedproduct_from_product_id_a296b48f" ON "inventory_relatedproduct" ("from_product_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="stockmovement",
                    name="variant",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stock_movements",
                        to="inventory.productvariant",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_stockmovement_variant_id_ddd5a752";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_stockmovement_variant_id_ddd5a752" ON "inventory_stockmovement" ("variant_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="variantattributevalue",
                    name="variant",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="coordinates",
                        to="inventory.productvariant",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "inventory_variantattributevalue_variant_id_6c952455";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "inventory_variantattributevalue_variant_id_6c952455" ON "inventory_variantattributevalue" ("variant_id");',
                ),
            ],
        ),
    ]
