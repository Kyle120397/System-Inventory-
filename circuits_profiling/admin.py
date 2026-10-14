from django.contrib import admin
from .models import CorporateCircuit, TransportCircuit


@admin.register(CorporateCircuit)
class CorporateCircuitAdmin(admin.ModelAdmin):
    list_display = ("company_name", "circuit_id", "activation_date", "powermeter_rx", "powermeter_tx", "bandwidth")
    search_fields = ("company_name", "circuit_id")
    list_filter = ("activation_date", "local")


@admin.register(TransportCircuit)
class TransportCircuitAdmin(admin.ModelAdmin):
    list_display = ("company_name", "circuit_id", "activation_date", "powermeter_rx", "powermeter_tx", "bandwidth")
    search_fields = ("company_name", "circuit_id")
    list_filter = ("activation_date", "local")