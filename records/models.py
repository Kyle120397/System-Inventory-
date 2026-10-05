from django.conf import settings
from django.db import models


class Local(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Client(models.Model):
    account_number = models.CharField(max_length=50, unique=True)
    client_name = models.CharField(max_length=200)
    local = models.ForeignKey(
        Local,
        on_delete=models.PROTECT,
        related_name="clients"
    )

    def __str__(self):
        return f"{self.account_number} - {self.client_name}"


class ActivationRecord(models.Model):

    class Status(models.TextChoices):
        ACTIVATED = "activated", "Activated"
        PROCESSING = "processing", "Processing"

    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="activations"
    )

    activation_date = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROCESSING
    )

    remarks = models.TextField(blank=True)

    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.client} - {self.get_status_display()}"

class ReconnectionRecord(models.Model):

    class Status(models.TextChoices):
        RECONNECTED = "reconnected", "Reconnected"
        PROCESSING = "processing", "Processing"

    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="reconnections"
    )

    reconnection_date = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROCESSING
    )

    remarks = models.TextField(blank=True)

    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.client} - {self.get_status_display()}"

class RequestRecord(models.Model):

    class RequestType(models.TextChoices):
        ACTIVATION = "activation", "Activation"
        REACTIVATION = "reactivation", "Reactivation"
        RECONNECTION = "reconnection", "Reconnection"
        UPGRADE = "upgrade", "Upgrade"
        DOWNGRADE = "downgrade", "Downgrade"
        DISCONNECTION = "disconnection", "Disconnection"

    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"

    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="requests"
    )

    # Historical identity snapshot. These values belong to this request and
    # must not change if the shared Client record is edited later.
    account_number = models.CharField(max_length=50)
    client_name = models.CharField(max_length=200)

    request_type = models.CharField(
        max_length=20,
        choices=RequestType.choices
    )

    request_date = models.DateField()

    local = models.ForeignKey(
        Local,
        on_delete=models.PROTECT,
        related_name="requests"
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROCESSING
    )

    remarks = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_requests"
    )

    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_requests"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.account_number} - {self.client_name} - "
            f"{self.get_request_type_display()} - "
            f"{self.get_status_display()}"
        )

class UserPreference(models.Model):

    class Theme(models.TextChoices):
        STANDARD_LIGHT = "standard-light", "Standard Light"
        MODERN_LIGHT = "modern-light", "Modern Light"
        DARK = "dark", "Dark"
        CYBER = "cyber", "Cyber"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="activation_records_preference"
    )

    theme = models.CharField(
        max_length=20,
        choices=Theme.choices,
        default=Theme.STANDARD_LIGHT
    )

    def __str__(self):
        return f"{self.user} - {self.get_theme_display()}"
