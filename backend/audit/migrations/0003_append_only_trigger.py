"""Refuse UPDATE and DELETE on ``audit_auditevent`` in the database itself.

``AuditEvent.save()``/``delete()`` and ``AuditEventQuerySet`` stop the ORM, but
raw SQL and ``AuditEvent._base_manager`` (a plain ``Manager``) bypass both. A
row-level ``BEFORE UPDATE OR DELETE`` trigger closes that: any statement that
would change or remove an existing row raises, whatever issued it.

Row-level, not statement-level, so a statement that matches no rows is not an
error. TRUNCATE is deliberately left alone: the test runner flushes tables with
it, and it needs the table owner's privileges anyway.

PostgreSQL only: on any other backend (the SQLite test settings) both
directions are no-ops. Reversible: the reverse drops the trigger and its
function. Not destructive: no data or column changes.
"""

from django.db import migrations

_CREATE_FUNCTION = """
CREATE OR REPLACE FUNCTION audit_auditevent_refuse_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION USING
        MESSAGE = 'audit_auditevent is append-only: ' || TG_OP || ' is not allowed',
        ERRCODE = 'restrict_violation';
END;
$$
"""

_CREATE_TRIGGER = """
CREATE TRIGGER audit_auditevent_append_only
BEFORE UPDATE OR DELETE ON audit_auditevent
FOR EACH ROW EXECUTE FUNCTION audit_auditevent_refuse_change()
"""

_DROP_TRIGGER = "DROP TRIGGER IF EXISTS audit_auditevent_append_only ON audit_auditevent"
_DROP_FUNCTION = "DROP FUNCTION IF EXISTS audit_auditevent_refuse_change()"


def install_trigger(apps, schema_editor) -> None:
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(_CREATE_FUNCTION, params=None)
    schema_editor.execute(_DROP_TRIGGER, params=None)
    schema_editor.execute(_CREATE_TRIGGER, params=None)


def remove_trigger(apps, schema_editor) -> None:
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(_DROP_TRIGGER, params=None)
    schema_editor.execute(_DROP_FUNCTION, params=None)


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0002_audit_summary_search"),
    ]

    operations = [
        migrations.RunPython(install_trigger, remove_trigger),
    ]
