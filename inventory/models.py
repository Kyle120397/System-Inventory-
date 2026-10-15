from django.db import models
from django.utils import timezone

LOCAL_CHOICES = [
    ("PADECO", "PADECO"),
    ("LUDECO", "LUDECO"),
    ("WeaveTech", "WeaveTech"),
    ("L & S", "L & S"),
    ("Terraserv Inc", "Terraserv Inc"),
    ("SBC", "SBC"),
    ("New World ", "New World"),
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
    quantity = models.IntegerField(default=0)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    date = models.DateField(
        default=timezone.now,
        help_text="Date the item was received",
    )

    description = models.TextField(blank=True)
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
        return self.quantity * self.price

    @property
    def stock_status(self):
        if self.quantity == 0:
            return "out"
        if self.quantity < 10:
            return "low"
        return "ok"