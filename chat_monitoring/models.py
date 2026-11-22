from django.conf import settings
from django.db import models


class CSProfile(models.Model):
    """Links a login to the CS number used on the floor (for example Erica 218)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cs_profile")
    cs_number = models.PositiveIntegerField(unique=True)
    display_name = models.CharField(max_length=100)

    class Meta:
        ordering = ["display_name", "cs_number"]

    @property
    def label(self):
        return f"{self.display_name} {self.cs_number}"

    def __str__(self):
        return self.label


class Local(models.Model):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ConcernType(models.Model):
    class Group(models.TextChoices):
        NETWORK = "network", "Network related"
        SERVICE = "service", "Service related"
        OTHER = "other", "Other"

    name = models.CharField(max_length=120, unique=True)
    group = models.CharField(max_length=10, choices=Group.choices, default=Group.SERVICE)
    is_outage = models.BooleanField(default=False, help_text="Counted as a network outage on the dashboard.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["group", "name"]

    def __str__(self):
        return self.name


class ChatReport(models.Model):
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="chat_reports"
    )
    agent_label = models.CharField(max_length=100, blank=True, db_index=True)
    local = models.ForeignKey(Local, null=True, blank=True, on_delete=models.PROTECT, related_name="reports")
    concern = models.ForeignKey(ConcernType, null=True, blank=True, on_delete=models.PROTECT, related_name="reports")
    facebook_name = models.CharField(max_length=200, blank=True)
    reported_at = models.DateTimeField()
    time_known = models.BooleanField(default=True, help_text="False when an imported row had no usable time.")
    remarks = models.CharField(max_length=500, blank=True)
    is_imported = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-reported_at", "-id"]
        indexes = [
            models.Index(fields=["reported_at"]),
            models.Index(fields=["local", "reported_at"]),
            models.Index(fields=["concern", "reported_at"]),
        ]

    def __str__(self):
        return f"{self.facebook_name or 'Unnamed'} · {self.reported_at:%Y-%m-%d %H:%M}"
