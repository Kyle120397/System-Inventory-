from django.contrib import admin
from .models import CircuitAttachment, CorporateCircuit, TransportCircuit


@admin.register(CorporateCircuit)
class CorporateCircuitAdmin(admin.ModelAdmin):
    list_display = ("company_name", "circuit_id", "activation_date", "status",
                    "powermeter_rx", "powermeter_tx", "bandwidth")
    search_fields = ("company_name", "circuit_id")
    list_filter = ("activation_date", "local", "status")


@admin.register(TransportCircuit)
class TransportCircuitAdmin(admin.ModelAdmin):
    list_display = ("company_name", "circuit_id", "activation_date", "status",
                    "powermeter_rx", "powermeter_tx", "bandwidth")
    search_fields = ("company_name", "circuit_id")
    list_filter = ("activation_date", "local", "status")


@admin.register(CircuitAttachment)
class CircuitAttachmentAdmin(admin.ModelAdmin):
    list_display = ("filename", "content_type", "object_id", "uploaded_at")