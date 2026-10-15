from django.contrib import admin
from .models import (
    CircuitAttachment,
    CircuitRelatedLink,
    CircuitTicket,
    CircuitTicketAttachment,
    CorporateCircuit,
    TransportCircuit,
)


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


@admin.register(CircuitRelatedLink)
class CircuitRelatedLinkAdmin(admin.ModelAdmin):
    list_display = ("source", "target", "created_at")
    list_select_related = ("source_content_type", "target_content_type")


@admin.register(CircuitTicket)
class CircuitTicketAdmin(admin.ModelAdmin):
    list_display = (
        "ticket_number",
        "content_object",
        "status",
        "created_by",
        "created_at",
        "closed_by",
        "closed_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("ticket_number", "description", "remarks")


@admin.register(CircuitTicketAttachment)
class CircuitTicketAttachmentAdmin(admin.ModelAdmin):
    list_display = ("filename", "ticket", "is_screenshot", "uploaded_at")

