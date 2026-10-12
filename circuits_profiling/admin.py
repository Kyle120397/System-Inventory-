from django.contrib import admin
from .models import CorporateCircuit, TransportCircuit


@admin.register(CorporateCircuit)
class CorporateCircuitAdmin(admin.ModelAdmin):
    list_display = ("company_name", "circuit_id", "registration_date", "circuit_length")
    search_fields = ("company_name", "circuit_id")
    list_filter = ("registration_date", "local")


@admin.register(TransportCircuit)
class TransportCircuitAdmin(admin.ModelAdmin):
    list_display = ("company_name", "circuit_id", "registration_date", "circuit_length")
    search_fields = ("company_name", "circuit_id")
    list_filter = ("registration_date", "local")