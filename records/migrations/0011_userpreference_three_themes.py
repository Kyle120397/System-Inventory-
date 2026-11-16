from django.db import migrations, models


# Old account themes map onto the three current ones: both light palettes
# become Light, and the dark palettes (Dark, Cyber) become Dark.
THEME_MAP = {
    "standard-light": "light",
    "modern-light": "light",
    "cyber": "dark",
    "dark": "dark",
}


def map_old_themes(apps, schema_editor):
    UserPreference = apps.get_model("records", "UserPreference")
    for old, new in THEME_MAP.items():
        if old != new:
            UserPreference.objects.filter(theme=old).update(theme=new)


def restore_old_themes(apps, schema_editor):
    UserPreference = apps.get_model("records", "UserPreference")
    UserPreference.objects.filter(theme="light").update(theme="standard-light")
    UserPreference.objects.filter(theme="notepad").update(theme="standard-light")


class Migration(migrations.Migration):

    dependencies = [
        ("records", "0010_logs"),
    ]

    operations = [
        migrations.AlterField(
            model_name="userpreference",
            name="theme",
            field=models.CharField(
                choices=[
                    ("notepad", "Notepad"),
                    ("light", "Light"),
                    ("dark", "Dark"),
                ],
                default="light",
                max_length=20,
            ),
        ),
        migrations.RunPython(map_old_themes, restore_old_themes),
    ]
