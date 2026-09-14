"""Remove the `staff` authority tier: `AuthorityType` becomes superadmin | admin.

The owner holds `superadmin` and everyone who works in the store holds `admin`,
each with their own login. Admin does everything except manage accounts, delete
structural catalogue records, and trigger a database backup.

**Non-destructive and reversible.** `authority_type` stays a `CharField(20)`;
only its `choices` change, and Django validates choices in Python rather than
with a database constraint — `sqlmigrate` for the `AlterField` below prints
`(no-op)`. No column is added, dropped, or retyped.

The `RunPython` step runs *first* and promotes any surviving `staff` row to
`admin`. It also sets `is_staff=True` on those rows, which is the part that is
easy to miss: a staff account carried `is_staff=False` (the old manager derived
the flag from the tier), and every protected view gates on `is_staff`. Promoting
the tier without the flag would leave the account holding `admin` on paper and
still unable to reach a single endpoint — the exact defect this change exists to
remove.

Reversal restores the three-value enum but leaves the promoted rows as `admin`:
which admins were once staff is not recorded anywhere, so inventing that
distinction on the way back would be a guess. `audit.ActorType.STAFF` is
deliberately retained — `AuditEvent` is append-only and refuses deletion, so a
value that was ever writable must stay decodable.
"""

from django.db import migrations, models


def promote_staff_to_admin(apps, schema_editor):
    """Any `staff` account becomes an `admin` account that can actually log in."""
    User = apps.get_model("authenticate", "User")
    User.objects.filter(authority_type="staff").update(authority_type="admin", is_staff=True)


def noop_reverse(apps, schema_editor):
    """Reverse is a no-op: promoted rows stay `admin` (see the module docstring)."""


class Migration(migrations.Migration):
    dependencies = [
        ("authenticate", "0005_english_only_names"),
    ]

    operations = [
        migrations.RunPython(promote_staff_to_admin, noop_reverse),
        migrations.AlterField(
            model_name="user",
            name="authority_type",
            field=models.CharField(
                choices=[("superadmin", "Superadmin"), ("admin", "Admin")],
                db_index=True,
                max_length=20,
            ),
        ),
    ]
