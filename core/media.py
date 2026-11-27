"""Resolve uploaded-file access from the owning module, including direct URLs."""

from django.core.exceptions import PermissionDenied

from .modules import can_access_module


def require_media_access(user, path):
    from circuits_profiling.models import (
        CircuitAttachment, CircuitTicketAttachment, CorporateCircuit, TransportCircuit,
    )
    from django.db.models import Q

    from inventory.models import Product, StockDelivery
    from it_ticketing.models import TicketAttachment

    allowed_parents = {CorporateCircuit, TransportCircuit}
    owners = set()
    for attachment in CircuitAttachment.objects.filter(file=path).select_related("content_type"):
        model = attachment.content_type.model_class()
        if model in allowed_parents and model.objects.filter(pk=attachment.object_id).exists():
            owners.add(("circuits", model))
    for attachment in CircuitTicketAttachment.objects.filter(file=path).select_related("ticket__content_type"):
        ticket = attachment.ticket
        model = ticket.content_type.model_class()
        if model in allowed_parents and model.objects.filter(pk=ticket.object_id).exists():
            owners.add(("circuits", model))
    # Inventory: product attachments and pictures, and Add stock attachments.
    if (
        Product.objects.filter(Q(attachment=path) | Q(thumbnail=path)).exists()
        or StockDelivery.objects.filter(attachment=path).exists()
    ):
        owners.add(("inventory", None))
    if TicketAttachment.objects.filter(file=path).exists():
        owners.add(("ticketing", None))
    if owners:
        if any(can_access_module(user, key) and (model is None or user.has_perm(f"circuits_profiling.view_{model._meta.model_name}")) for key, model in owners):
            return
        raise PermissionDenied("Your account cannot access uploads from this module.")
    if not user.is_superuser:
        raise PermissionDenied("This upload has no accessible module owner.")
