"""Home Browse sections: categories pinned to the storefront home.

Additive: one new table (content DATA_CONTRACT.md §7). Reversing drops it and
the pins with it; the categories and products are untouched.
"""

import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("content", "0005_tidy_fk_indexes"),
        ("inventory", "0008_tidy_fk_indexes"),
    ]

    operations = [
        migrations.CreateModel(
            name="HomeCategorySection",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("heading", models.CharField(blank=True, max_length=80)),
                ("position", models.PositiveIntegerField(default=0)),
                ("is_published", models.BooleanField(default=False)),
                (
                    "category",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="inventory.category",
                    ),
                ),
            ],
            options={
                "ordering": ["position", "created_at"],
                "indexes": [models.Index(fields=["is_published", "position"], name="idx_home_section_pub_pos")],
                "constraints": [models.UniqueConstraint(fields=("category",), name="uniq_home_section_category")],
            },
        ),
    ]
