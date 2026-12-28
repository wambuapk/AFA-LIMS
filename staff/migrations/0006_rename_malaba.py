"""Keep existing assignments and reports attached to the same laboratory."""

from django.db import migrations


def rename_malaba(apps, schema_editor):
    sites = apps.get_model("staff", "Site").objects.using(schema_editor.connection.alias)
    sites.filter(name="Malaba OSBP").update(name="Malaba Laboratory")


class Migration(migrations.Migration):
    dependencies = (("staff", "0005_activity_report"),)
    operations = (migrations.RunPython(rename_malaba, migrations.RunPython.noop),)
