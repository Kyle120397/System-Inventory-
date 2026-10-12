from django.db import models

LOCAL_CHOICES = [
    ("PADECO", "PADECO"),
    ("LUDECO", "LUDECO"),
    ("WeaveTech", "WeaveTech"),
    ("L & S", "L & S"),
    ("Terraserv Inc", "Terraserv Inc"),
    ("SBC", "SBC"),
]

class CircuitProfile(models.Model):

    CIRCUIT_TYPE_CHOICES = [
        ("corporate", "Corporate Circuit"),
        ("transport", "Transport Circuit"),
    ]
    
    circuit_type = models.CharField(
        max_length=20,
        choices=CIRCUIT_TYPE_CHOICES,
        default="corporate",
    )

    company_name = models.CharField(max_length=200)
    circuit_id = models.CharField(max_length=100, unique=True)
    local = models.CharField(
        max_length=100,
        choices=LOCAL_CHOICES,
        blank=True,
        null=True,
    )
    registration_date = models.DateField()
    attachment = models.FileField(
        upload_to="circuit_attachments/",
        blank=True,
        null=True,
    )
    location_link = models.URLField(
        max_length=500,
        blank=True,
        null=True,
        help_text="Paste Google Maps link here",
    )
    circuit_length = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="e.g., 10 km, 500 m",
    )

    def __str__(self):
        return f"{self.company_name} - {self.circuit_id}"