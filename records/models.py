from django.db import models

# Create your models here.
from django.db import models
from django.conf import settings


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