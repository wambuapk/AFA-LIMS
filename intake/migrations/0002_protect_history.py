from django.db import migrations

TABLES = (
    "staff_event",
    "staff_policy",
    "intake_sample",
    "intake_receipt",
    "intake_decision",
    "intake_notice",
    "intake_custody",
)


class Migration(migrations.Migration):
    dependencies = [("intake", "0001_initial")]
    operations = [
        migrations.RunSQL(
            """
    CREATE FUNCTION prevent_revision() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      RAISE EXCEPTION 'Protected history requires a new version';
    END $$;
    """
            + "".join(
                f"CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION prevent_revision();"
                for t in TABLES
            ),
            "".join(f"DROP TRIGGER immutable ON {t};" for t in TABLES)
            + "DROP FUNCTION prevent_revision();",
        )
    ]
