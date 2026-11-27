"""Products become one row per item; each earlier stockroom row becomes a delivery.

Before this, every delivery was added as its own Product, so the stockroom showed
e.g. "Mercusys 30G AC 1200" three times. This migration:

1. Creates a StockDelivery for every existing product row that has units or a file
   (its received date, its units, its file), so that history is kept.
2. Merges products whose names match (ignoring case and extra spaces) into the
   oldest one: units, deliveries and old release links move over, typed
   quantities are added up, and empty details are filled from the others.

Nothing is deleted except the now-empty duplicate product rows. Not reversible.
"""

from django.db import migrations


def _key(name):
    return " ".join((name or "").split()).casefold()


def forwards(apps, schema_editor):
    Product = apps.get_model("inventory", "Product")
    StockUnit = apps.get_model("inventory", "StockUnit")
    StockDelivery = apps.get_model("inventory", "StockDelivery")
    EquipmentRelease = apps.get_model("inventory", "EquipmentRelease")

    # 1. One delivery per existing product row.
    for product in Product.objects.order_by("pk"):
        units = StockUnit.objects.filter(product=product, delivery__isnull=True)
        count = units.count()
        if not count and not product.attachment:
            continue
        first = units.exclude(created_by=None).order_by("pk").first()
        delivery = StockDelivery.objects.create(
            product=product,
            date_received=product.date,
            unit_count=count,
            attachment=product.attachment.name if product.attachment else None,
            remarks=f"Item code {product.serial}" if product.serial else "",
            created_by=first.created_by if first else None,
        )
        units.update(delivery=delivery)
        if product.attachment:
            product.attachment = None
            product.save(update_fields=["attachment"])

    # 2. Merge same-name products into the oldest one.
    groups = {}
    for product in Product.objects.order_by("pk"):
        groups.setdefault(_key(product.name), []).append(product)
    for products in groups.values():
        if len(products) < 2:
            continue
        keeper, duplicates = products[0], products[1:]
        for dup in duplicates:
            StockUnit.objects.filter(product=dup).update(product=keeper)
            StockDelivery.objects.filter(product=dup).update(product=keeper)
            EquipmentRelease.objects.filter(legacy_product=dup).update(legacy_product=keeper)
            keeper.quantity += dup.quantity
            keeper.tracks_units = keeper.tracks_units and dup.tracks_units
            for field in ("price", "local", "description", "created_by_id"):
                if not getattr(keeper, field) and getattr(dup, field):
                    setattr(keeper, field, getattr(dup, field))
            if dup.date and (not keeper.date or dup.date < keeper.date):
                keeper.date = dup.date
            dup_serial = dup.serial
            dup.delete()
            if not keeper.serial and dup_serial:
                keeper.serial = dup_serial
        if keeper.tracks_units:
            keeper.quantity = StockUnit.objects.filter(product=keeper, status="in_stock").count()
        keeper.save()


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0015_products_catalog_and_deliveries"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
