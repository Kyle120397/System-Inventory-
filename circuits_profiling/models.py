import os

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

LOCAL_CHOICES = [
    ("PADECO", "PADECO"),
    ("LUDECO", "LUDECO"),
    ("WeaveTech", "WeaveTech"),
    ("L & S", "L & S"),
    ("Terraserv Inc", "Terraserv Inc"),
    ("SBC", "SBC"),
]

STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
]


class BaseCircuit(models.Model):
    """Abstract base — no table is created for this model."""
    company_name = models.CharField(max_length=200)
    circuit_id = models.CharField(max_length=100, unique=False)
    local = models.CharField(
        max_length=100,
        choices=LOCAL_CHOICES,
        blank=True,
        null=True,
    )
    activation_date = models.DateField()
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default="active",
    )
    location_link = models.URLField(
        max_length=500,
        blank=True,
        null=True,
        help_text="Paste Google Maps link here",
    )
    powermeter_tx = models.CharField(max_length=50, blank=True, null=True)
    powermeter_rx = models.CharField(max_length=50, blank=True, null=True)
    bandwidth = models.CharField(max_length=100, blank=True, null=True)

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.company_name} - {self.circuit_id}"


class CorporateCircuit(BaseCircuit):
    """Separate table: circuits_profiling_corporatecircuit"""
    class Meta:
        verbose_name = "Corporate Circuit"
        verbose_name_plural = "Corporate Circuits"


class TransportCircuit(BaseCircuit):
    """Separate table: circuits_profiling_transportcircuit"""
    class Meta:
        verbose_name = "Transport Circuit"
        verbose_name_plural = "Transport Circuits"


class CircuitAttachment(models.Model):
    """Multiple attachments per circuit, works for both circuit types via a generic FK."""
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")
    file = models.FileField(upload_to="circuit_attachments/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.filename

    @property
    def filename(self):
        return os.path.basename(self.file.name)