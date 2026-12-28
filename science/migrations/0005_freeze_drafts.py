from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("science", "0004_aggregatedraft")]
    operations = [
        migrations.RunSQL(
            "CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON science_aggregatedraft FOR EACH ROW EXECUTE FUNCTION prevent_revision();",
            "DROP TRIGGER immutable ON science_aggregatedraft;",
        )
    ]
