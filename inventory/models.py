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


# A product is "low" when this many or fewer are left on the shelf.
LOW_STOCK_AT = 5


class Product(models.Model):
    """A stockroom row: one product line such as "MERCUSYS MR30G".

    Its physical items are ``StockUnit`` rows. When ``tracks_units`` is on, the
    quantity is the number of IN STOCK units. Rows created before units existed keep
    their typed quantity until the team finishes the physical count.
    """

    CATEGORY_CHOICES = [
        ("modem", "Modem"),
        ("keyboard", "Keyboard"),
        ("monitor", "Monitor"),
        ("switch", "Switch"),
        ("other", "Other"),
    ]
    # Units of these categories cannot be saved without a serial and a MAC address.
    SERIALIZED_CATEGORIES = {"modem", "switch"}

    name = models.CharField(max_length=200)
    # Started as a SKU (migration 0003). Optional now; the unit serials live on StockUnit.
    serial = models.CharField(
        "Item code", max_length=50, unique=True, null=True, blank=True
    )

    class IdentifierKind(models.TextChoices):
        SERIAL = "serial", "S/N"
        PON = "pon", "PON S/N"
        MAC = "mac", "MAC address"

    # Which code tells this product's units apart: VSOL modems use the PON S/N,
    # Mercusys the MAC, switches and most other items the S/N.
    identifier_kind = models.CharField(
        "Identified by", max_length=10, choices=IdentifierKind.choices, default=IdentifierKind.SERIAL,
    )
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
    tracks_units = models.BooleanField(
        "Quantity from units",
        default=True,
        help_text="On: quantity is the number of In Stock units. Off: the typed quantity "
        "is used until the physical count is finished.",
    )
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
    thumbnail = models.ImageField(
        "Picture", upload_to="inventory_thumbnails/", blank=True, null=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="inventory_products_created", verbose_name="Added by",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Product"
        verbose_name_plural = "Products"

    def __str__(self):
        return f"{self.name} ({self.serial})" if self.serial else self.name

    @property
    def requires_serial(self):
        return self.category in self.SERIALIZED_CATEGORIES

    @property
    def identifier_label(self):
        return self.get_identifier_kind_display()

    @property
    def identifies_by_mac(self):
        return self.identifier_kind == self.IdentifierKind.MAC

    def in_stock_units(self):
        return self.units.filter(status=StockUnit.Status.IN_STOCK).count()

    def refresh_quantity(self):
        """Set quantity from the units; no-op while the physical count is pending."""
        if not self.tracks_units:
            return
        self.quantity = self.in_stock_units()
        self.save(update_fields=["quantity", "updated_at"])

    @property
    def total_value(self):
        if self.price is None:
            return None
        return self.quantity * self.price

    @property
    def stock_status(self):
        if self.quantity == 0:
            return "out"
        if self.quantity <= LOW_STOCK_AT:
            return "low"
        return "ok"


class StockDelivery(models.Model):
    """One "Add stock": units of a product received together, and who stocked them.

    Uses the StockUnit permissions (add_stockunit to stock, view_stockunit to see).
    """

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="deliveries")
    date_received = models.DateField(default=timezone.localdate)
    unit_count = models.PositiveIntegerField(default=0)
    attachment = models.FileField(upload_to="inventory_attachments/", blank=True, null=True)
    remarks = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="inventory_deliveries_created", verbose_name="Stocked by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date_received", "-pk"]
        verbose_name = "Stock delivery"
        verbose_name_plural = "Stock deliveries"

    def __str__(self):
        return f"{self.product.name}: {self.unit_count} on {self.date_received}"


class StockUnit(models.Model):
    """One physical item of a Product, e.g. one MR30G with its own serial and MAC.

    Units are never hard-deleted from the app; use DISPOSED instead. Empty serial and
    MAC values are stored as NULL so the unique constraints ignore them.
    """

    class Status(models.TextChoices):
        IN_STOCK = "in_stock", "IN STOCK"
        RELEASED = "released", "RELEASED"
        PULLED_OUT = "pulled_out", "PULLED OUT"
        FOR_CHECKING = "for_checking", "FOR CHECKING"
        DEFECTIVE = "defective", "DEFECTIVE"
        DISPOSED = "disposed", "DISPOSED"

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="units")
    delivery = models.ForeignKey(
        StockDelivery, on_delete=models.SET_NULL, null=True, blank=True, related_name="units",
    )
    serial_number = models.CharField("Serial #", max_length=100, unique=True, null=True, blank=True)
    mac_address = models.CharField(
        "MAC Address", max_length=17, unique=True, null=True, blank=True,
        help_text="Saved as AA:BB:CC:DD:EE:FF",
    )
    gpon = models.CharField("GPON", max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_STOCK)
    remarks = models.TextField(
        "Remarks / notes", blank=True,
        help_text="Issues found on this unit, e.g. no power or a damaged port",
    )
    date_received = models.DateField(default=timezone.localdate)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="inventory_units_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="inventory_units_updated",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["product__name", "status", "serial_number", "pk"]
        verbose_name = "Stock unit"
        verbose_name_plural = "Stock units"
        indexes = [models.Index(fields=["product", "status"], name="inv_unit_prod_status_idx")]

    def __str__(self):
        return f"{self.product.name} {self.identifier or f'#{self.pk}'}"

    @property
    def identifier(self):
        """The code this unit is known by: the MAC for MAC products, else the S/N or PON S/N."""
        if self.product.identifies_by_mac:
            return self.mac_address or self.serial_number or ""
        return self.serial_number or self.mac_address or ""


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
        # Also used in the 2026 Excel log.
        SERVICE_UPGRADE = "service_upgrade", "SERVICE UPGRADE"
        SPARE_EQUIPMENT = "spare_equipment", "SPARE EQUIPMENT"
        TECHNICAL_USE = "technical_use", "TECHNICAL USE FOR INSTALLATION"

    class Status(models.TextChoices):
        INSTALLED = "installed", "INSTALLED"
        PENDING = "pending", "PENDING"
        RESCHEDULE = "reschedule", "RESCHEDULE"
        MODEM_REPLACEMENT = "modem_replacement", "MODEM REPLACEMENT"
        RETURNED = "returned", "RETURNED"
        # Also used in the 2026 Excel log.
        ACTIVATED = "activated", "ACTIVATED"
        NOT_USED = "not_used", "NOT USED / FOR RETURN"
        NOT_YET_RETURNED = "not_yet_returned", "NOT YET RETURNED"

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
    # The stock unit that went out, and the customer's unit that came back (change
    # modem, replacement, pull-out). The text fields above stay as the snapshot.
    unit = models.ForeignKey(
        "StockUnit", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="releases", verbose_name="Unit released",
    )
    pulled_unit = models.ForeignKey(
        "StockUnit", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="pull_outs", verbose_name="Unit taken from customer",
    )
    returned_on = models.DateField("Returned on", null=True, blank=True)
    technical_in_charge = models.CharField("Released by", max_length=150)
    # Set by import_inventory_workbook ("xlsx:NOV:12"), so a second import skips the row.
    import_ref = models.CharField(max_length=40, blank=True, default="", db_index=True, editable=False)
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
    import_ref = models.CharField(max_length=40, blank=True, default="", db_index=True, editable=False)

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
