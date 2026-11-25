"""Give Stock Unit permissions to everyone who has the matching Product permission.

Inventory pages require every model in the module's read set (core/modules.py).
Without this grant, adding StockUnit to that set would lock every existing
inventory user out with 403. view/add/change/delete_product -> *_stockunit,
for groups and for direct user grants. Nothing is removed on reverse.
"""

from django.conf import settings
from django.contrib.auth.management import create_permissions
from django.db import migrations

ACTIONS = ("view", "add", "change", "delete")


def grant_stock_unit_permissions(apps, schema_editor):
    # Permissions are normally created after migrate; create them now so they can be granted.
    app_config = apps.get_app_config("inventory")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0)
    app_config.models_module = None

    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    for action in ACTIONS:
        old = Permission.objects.filter(content_type__app_label="inventory", codename=f"{action}_product").first()
        new = Permission.objects.filter(content_type__app_label="inventory", codename=f"{action}_stockunit").first()
        if old is None or new is None:
            continue
        for group in Group.objects.filter(permissions=old):
            group.permissions.add(new)
        for user in User.objects.filter(user_permissions=old):
            user.user_permissions.add(new)


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0010_stock_units"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(grant_stock_unit_permissions, migrations.RunPython.noop),
    ]
