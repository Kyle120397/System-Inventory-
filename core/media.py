"""Resolve uploaded-file access from the owning module, including direct URLs."""

from django.core.exceptions import PermissionDenied

from .modules import can_access_module


def require_media_access(user, path):
    from circuits_profiling.models import (
        CircuitAttachment, CircuitTicketAttachment, CorporateCircuit, TransportCircuit,
    )
    from inventory.models import Product

    allowed_parents = {CorporateCircuit, TransportCircuit}
    owners = set()
    for attachment in CircuitAttachment.objects.filter(file=path).select_related("content_type"):
        model = attachment.content_type.model_class()
        if model in allowed_parents and model.objects.filter(pk=attachment.object_id).exists():
            owners.add("circuits")
    for attachment in CircuitTicketAttachment.objects.filter(file=path).select_related("ticket__content_type"):
        ticket = attachment.ticket
        model = ticket.content_type.model_class()
        if model in allowed_parents and model.objects.filter(pk=ticket.object_id).exists():
            owners.add("circuits")
    if Product.objects.filter(attachment=path).exists():
        owners.add("inventory")
    if owners:
        if any(can_access_module(user, key) for key in owners):
            return
        raise PermissionDenied("Your account cannot access uploads from this module.")
    # Unassigned/orphaned uploads have no module permission to authorize them.
    # Administrators can recover old uploads; ordinary accounts cannot guess them.
    if not user.is_superuser:
        raise PermissionDenied("This upload has no accessible module owner.")
