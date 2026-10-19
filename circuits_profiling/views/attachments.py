"""Circuit attachments views and helpers."""

from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from core.permissions import require_model_permission
from ..models import CircuitAttachment, CircuitTicket, CircuitTicketAttachment
from .shared import _get_registry_or_404, MAX_ATTACHMENTS


def _save_ticket_attachments(ticket, request):
    """Save uploaded files and pasted screenshots for a ticket."""
    files = request.FILES.getlist("ticket_attachments")
    if files:
        require_model_permission(request, "add", CircuitTicketAttachment)
    for f in files:
        att = CircuitTicketAttachment(ticket=ticket, file=f)
        if f.name.startswith("screenshot_"):
            att.is_screenshot = True
        att.save()


@login_required
@require_POST
def circuit_attachment_upload(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type, request.user)
    require_model_permission(request, "change", registry["model"])
    require_model_permission(request, "add", CircuitAttachment)
    circuit = get_object_or_404(registry["model"], pk=pk)
    content_type = ContentType.objects.get_for_model(registry["model"])

    files = request.FILES.getlist("attachments")
    if not files:
        return JsonResponse({"ok": False, "error": "No files selected."}, status=400)

    existing = CircuitAttachment.objects.filter(
        content_type=content_type, object_id=circuit.pk
    ).count()
    if existing + len(files) > MAX_ATTACHMENTS:
        return JsonResponse(
            {
                "ok": False,
                "error": (
                    f"Maximum {MAX_ATTACHMENTS} attachments allowed "
                    f"({existing} already uploaded)."
                ),
            },
            status=400,
        )

    created = []
    for f in files:
        att = CircuitAttachment.objects.create(
            content_type=content_type,
            object_id=circuit.pk,
            file=f,
        )
        created.append({"id": att.pk, "name": att.filename, "url": att.file.url})
    return JsonResponse({"ok": True, "attachments": created})


@login_required
@require_POST
def circuit_attachment_delete(request, circuit_type, pk, attachment_id):
    registry = _get_registry_or_404(circuit_type, request.user)
    require_model_permission(request, "change", registry["model"])
    require_model_permission(request, "delete", CircuitAttachment)
    circuit = get_object_or_404(registry["model"], pk=pk)
    content_type = ContentType.objects.get_for_model(registry["model"])

    att = get_object_or_404(
        CircuitAttachment,
        pk=attachment_id,
        content_type=content_type,
        object_id=circuit.pk,
    )
    att.file.delete(save=False)
    att.delete()
    return JsonResponse({"ok": True})


@login_required
@require_POST
def circuit_ticket_attachment_delete(
    request, circuit_type, pk, ticket_id, attachment_id
):
    registry = _get_registry_or_404(circuit_type, request.user)
    require_model_permission(request, "change", CircuitTicket)
    require_model_permission(request, "delete", CircuitTicketAttachment)
    circuit = get_object_or_404(registry["model"], pk=pk)
    content_type = ContentType.objects.get_for_model(registry["model"])
    ticket = get_object_or_404(
        CircuitTicket,
        pk=ticket_id,
        content_type=content_type,
        object_id=circuit.pk,
    )
    att = get_object_or_404(CircuitTicketAttachment, pk=attachment_id, ticket=ticket)
    att.file.delete(save=False)
    att.delete()
    return JsonResponse({"ok": True})
