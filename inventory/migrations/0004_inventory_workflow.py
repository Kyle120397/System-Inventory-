# Generated for the Technical Inventory workflow expansion.

import decimal
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0003_rename_sku_product_serial_product_date_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EquipmentRelease",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("release_date", models.DateField(default=django.utils.timezone.localdate)),
                (
                    "activity",
                    models.CharField(
                        choices=[
                            ("installation", "INSTALLATION"),
                            ("troubleshoot_change_modem", "TROUBLESHOOT (CHANGE MODEM)"),
                            ("replacement", "REPLACEMENT"),
                            ("pull_out", "PULL-OUT"),
                            ("project", "PROJECT"),
                            ("extra_router", "EXTRA ROUTER"),
                            ("troubleshoot_extra", "TROUBLESHOOT/EXTRA"),
                            ("activation", "ACTIVATION"),
                        ],
                        max_length=40,
                    ),
                ),
                ("gpon", models.CharField(blank=True, max_length=100, verbose_name="GPON")),
                (
                    "serial_number",
                    models.CharField(blank=True, max_length=100, verbose_name="Serial #"),
                ),
                (
                    "mac_address",
                    models.CharField(blank=True, max_length=100, verbose_name="MAC Address"),
                ),
                (
                    "remarks",
                    models.CharField(
                        blank=True,
                        help_text="Building, room, cabinet, or service location",
                        max_length=255,
                        verbose_name="Remarks / Location",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("installed", "INSTALLED"),
                            ("not_yet_returned", "NOT YET RETURNED"),
                            ("returned", "RETURNED"),
                        ],
                        default="installed",
                        max_length=30,
                    ),
                ),
                ("technical_in_charge", models.CharField(max_length=150)),
                ("endorsed_to", models.CharField(blank=True, max_length=150)),
                ("returned_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="inventory_releases_created",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "product",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="equipment_releases",
                        to="inventory.product",
                    ),
                ),
                (
                    "returned_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="inventory_releases_returned",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-release_date", "-created_at"],
            },
        ),
        migrations.CreateModel(
            name="CollectionRecord",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "collection_date",
                    models.DateField(default=django.utils.timezone.localdate),
                ),
                (
                    "cash_amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=decimal.Decimal("0.00"),
                        max_digits=12,
                    ),
                ),
                (
                    "online_payment",
                    models.DecimalField(
                        decimal_places=2,
                        default=decimal.Decimal("0.00"),
                        max_digits=12,
                    ),
                ),
                ("prepared_by", models.CharField(max_length=150, verbose_name="Prep by F.E.")),
                ("approved_by", models.CharField(blank=True, max_length=150, verbose_name="Approver")),
                ("date_received", models.DateField(blank=True, null=True)),
                ("date_remitted", models.DateField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "PENDING"),
                            ("received", "RECEIVED"),
                            ("remitted", "REMITTED"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("remarks", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="inventory_collections_created",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="inventory_collections_updated",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-collection_date", "-created_at"],
            },
        ),
        migrations.CreateModel(
            name="StockMovement",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "movement_type",
                    models.CharField(
                        choices=[
                            ("release", "Stock Out"),
                            ("return", "Returned to Stock"),
                            ("adjustment", "Adjustment"),
                        ],
                        max_length=20,
                    ),
                ),
                ("quantity", models.PositiveIntegerField(default=1)),
                ("balance_after", models.IntegerField()),
                ("notes", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="inventory_stock_movements",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "product",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stock_movements",
                        to="inventory.product",
                    ),
                ),
                (
                    "release",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="stock_movements",
                        to="inventory.equipmentrelease",
                    ),
                ),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="equipmentrelease",
            index=models.Index(fields=["release_date"], name="inv_rel_date_idx"),
        ),
        migrations.AddIndex(
            model_name="equipmentrelease",
            index=models.Index(fields=["activity"], name="inv_rel_act_idx"),
        ),
        migrations.AddIndex(
            model_name="equipmentrelease",
            index=models.Index(fields=["status"], name="inv_rel_status_idx"),
        ),
        migrations.AddIndex(
            model_name="collectionrecord",
            index=models.Index(
                fields=["collection_date", "status"],
                name="inv_coll_date_stat_idx",
            ),
        ),
    ]
