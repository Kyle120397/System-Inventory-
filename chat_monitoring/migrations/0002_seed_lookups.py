from django.db import migrations

from chat_monitoring.services.normalize import CONCERN_CATALOG, LOCAL_CATALOG


def seed(apps, schema_editor):
    Local = apps.get_model("chat_monitoring", "Local")
    ConcernType = apps.get_model("chat_monitoring", "ConcernType")
    for name in LOCAL_CATALOG:
        Local.objects.get_or_create(name=name)
    for name, group, is_outage in CONCERN_CATALOG:
        ConcernType.objects.get_or_create(name=name, defaults={"group": group, "is_outage": is_outage})


class Migration(migrations.Migration):
    dependencies = [("chat_monitoring", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
