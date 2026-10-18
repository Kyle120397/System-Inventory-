import os

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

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
    remarks = models.TextField(
        blank=True,
        null=True,
        help_text="Additional notes or remarks about this circuit.",
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.company_name} - {self.circuit_id}"

    def get_related_links(self):
        """Return all CircuitRelatedLink objects connected to this circuit."""
        ct = ContentType.objects.get_for_model(self)
        return CircuitRelatedLink.objects.filter(
            Q(source_content_type=ct, source_object_id=self.pk)
            | Q(target_content_type=ct, target_object_id=self.pk)
        )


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


class CircuitRelatedLink(models.Model):
    """
    Directed relationship between circuits.
    A Corporate circuit can only relate to a Transport circuit, and vice-versa.
    """
    source_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="+",
    )
    source_object_id = models.PositiveIntegerField()
    source = GenericForeignKey("source_content_type", "source_object_id")

    target_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="+",
    )
    target_object_id = models.PositiveIntegerField()
    target = GenericForeignKey("target_content_type", "target_object_id")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Circuit Related Link"
        verbose_name_plural = "Circuit Related Links"
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "source_content_type",
                    "source_object_id",
                    "target_content_type",
                    "target_object_id",
                ],
                name="unique_circuit_related_link",
            )
        ]

    def __str__(self):
        return f"{self.source} → {self.target}"

    def clean(self):
        corporate_ct = ContentType.objects.get_for_model(CorporateCircuit)
        transport_ct = ContentType.objects.get_for_model(TransportCircuit)
        valid_cts = {corporate_ct, transport_ct}

        if (
            self.source_content_type not in valid_cts
            or self.target_content_type not in valid_cts
        ):
            raise ValidationError("Source and target must be circuit types.")

        if self.source_content_type == self.target_content_type:
            raise ValidationError(
                "A circuit cannot be related to a circuit of the same type."
            )


from django.db.models.signals import pre_delete
from django.dispatch import receiver


@receiver(pre_delete, sender=CorporateCircuit)
@receiver(pre_delete, sender=TransportCircuit)
def delete_circuit_related_links(sender, instance, **kwargs):
    """Clean up related links when either end of the relationship is deleted."""
    ct = ContentType.objects.get_for_model(instance)
    CircuitRelatedLink.objects.filter(
        Q(source_content_type=ct, source_object_id=instance.pk)
        | Q(target_content_type=ct, target_object_id=instance.pk)
    ).delete()


TICKET_STATUS_CHOICES = [
    ("open", "Open"),
    ("closed", "Closed"),
]


class CircuitTicket(models.Model):
    """Service/support ticket attached to a corporate or transport circuit."""
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")

    ticket_number = models.CharField(max_length=20, unique=True, db_index=True)
    description = models.TextField()
    remarks = models.TextField(blank=True)

    downtime_start = models.DateTimeField(blank=True, null=True)
    downtime_end = models.DateTimeField(blank=True, null=True)

    status = models.CharField(
        max_length=10,
        choices=TICKET_STATUS_CHOICES,
        default="open",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(blank=True, null=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_tickets",
    )
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="closed_tickets",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Circuit Ticket"
        verbose_name_plural = "Circuit Tickets"

    def __str__(self):
        return f"{self.ticket_number} — {self.content_object}"

    def clean(self):
        if self.downtime_start and self.downtime_end and self.downtime_end <= self.downtime_start:
            raise ValidationError("Downtime end time must be after the start time.")


class CircuitTicketAttachment(models.Model):
    """Attachment or pasted screenshot for a circuit ticket."""
    ticket = models.ForeignKey(
        CircuitTicket,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to="ticket_attachments/%Y/%m/")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_screenshot = models.BooleanField(default=False)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.filename

    @property
    def filename(self):
        return os.path.basename(self.file.name)

