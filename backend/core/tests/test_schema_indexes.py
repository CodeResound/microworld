"""The migrated schema keeps every index the models declare, and no foreign key
is left unindexed.

Added with the 2026-12-11 index audit, which dropped 32 single-column
foreign-key indexes that a composite or unique index already leads with
(``db_index=False`` on the field). Two ways that can go wrong later:

- a migration drops more than it says. The ``AlterField`` Django generates
  for ``db_index=False`` also dropped the partial unique indexes on the same
  column (``uniq_primary_image_per_product``, ``uniq_default_variant_per_product``)
  without recreating them, which is why those migrations are hand-written;
- the covering index is removed or reordered, leaving the foreign key with no
  index at all (every join and ON DELETE check would then scan the table).

Runs on SQLite and PostgreSQL: both introspect index names and column order.
"""

from __future__ import annotations

from django.apps import apps
from django.db import connection, models
from django.test import TestCase

PROJECT_APPS = {
    "audit",
    "authenticate",
    "backups",
    "company",
    "content",
    "customers",
    "inventory",
    "notifications",
    "orders",
    "policy_engine",
    "promotions",
}


def _project_models() -> list[type[models.Model]]:
    return [
        model
        for model in apps.get_models()
        if model._meta.app_label in PROJECT_APPS and model._meta.managed and not model._meta.proxy
    ]


def _db_indexes(model: type[models.Model]) -> dict[str, list[str]]:
    """Index (and unique-constraint) name → its columns in order."""
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, model._meta.db_table)
    return {
        name: info["columns"]
        for name, info in constraints.items()
        if (info["index"] or info["unique"]) and not info["primary_key"]
    }


class DeclaredIndexesExistTests(TestCase):
    def test_every_declared_index_and_unique_constraint_is_in_the_database(self) -> None:
        missing = []
        for model in _project_models():
            present = set(_db_indexes(model))
            declared = [index.name for index in model._meta.indexes]
            declared += [
                constraint.name
                for constraint in model._meta.constraints
                if isinstance(constraint, models.UniqueConstraint)
            ]
            missing += [f"{model._meta.db_table}.{name}" for name in declared if name not in present]
        self.assertEqual(missing, [])


class ForeignKeysStayIndexedTests(TestCase):
    def test_every_unindexed_foreign_key_leads_another_index(self) -> None:
        """A foreign key with ``db_index=False`` must be the first column of
        some other index on its table."""
        uncovered = []
        for model in _project_models():
            leading = {columns[0] for columns in _db_indexes(model).values() if columns}
            for field in model._meta.local_fields:
                if isinstance(field, models.ForeignKey) and not field.db_index and field.column not in leading:
                    uncovered.append(f"{model._meta.db_table}.{field.column}")
        self.assertEqual(uncovered, [])

    def test_the_partial_unique_indexes_survive_the_index_tidy(self) -> None:
        """Named explicitly: these were the collateral drops of the generated
        migration (see the module docstring)."""
        from inventory.models import ProductImage, ProductVariant

        self.assertIn("uniq_primary_image_per_product", _db_indexes(ProductImage))
        self.assertIn("uniq_default_variant_per_product", _db_indexes(ProductVariant))
