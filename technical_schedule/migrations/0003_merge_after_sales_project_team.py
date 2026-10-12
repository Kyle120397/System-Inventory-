from django.db import migrations


MERGED_NAME = "After-Sales Project Based Team"


def merge_teams(apps, schema_editor):
    Team = apps.get_model("technical_schedule", "Team")
    StaffMember = apps.get_model("technical_schedule", "StaffMember")

    after_sales = Team.objects.filter(name="After-Sales").first()
    project_based = Team.objects.filter(name="Project Based Team").first()

    if after_sales is None and project_based is None:
        return

    merged = after_sales or project_based
    merged.name = MERGED_NAME
    merged.display_order = 30
    merged.save(update_fields=["name", "display_order"])

    if project_based and project_based.pk != merged.pk:
        StaffMember.objects.filter(team=project_based).update(team=merged)
        project_based.delete()


def split_teams(apps, schema_editor):
    Team = apps.get_model("technical_schedule", "Team")
    StaffMember = apps.get_model("technical_schedule", "StaffMember")

    merged = Team.objects.filter(name=MERGED_NAME).first()
    if merged is None:
        return

    merged.name = "After-Sales"
    merged.display_order = 30
    merged.save(update_fields=["name", "display_order"])

    project_based, _ = Team.objects.get_or_create(
        name="Project Based Team",
        defaults={"display_order": 40},
    )
    StaffMember.objects.filter(team=merged, name="TIRSO").update(team=project_based)


class Migration(migrations.Migration):
    dependencies = [
        ("technical_schedule", "0002_seed_october_2026"),
    ]

    operations = [
        migrations.RunPython(merge_teams, split_teams),
    ]
