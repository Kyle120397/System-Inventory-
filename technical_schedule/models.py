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


def format_clock(value):
    """7:00 -> "7am", 18:30 -> "6:30pm" (the style the shift labels use)."""
    hour = value.hour % 12 or 12
    suffix = "am" if value.hour < 12 else "pm"
    return f"{hour}{suffix}" if value.minute == 0 else f"{hour}:{value.minute:02d}{suffix}"


class ShiftType(models.Model):
    # A day can use "Custom" with its own start and end time (ShiftAssignment.custom_*).
    CUSTOM_CODE = "CUSTOM"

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

    @property
    def is_custom(self):
        return self.code == self.CUSTOM_CODE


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
    # Only for the "Custom" shift: the times typed for this day.
    custom_start = models.TimeField(null=True, blank=True)
    custom_end = models.TimeField(null=True, blank=True)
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
        return f"{self.staff_member.name} - {self.date} - {self.label}"

    @property
    def is_custom(self):
        return self.shift_type.is_custom and self.custom_start is not None and self.custom_end is not None

    @property
    def label(self):
        """What the schedule shows for the day, e.g. "7am-4pm" or a custom "6:30am-3:30pm"."""
        if self.is_custom:
            return f"{format_clock(self.custom_start)}-{format_clock(self.custom_end)}"
        return self.shift_type.label

    @property
    def custom_value(self):
        """Form value for a custom day: "custom:06:30-15:30"."""
        if not self.is_custom:
            return ""
        return f"custom:{self.custom_start:%H:%M}-{self.custom_end:%H:%M}"
