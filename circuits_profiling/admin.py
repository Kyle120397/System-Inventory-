from django.contrib import admin
from .models import CircuitProfile


@admin.register(CircuitProfile)
class CircuitProfileAdmin(admin.ModelAdmin):
    list_display = ("company_name", "circuit_id", "registration_date", "circuit_length")
    search_fields = ("company_name", "circuit_id")
    list_filter = ("registration_date",)