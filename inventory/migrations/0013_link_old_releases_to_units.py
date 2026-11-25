"""Link existing release rows to a stock unit when their serial or MAC matches.

Only the link is set; unit statuses are not changed, because old releases describe
history that may already be out of date. Releases without a match keep their text.
"""

import re

from django.db import migrations


def _mac(value):
    digits = re.sub(r"[\s:.\-]", "", value or "").upper()
    if re.fullmatch(r"[0-9A-F]{12}", digits):
        return ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    return None


def link_releases(apps, schema_editor):
    EquipmentRelease = apps.get_model("inventory", "EquipmentRelease")
    StockUnit = apps.get_model("inventory", "StockUnit")
    if not StockUnit.objects.exists():
        return
    by_serial = {u.serial_number.upper(): u.pk for u in StockUnit.objects.exclude(serial_number=None)}
    by_mac = dict(StockUnit.objects.exclude(mac_address=None).values_list("mac_address", "pk"))
    for release in EquipmentRelease.objects.filter(unit__isnull=True).only("pk", "serial_number", "mac_address"):
        unit_id = by_serial.get((release.serial_number or "").strip().upper()) or by_mac.get(_mac(release.mac_address))
        if unit_id:
            EquipmentRelease.objects.filter(pk=release.pk).update(unit_id=unit_id)


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0012_release_units"),
    ]

    operations = [
        migrations.RunPython(link_releases, migrations.RunPython.noop),
    ]
