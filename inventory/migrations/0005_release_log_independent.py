import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def copy_equipment_names(apps, schema_editor):
    EquipmentRelease = apps.get_model("inventory", "EquipmentRelease")
    for release in EquipmentRelease.objects.select_related("product").all().iterator():
        if release.product_id and release.product:
            release.equipment = release.product.name
            release.save(update_fields=["equipment"])


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0004_inventory_workflow"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="equipmentrelease",
            name="equipment",
            field=models.CharField(blank=True, default="", max_length=200),
            preserve_default=False,
        ),
        migrations.RunPython(copy_equipment_names, migrations.RunPython.noop),
        migrations.RenameField(
            model_name="equipmentrelease",
            old_name="product",
            new_name="legacy_product",
        ),
        migrations.AlterField(
            model_name="equipmentrelease",
            name="legacy_product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="legacy_equipment_releases",
                to="inventory.product",
            ),
        ),
        migrations.AlterField(
            model_name="equipmentrelease",
            name="equipment",
            field=models.CharField(max_length=200),
        ),
        migrations.AlterField(
            model_name="equipmentrelease",
            name="remarks",
            field=models.CharField(
                blank=True,
                help_text="Location or building",
                max_length=255,
                verbose_name="Remarks / Location",
            ),
        ),
        migrations.AlterField(
            model_name="equipmentrelease",
            name="status",
            field=models.CharField(
                blank=True,
                choices=[
                    ("installed", "INSTALLED"),
                    ("pending", "PENDING"),
                    ("reschedule", "RESCHEDULE"),
                    ("modem_replacement", "MODEM REPLACEMENT"),
                    ("returned", "RETURNED"),
                ],
                default="",
                max_length=30,
            ),
        ),
        migrations.AlterField(
            model_name="equipmentrelease",
            name="endorsed_to",
            field=models.CharField(
                blank=True,
                help_text="Engineer who provided the status update through Viber",
                max_length=150,
                verbose_name="Endorsed To",
            ),
        ),
        migrations.AddField(
            model_name="equipmentrelease",
            name="updated_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="inventory_releases_updated",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RemoveField(
            model_name="equipmentrelease",
            name="returned_by",
        ),
        migrations.RemoveField(
            model_name="equipmentrelease",
            name="returned_at",
        ),
        migrations.DeleteModel(
            name="StockMovement",
        ),
    ]
