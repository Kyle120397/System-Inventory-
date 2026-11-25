from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


LOCAL_CHOICES = [
    ("PADECO", "PADECO"),
    ("LUDECO", "LUDECO"),
    ("WeaveTech", "WeaveTech"),
    ("L & S", "L & S"),
    ("Terraserv Inc", "Terraserv Inc"),
    ("SBC", "SBC"),
    ("New World", "New World"),
]


class Product(models.Model):
    CATEGORY_CHOICES = [
        ("modem", "Modem"),
        ("keyboard", "Keyboard"),
        ("monitor", "Monitor"),
        ("switch", "Switch"),
        ("other", "Other"),
    ]

    name = models.CharField(max_length=200)
    serial = models.CharField(max_length=50, unique=True)
    category = models.CharField(
        max_length=50, choices=CATEGORY_CHOICES, default="other"
    )
    local = models.CharField(
        max_length=100,
        choices=LOCAL_CHOICES,
        blank=True,
        null=True,
        help_text="Assigned branch / local",
    )
    quantity = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    # Optional until the team records prices for every item.
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    date = models.DateField(
        default=timezone.now,
        help_text="Date the item was received",
    )
    description = models.TextField(blank=True)
    attachment = models.FileField(
        upload_to="inventory_attachments/", blank=True, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Product"
        verbose_name_plural = "Products"

    def __str__(self):
        return f"{self.name} ({self.serial})"

    @property
    def total_value(self):
        if self.price is None:
            return None
        return self.quantity * self.price

    @property
    def stock_status(self):
        if self.quantity == 0:
            return "out"
        if self.quantity < 10:
            return "low"
        return "ok"


class EquipmentRelease(models.Model):
    """Independent daily stockroom release log.

    The equipment name is stored as a text snapshot selected from Product names.
    It intentionally does not change Product quantity yet. ``legacy_product`` only
    preserves the relation created by the first test build for existing rows.
    New records do not use it.
    """

    class Activity(models.TextChoices):
        INSTALLATION = "installation", "INSTALLATION"
        TROUBLESHOOT_CHANGE_MODEM = (
            "troubleshoot_change_modem",
            "TROUBLESHOOT (CHANGE MODEM)",
        )
        REPLACEMENT = "replacement", "REPLACEMENT"
        PULL_OUT = "pull_out", "PULL-OUT"
        PROJECT = "project", "PROJECT"
        EXTRA_ROUTER = "extra_router", "EXTRA ROUTER"
        TROUBLESHOOT_EXTRA = "troubleshoot_extra", "TROUBLESHOOT/EXTRA"
        ACTIVATION = "activation", "ACTIVATION"

    class Status(models.TextChoices):
        INSTALLED = "installed", "INSTALLED"
        PENDING = "pending", "PENDING"
        RESCHEDULE = "reschedule", "RESCHEDULE"
        MODEM_REPLACEMENT = "modem_replacement", "MODEM REPLACEMENT"
        RETURNED = "returned", "RETURNED"

    release_date = models.DateField(default=timezone.localdate)
    activity = models.CharField(max_length=40, choices=Activity.choices)
    equipment = models.CharField(max_length=200)
    # Kept only so rows created with the first test build retain their old link.
    # New release records are intentionally independent from Product stock.
    legacy_product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="legacy_equipment_releases",
    )
    gpon = models.CharField("GPON", max_length=100, blank=True)
    serial_number = models.CharField("Serial #", max_length=100, blank=True)
    mac_address = models.CharField("MAC Address", max_length=100, blank=True)
    remarks = models.CharField(
        "Remarks / Location",
        max_length=255,
        blank=True,
        help_text="Location or Building",
    )
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        blank=True,
        default="",
    )
    technical_in_charge = models.CharField(max_length=150)
    endorsed_to = models.CharField(
        "Endorsed To",
        max_length=150,
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_releases_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_releases_updated",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-release_date", "-created_at"]
        indexes = [
            models.Index(fields=["release_date"], name="inv_rel_date_idx"),
            models.Index(fields=["activity"], name="inv_rel_act_idx"),
            models.Index(fields=["status"], name="inv_rel_status_idx"),
        ]

    def __str__(self):
        return f"{self.release_date} - {self.get_activity_display()} - {self.equipment}"


class CollectionRecord(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "PENDING"
        RECEIVED = "received", "RECEIVED"
        NOT_YET_REMITTED = "not_yet_remitted", "NOT YET REMITTED"
        REMITTED = "remitted", "REMITTED"
        NO_COLLECTION = "no_collection", "NO COLLECTION"

    collection_date = models.DateField(default=timezone.localdate)
    cash_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    online_payment = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    prepared_by = models.CharField("Prep by F.E.", max_length=150)
    approved_by = models.CharField("Approver", max_length=150, blank=True)
    date_received = models.DateField(null=True, blank=True)
    date_remitted = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    remarks = models.CharField(max_length=255, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_collections_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_collections_updated",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-collection_date", "-created_at"]
        indexes = [
            models.Index(
                fields=["collection_date", "status"],
                name="inv_coll_date_stat_idx",
            )
        ]

    def __str__(self):
        return f"{self.collection_date} - {self.get_status_display()}"

    @property
    def total_amount(self):
        return (self.cash_amount or Decimal("0.00")) + (
            self.online_payment or Decimal("0.00")
        )
