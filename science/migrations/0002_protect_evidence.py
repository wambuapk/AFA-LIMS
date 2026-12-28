from django.db import migrations

TABLES = (
    "catalogue_batch",
    "catalogue_mapping",
    "catalogue_publication",
    "science_check",
    "science_work",
    "science_result",
    "science_review",
    "science_certificate",
    "science_impact",
    "science_withdrawal",
)


class Migration(migrations.Migration):
    dependencies = [
        ("intake", "0002_protect_history"),
        ("catalogue", "0001_initial"),
        ("science", "0001_initial"),
    ]
    operations = [
        migrations.RunSQL(
            "".join(
                f"CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION prevent_revision();"
                for t in TABLES
            ),
            "".join(f"DROP TRIGGER immutable ON {t};" for t in TABLES),
        )
    ]
