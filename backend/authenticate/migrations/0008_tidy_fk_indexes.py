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
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("authenticate", "0007_staff_email_recovery_backup_codes"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="authevent",
                    name="subject",
                    field=models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="auth_events_about",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "authenticate_authevent_subject_id_e40a0628";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "authenticate_authevent_subject_id_e40a0628" ON "authenticate_authevent" ("subject_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="authsession",
                    name="user",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sessions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "authenticate_authsession_user_id_d64e102f";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "authenticate_authsession_user_id_d64e102f" ON "authenticate_authsession" ("user_id");',
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="usertoken",
                    name="user",
                    field=models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="email_tokens",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(
                    sql='DROP INDEX IF EXISTS "authenticate_usertoken_user_id_1ee788a2";',
                    reverse_sql='CREATE INDEX IF NOT EXISTS "authenticate_usertoken_user_id_1ee788a2" ON "authenticate_usertoken" ("user_id");',
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="authevent",
            index=models.Index(fields=["subject", "created_at"], name="idx_authevent_subject_time"),
        ),
        migrations.AddIndex(
            model_name="usertoken",
            index=models.Index(fields=["expires_at"], name="idx_usertoken_expires"),
        ),
    ]
