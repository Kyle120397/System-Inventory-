from django.db import migrations, models


def populate_request_identity(apps, schema_editor):
    RequestRecord = apps.get_model("records", "RequestRecord")

    for record in RequestRecord.objects.select_related("client").iterator():
        record.account_number = record.client.account_number
        record.client_name = record.client.client_name
        record.save(update_fields=["account_number", "client_name"])


class Migration(migrations.Migration):

    dependencies = [
        ("records", "0007_userpreference"),
    ]

    operations = [
        migrations.AddField(
            model_name="requestrecord",
            name="account_number",
            field=models.CharField(default="", max_length=50),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="requestrecord",
            name="client_name",
            field=models.CharField(default="", max_length=200),
            preserve_default=False,
        ),
        migrations.RunPython(
            populate_request_identity,
            migrations.RunPython.noop,
        ),
    ]
