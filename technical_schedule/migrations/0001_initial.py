import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ShiftType",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=20, unique=True)),
                ("label", models.CharField(max_length=40)),
                ("category", models.CharField(choices=[("work", "Working shift"), ("rest", "Rest day"), ("leave", "Leave"), ("absent", "Absent"), ("remote", "Remote")], default="work", max_length=10)),
                ("start_time", models.TimeField(blank=True, null=True)),
                ("end_time", models.TimeField(blank=True, null=True)),
                ("background_color", models.CharField(default="#6c757d", max_length=7)),
                ("text_color", models.CharField(default="#ffffff", max_length=7)),
                ("display_order", models.PositiveSmallIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"ordering": ["display_order", "label"]},
        ),
        migrations.CreateModel(
            name="Team",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True)),
                ("display_order", models.PositiveSmallIntegerField(default=0)),
            ],
            options={"ordering": ["display_order", "name"]},
        ),
        migrations.CreateModel(
            name="StaffMember",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100)),
                ("display_order", models.PositiveSmallIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
                ("team", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="members", to="technical_schedule.team")),
            ],
            options={"ordering": ["team__display_order", "display_order", "name"]},
        ),
        migrations.CreateModel(
            name="ShiftAssignment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField()),
                ("notes", models.CharField(blank=True, max_length=250)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("shift_type", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="technical_schedule.shifttype")),
                ("staff_member", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assignments", to="technical_schedule.staffmember")),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="technical_schedule_updates", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["date", "staff_member__display_order"]},
        ),
        migrations.AddConstraint(
            model_name="staffmember",
            constraint=models.UniqueConstraint(fields=("team", "name"), name="unique_schedule_member_per_team"),
        ),
        migrations.AddConstraint(
            model_name="shiftassignment",
            constraint=models.UniqueConstraint(fields=("staff_member", "date"), name="unique_schedule_assignment_per_day"),
        ),
    ]
