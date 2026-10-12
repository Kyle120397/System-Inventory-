from django.conf import settings
from django.db import models


class Team(models.Model):
    name = models.CharField(max_length=100, unique=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self):
        return self.name


class StaffMember(models.Model):
    name = models.CharField(max_length=100)
    team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="members",
    )
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["team__display_order", "display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "name"],
                name="unique_schedule_member_per_team",
            )
        ]

    def __str__(self):
        return f"{self.name} - {self.team.name}"


class ShiftType(models.Model):
    class Category(models.TextChoices):
        WORK = "work", "Working shift"
        REST = "rest", "Rest day"
        LEAVE = "leave", "Leave"
        ABSENT = "absent", "Absent"
        REMOTE = "remote", "Remote"

    code = models.CharField(max_length=20, unique=True)
    label = models.CharField(max_length=40)
    category = models.CharField(
        max_length=10,
        choices=Category.choices,
        default=Category.WORK,
    )
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    background_color = models.CharField(max_length=7, default="#6c757d")
    text_color = models.CharField(max_length=7, default="#ffffff")
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "label"]

    def __str__(self):
        return self.label


class ShiftAssignment(models.Model):
    staff_member = models.ForeignKey(
        StaffMember,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    shift_type = models.ForeignKey(
        ShiftType,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    date = models.DateField()
    notes = models.CharField(max_length=250, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="technical_schedule_updates",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "staff_member__display_order"]
        constraints = [
            models.UniqueConstraint(
                fields=["staff_member", "date"],
                name="unique_schedule_assignment_per_day",
            )
        ]

    def __str__(self):
        return f"{self.staff_member.name} - {self.date} - {self.shift_type.label}"
