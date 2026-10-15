import csv
import io
import os
import re
from datetime import datetime
from urllib.parse import unquote, urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.forms.models import model_to_dict
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_POST

from .forms import CircuitTicketForm, CorporateCircuitForm, TransportCircuitForm
from .models import (
    LOCAL_CHOICES,
    STATUS_CHOICES,
    CircuitAttachment,
    CircuitRelatedLink,
    CircuitTicket,
    CircuitTicketAttachment,
    CorporateCircuit,
    TransportCircuit,
)

# Registry: maps a circuit_type string to its model, form and display info
CIRCUIT_REGISTRY = {
    "corporate": {
        "model": CorporateCircuit,
        "form": CorporateCircuitForm,
        "label": "Corporate",
        "icon": "bi-building",
        "template": "circuits_profiling/circuit_form.html",
    },
    "transport": {
        "model": TransportCircuit,
        "form": TransportCircuitForm,
        "label": "Transport",
        "icon": "bi-truck",
        "template": "circuits_profiling/transport_circuit_form.html",
    },
}
DEFAULT_TYPE = "corporate"

ITEMS_PER_PAGE = 10

# CSV import settings
MAX_IMPORT_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_ERRORS_SHOWN = 5
CSV_REQUIRED_COLUMNS = ["Company Name", "Circuit ID", "Activation Date"]
CSV_COLUMN_MAP = {
    "company_name": "Company Name",
    "circuit_id": "Circuit ID",
    "local": "Local",
    "activation_date": "Activation Date",
    "powermeter_tx": "Power meter TX",
    "powermeter_rx": "Power meter RX",
    "bandwidth": "Bandwidth",
    "location_link": "Location Link",
}

# Fields that can be edited inline from the detail page
INLINE_EDITABLE_FIELDS = {
    "company_name",
    "circuit_id",
    "local",
    "activation_date",
    "status",
    "powermeter_rx",
    "powermeter_tx",
    "location_link",
    "bandwidth",
}

# Maximum attachments allowed per circuit
MAX_ATTACHMENTS = 10

# Tickets shown per page on the circuit detail page
TICKETS_PER_PAGE = 10

# Corporate auto-generated circuit IDs
CORPORATE_CIRCUIT_ID_PREFIX = "0221"
CORPORATE_CIRCUIT_ID_MAX_LENGTH = 12

# Patterns used to pull a lat/lng pair out of a Google Maps link
_COORD_PATTERNS = [
    re.compile(r"[?&]query=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)"),
    re.compile(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)"),
    re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)"),
]


# Helpers
def _get_registry_or_404(circuit_type):
    try:
        return CIRCUIT_REGISTRY[circuit_type]
    except KeyError:
        raise Http404("Unknown circuit type.")


def _opposite_circuit_type(circuit_type):
    """Return the circuit type that can be linked to the given type."""
    return "transport" if circuit_type == "corporate" else "corporate"


def _related_links_for_circuit(circuit):
    """Return a list of dicts describing every circuit linked to `circuit`."""
    from .models import CorporateCircuit

    content_type = ContentType.objects.get_for_model(circuit)
    links = CircuitRelatedLink.objects.filter(
        Q(source_content_type=content_type, source_object_id=circuit.pk)
        | Q(target_content_type=content_type, target_object_id=circuit.pk)
    )

    results = []
    for link in links:
        if link.source == circuit:
            other = link.target
        else:
            other = link.source
        if not other:
            continue
        other_type = "corporate" if isinstance(other, CorporateCircuit) else "transport"
        results.append(
            {
                "link_id": link.pk,
                "circuit": other,
                "type": other_type,
                "label": CIRCUIT_REGISTRY[other_type]["label"],
                "url": reverse(
                    "circuits_profiling:circuit_detail",
                    kwargs={"circuit_type": other_type, "pk": other.pk},
                ),
            }
        )
    return results


def _circuit_belongs_to_link(circuit, link):
    """Return True if `circuit` is either end of the related link."""
    content_type = ContentType.objects.get_for_model(circuit)
    return (
        link.source_content_type == content_type
        and link.source_object_id == circuit.pk
    ) or (
        link.target_content_type == content_type
        and link.target_object_id == circuit.pk
    )


def _mainpage_url(circuit_type):
    return f"{reverse('circuits_profiling:mainpage')}?{urlencode({'type': circuit_type})}"


def _ticket_paginator_for_circuit(circuit, page_number):
    """Return a paginated queryset of tickets for a circuit."""
    content_type = ContentType.objects.get_for_model(circuit)
    tickets = CircuitTicket.objects.filter(
        content_type=content_type, object_id=circuit.pk
    ).select_related("created_by", "closed_by")
    paginator = Paginator(tickets, TICKETS_PER_PAGE)
    return paginator.get_page(page_number)


def _ticket_counts_for_circuits(circuits, model):
    """Return a dict mapping circuit pk -> open/closed ticket counts."""
    if not circuits:
        return {}
    content_type = ContentType.objects.get_for_model(model)
    pks = [c.pk for c in circuits]
    counts = CircuitTicket.objects.filter(
        content_type=content_type, object_id__in=pks
    ).values("object_id", "status").annotate(total=Count("id"))
    result = {pk: {"open": 0, "closed": 0} for pk in pks}
    for row in counts:
        status = row["status"]
        pk = row["object_id"]
        if status in result[pk]:
            result[pk][status] = row["total"]
    return result


def _generate_corporate_circuit_id():
    """Return the next incremental corporate circuit ID starting with 0221 (max 12 digits)."""
    prefix = CORPORATE_CIRCUIT_ID_PREFIX
    prefix_len = len(prefix)
    max_total_len = CORPORATE_CIRCUIT_ID_MAX_LENGTH
    suffix_len = max_total_len - prefix_len

    existing = CorporateCircuit.objects.filter(
        circuit_id__startswith=prefix
    ).values_list("circuit_id", flat=True)

    max_suffix = 0
    for cid in existing:
        suffix_str = cid[prefix_len:]
        if suffix_str.isdigit():
            max_suffix = max(max_suffix, int(suffix_str))

    next_suffix = max_suffix + 1
    next_id = f"{prefix}{next_suffix:0{suffix_len}d}"
    if len(next_id) > max_total_len:
        raise RuntimeError("Corporate circuit ID sequence exhausted.")
    return next_id


def _save_ticket_attachments(ticket, request):
    """Save uploaded files and pasted screenshots for a ticket."""
    files = request.FILES.getlist("ticket_attachments")
    for f in files:
        att = CircuitTicketAttachment(ticket=ticket, file=f)
        if f.name.startswith("screenshot_"):
            att.is_screenshot = True
        att.save()


def _require_perm(request, action, model):
    perm = f"{model._meta.app_label}.{action}_{model._meta.model_name}"
    if not request.user.has_perm(perm):
        raise PermissionDenied


def _extract_coords(link):
    if not link:
        return None
    link = unquote(link)
    for pattern in _COORD_PATTERNS:
        match = pattern.search(link)
        if match:
            lat, lng = float(match.group(1)), float(match.group(2))
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return {"lat": lat, "lng": lng}
    return None


def _field_payload(circuit, field):
    url = None
    if field == "activation_date":
        value = circuit.activation_date.isoformat()
        display = date_format(circuit.activation_date, "M d, Y")
    elif field == "local":
        value = circuit.local or ""
        display = circuit.get_local_display() or ""
    elif field == "status":
        value = circuit.status
        display = circuit.get_status_display()
    else:
        value = getattr(circuit, field) or ""
        display = value
    return {"value": value, "display": display, "url": url}


# List page
@login_required
def mainpage(request):
    current_type = request.GET.get("type", DEFAULT_TYPE)
    if current_type not in CIRCUIT_REGISTRY:
        current_type = DEFAULT_TYPE
    registry = CIRCUIT_REGISTRY[current_type]

    query = request.GET.get("search", "").strip()
    selected_local = request.GET.get("local", "").strip()

    circuits = registry["model"].objects.all()

    if query:
        circuits = circuits.filter(
            Q(company_name__icontains=query) | Q(circuit_id__icontains=query)
        )

    if selected_local:
        circuits = circuits.filter(local=selected_local)

    circuits = circuits.order_by("-activation_date", "-pk")

    paginator = Paginator(circuits, ITEMS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    base_query = urlencode(
        {"type": current_type, "search": query, "local": selected_local}
    )

    ticket_counts = _ticket_counts_for_circuits(page_obj.object_list, registry["model"])
    for circuit in page_obj.object_list:
        circuit.ticket_counts = ticket_counts.get(circuit.pk, {"open": 0, "closed": 0})

    return render(
        request,
        "circuits_profiling/mainpage.html",
        {
            "page_obj": page_obj,
            "page_range": page_range,
            "base_query": base_query,
            "search_query": query,
            "selected_local": selected_local,
            "locals": LOCAL_CHOICES,
            "current_type": current_type,
            "ticket_counts": ticket_counts,
            "can_delete": request.user.has_perm(
                f"{registry['model']._meta.app_label}.delete_{registry['model']._meta.model_name}"
            ),
        },
    )


# Create / update (shared implementation)
def _circuit_form_view(request, circuit_type, instance=None):
    registry = _get_registry_or_404(circuit_type)
    FormClass = registry["form"]
    model = registry["model"]
    is_edit = instance is not None
    content_type = ContentType.objects.get_for_model(model)

    if request.method == "POST":
        form = FormClass(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            circuit = form.save()

            # Delete checked existing attachments (edit mode only)
            delete_ids = request.POST.getlist("delete_attachments")
            if delete_ids:
                CircuitAttachment.objects.filter(
                    pk__in=delete_ids,
                    content_type=content_type,
                    object_id=circuit.pk,
                ).delete()

            # Save new uploaded files (create AND edit)
            files = request.FILES.getlist("attachments")
            if files:
                existing = CircuitAttachment.objects.filter(
                    content_type=content_type, object_id=circuit.pk
                ).count()
                allowed = max(0, MAX_ATTACHMENTS - existing)
                for f in files[:allowed]:
                    CircuitAttachment.objects.create(
                        content_type=content_type,
                        object_id=circuit.pk,
                        file=f,
                    )

            # Handle related circuit links (edit mode deletion)
            if is_edit:
                delete_link_ids = request.POST.getlist("delete_related_links")
                if delete_link_ids:
                    CircuitRelatedLink.objects.filter(
                        pk__in=delete_link_ids,
                    ).filter(
                        Q(source_content_type=content_type, source_object_id=circuit.pk)
                        | Q(target_content_type=content_type, target_object_id=circuit.pk)
                    ).delete()

            # Add a new related circuit link if a valid opposite-type target was selected
            target_type_str = request.POST.get("related_target_type", "").strip()
            target_id = request.POST.get("related_target_id", "").strip()
            if target_type_str and target_id:
                opposite_type = _opposite_circuit_type(circuit_type)
                if target_type_str == opposite_type:
                    try:
                        target_model = CIRCUIT_REGISTRY[opposite_type]["model"]
                        target_obj = target_model.objects.get(pk=int(target_id))
                    except (ValueError, target_model.DoesNotExist):
                        messages.warning(
                            request, "The selected related circuit could not be found."
                        )
                    else:
                        target_ct = ContentType.objects.get_for_model(target_model)
                        # Prevent a duplicate link in either direction
                        already_linked = CircuitRelatedLink.objects.filter(
                            (
                                Q(
                                    source_content_type=content_type,
                                    source_object_id=circuit.pk,
                                    target_content_type=target_ct,
                                    target_object_id=target_obj.pk,
                                )
                                | Q(
                                    source_content_type=target_ct,
                                    source_object_id=target_obj.pk,
                                    target_content_type=content_type,
                                    target_object_id=circuit.pk,
                                )
                            )
                        ).exists()
                        if not already_linked:
                            CircuitRelatedLink.objects.create(
                                source_content_type=content_type,
                                source_object_id=circuit.pk,
                                target_content_type=target_ct,
                                target_object_id=target_obj.pk,
                            )

            if is_edit:
                messages.success(request, f"{registry['label']} circuit updated successfully.")
            else:
                messages.success(request, f"{registry['label']} circuit added successfully.")
            return redirect(_mainpage_url(circuit_type))
    else:
        form = FormClass(instance=instance)

    # Existing attachments shown on the edit form
    attachments = []
    related_links = []
    if is_edit:
        attachments = CircuitAttachment.objects.filter(
            content_type=content_type, object_id=instance.pk
        )
        related_links = _related_links_for_circuit(instance)

    title = f"Edit {registry['label']} Circuit" if is_edit else f"Add {registry['label']} Circuit"

    return render(
        request,
        registry["template"],
        {
            "form": form,
            "title": title,
            "circuit_type": circuit_type,
            "label": registry["label"],
            "icon": registry["icon"],
            "attachments": attachments,
            "max_attachments": MAX_ATTACHMENTS,
            "related_links": related_links,
            "opposite_type": _opposite_circuit_type(circuit_type),
            "opposite_label": CIRCUIT_REGISTRY[_opposite_circuit_type(circuit_type)]["label"],
        },
    )


@login_required
def circuit_create(request, circuit_type):
    return _circuit_form_view(request, circuit_type)


@login_required
def circuit_update(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    return _circuit_form_view(request, circuit_type, instance=circuit)


# Detail page
@login_required
def circuit_detail(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
    model = registry["model"]
    circuit = get_object_or_404(model, pk=pk)

    content_type = ContentType.objects.get_for_model(model)
    attachments = CircuitAttachment.objects.filter(
        content_type=content_type,
        object_id=circuit.pk,
    )

    related_links_data = _related_links_for_circuit(circuit)

    ticket_page = request.GET.get("ticket_page")
    ticket_page_obj = _ticket_paginator_for_circuit(circuit, ticket_page)
    ticket_paginator = ticket_page_obj.paginator
    ticket_page_range = ticket_paginator.get_elided_page_range(
        ticket_page_obj.number, on_each_side=1, on_ends=1
    )

    return render(
        request,
        "circuits_profiling/circuit_detail.html",
        {
            "circuit": circuit,
            "circuit_type": circuit_type,
            "label": registry["label"],
            "icon": registry["icon"],
            "locals": LOCAL_CHOICES,
            "status_choices": STATUS_CHOICES,
            "attachments": attachments,
            "related_links": related_links_data,
            "opposite_type": _opposite_circuit_type(circuit_type),
            "opposite_label": CIRCUIT_REGISTRY[_opposite_circuit_type(circuit_type)]["label"],
            "related_search_url": reverse(
                "circuits_profiling:related_circuit_search",
                kwargs={"circuit_type": circuit_type},
            ),
            "ticket_page_obj": ticket_page_obj,
            "ticket_page_range": ticket_page_range,
            "map_data": _extract_coords(circuit.location_link),
            "mainpage_url": _mainpage_url(circuit_type),
            "can_delete": request.user.has_perm(
                f"{model._meta.app_label}.delete_{model._meta.model_name}"
            ),
        },
    )


# Inline edit endpoint
@login_required
@require_POST
def circuit_field_update(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    FormClass = registry["form"]

    field = request.POST.get("field", "")
    if field not in INLINE_EDITABLE_FIELDS or field not in FormClass.base_fields:
        return JsonResponse({"ok": False, "error": "This field cannot be edited."}, status=400)

    data = model_to_dict(circuit, fields=list(FormClass.base_fields))
    data[field] = request.POST.get("value", "").strip()

    form = FormClass(data, instance=circuit)
    if not form.is_valid():
        errors = list(form.errors.get(field, [])) or [
            message for messages_ in form.errors.values() for message in messages_
        ]
        return JsonResponse({"ok": False, "error": " ".join(errors)}, status=400)

    form.save()
    return JsonResponse({"ok": True, **_field_payload(circuit, field)})


# Attachment upload (multiple files at once) — used by detail page
@login_required
@require_POST
def circuit_attachment_upload(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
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


# Attachment delete (single) — used by detail page
@login_required
@require_POST
def circuit_attachment_delete(request, circuit_type, pk, attachment_id):
    registry = _get_registry_or_404(circuit_type)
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


# Related circuit link helpers
@login_required
def related_circuit_search(request, circuit_type):
    """AJAX search for circuits of the opposite type."""
    if circuit_type not in CIRCUIT_REGISTRY:
        raise Http404("Unknown circuit type.")

    opposite_type = _opposite_circuit_type(circuit_type)
    model = CIRCUIT_REGISTRY[opposite_type]["model"]
    label = CIRCUIT_REGISTRY[opposite_type]["label"]

    query = request.GET.get("q", "").strip()
    qs = model.objects.all()
    if query:
        qs = qs.filter(
            Q(company_name__icontains=query) | Q(circuit_id__icontains=query)
        )
    qs = qs.order_by("company_name", "circuit_id")[:20]

    results = [
        {
            "id": obj.pk,
            "circuit_id": obj.circuit_id,
            "company_name": obj.company_name,
            "label": label,
            "type": opposite_type,
        }
        for obj in qs
    ]
    return JsonResponse({"results": results})


@login_required
@require_POST
def circuit_related_link_delete(request, circuit_type, pk, link_id):
    """Remove a related circuit link from the detail page."""
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)

    link = get_object_or_404(CircuitRelatedLink, pk=link_id)
    if not _circuit_belongs_to_link(circuit, link):
        raise PermissionDenied("This related link does not belong to the current circuit.")
    link.delete()
    return JsonResponse({"ok": True})


# Delete
@login_required
def circuit_delete(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
    _require_perm(request, "delete", registry["model"])
    circuit = get_object_or_404(registry["model"], pk=pk)

    if request.method == "POST":
        circuit.delete()
        messages.success(request, f"{registry['label']} circuit deleted successfully.")
        return redirect(_mainpage_url(circuit_type))

    return render(
        request,
        "circuits_profiling/circuit_confirm_delete.html",
        {"circuit": circuit, "circuit_type": circuit_type},
    )


# Ticket helpers
@login_required
def _parse_downtime_datetime(request, prefix):
    """Combine a date + time POST field pair into an aware datetime."""
    date_str = request.POST.get(f"{prefix}_date", "").strip()
    time_str = request.POST.get(f"{prefix}_time", "").strip()
    if not date_str and not time_str:
        return None
    if not date_str:
        raise ValueError(f"{prefix.replace('_', ' ').title()} date is required when a time is provided.")
    if not time_str:
        time_str = "00:00"
    naive = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    return timezone.make_aware(naive, timezone.get_current_timezone())


def _ticket_create_or_update(request, circuit_type, circuit, ticket=None):
    registry = _get_registry_or_404(circuit_type)
    is_edit = ticket is not None

    if request.method == "POST":
        form = CircuitTicketForm(request.POST, instance=ticket)

        downtime_start = None
        downtime_end = None
        try:
            downtime_start = _parse_downtime_datetime(request, "downtime_start")
            downtime_end = _parse_downtime_datetime(request, "downtime_end")
        except ValueError as exc:
            form.add_error(None, str(exc))

        if form.is_valid():
            if downtime_start and downtime_end and downtime_end <= downtime_start:
                form.add_error(None, "Downtime end must be after the downtime start.")

        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.content_object = circuit
            ticket.downtime_start = downtime_start
            ticket.downtime_end = downtime_end
            if not is_edit:
                ticket.created_by = request.user
            ticket.save()

            # Assign ticket number on creation using the primary key
            if not ticket.ticket_number:
                ticket.ticket_number = f"TICK-{ticket.pk:06d}"
                ticket.save(update_fields=["ticket_number"])

            _save_ticket_attachments(ticket, request)

            # Handle close/reopen actions
            action = request.POST.get("ticket_action", "").strip().lower()
            if action == "close" and ticket.status != "closed":
                ticket.status = "closed"
                ticket.closed_by = request.user
                ticket.closed_at = timezone.now()
                ticket.save(update_fields=["status", "closed_by", "closed_at"])
                messages.success(request, f"Ticket {ticket.ticket_number} closed.")
            elif action == "reopen" and ticket.status != "open":
                ticket.status = "open"
                ticket.closed_by = None
                ticket.closed_at = None
                ticket.save(update_fields=["status", "closed_by", "closed_at"])
                messages.success(request, f"Ticket {ticket.ticket_number} re-opened.")
            elif is_edit:
                messages.success(request, f"Ticket {ticket.ticket_number} updated.")
            else:
                messages.success(request, f"Ticket {ticket.ticket_number} created.")

            return redirect(
                reverse(
                    "circuits_profiling:circuit_detail",
                    kwargs={"circuit_type": circuit_type, "pk": circuit.pk},
                )
            )
    else:
        form = CircuitTicketForm(instance=ticket)

    return render(
        request,
        "circuits_profiling/ticket_form.html",
        {
            "form": form,
            "circuit": circuit,
            "circuit_type": circuit_type,
            "label": registry["label"],
            "ticket": ticket,
            "is_edit": is_edit,
        },
    )


@login_required
def circuit_ticket_create(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    return _ticket_create_or_update(request, circuit_type, circuit)


@login_required
def circuit_ticket_update(request, circuit_type, pk, ticket_id):
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    content_type = ContentType.objects.get_for_model(registry["model"])
    ticket = get_object_or_404(
        CircuitTicket,
        pk=ticket_id,
        content_type=content_type,
        object_id=circuit.pk,
    )
    return _ticket_create_or_update(request, circuit_type, circuit, ticket=ticket)


@login_required
@require_POST
def circuit_ticket_attachment_delete(request, circuit_type, pk, ticket_id, attachment_id):
    registry = _get_registry_or_404(circuit_type)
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


@login_required
def corporate_circuit_id_generate(request):
    """AJAX endpoint to return the next auto-generated corporate circuit ID."""
    if request.method == "POST" and request.headers.get("x-requested-with") == "XMLHttpRequest":
        try:
            next_id = _generate_corporate_circuit_id()
            return JsonResponse({"circuit_id": next_id})
        except Exception as exc:
            return JsonResponse({"error": str(exc)}, status=500)
    return JsonResponse({"error": "Invalid request"}, status=400)


@login_required
def ticket_list(request):
    """Standalone ticket list/search page."""
    search = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "").strip()

    corporate_ct = ContentType.objects.get_for_model(CorporateCircuit)
    transport_ct = ContentType.objects.get_for_model(TransportCircuit)

    tickets = CircuitTicket.objects.all().select_related(
        "created_by", "closed_by", "content_type"
    ).prefetch_related("attachments")

    if status_filter in ("open", "closed"):
        tickets = tickets.filter(status=status_filter)

    if search:
        ticket_q = (
            Q(ticket_number__icontains=search)
            | Q(description__icontains=search)
            | Q(remarks__icontains=search)
        )

        corporate_ids = CorporateCircuit.objects.filter(
            Q(company_name__icontains=search) | Q(circuit_id__icontains=search)
        ).values_list("pk", flat=True)
        transport_ids = TransportCircuit.objects.filter(
            Q(company_name__icontains=search) | Q(circuit_id__icontains=search)
        ).values_list("pk", flat=True)

        circuit_q = Q()
        if corporate_ids:
            circuit_q |= Q(content_type=corporate_ct, object_id__in=corporate_ids)
        if transport_ids:
            circuit_q |= Q(content_type=transport_ct, object_id__in=transport_ids)

        tickets = tickets.filter(ticket_q | circuit_q)

    tickets = tickets.order_by("-created_at")

    paginator = Paginator(tickets, ITEMS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    base_query = urlencode({"search": search, "status": status_filter})
    if base_query:
        base_query += "&"

    return render(
        request,
        "circuits_profiling/ticket_list.html",
        {
            "page_obj": page_obj,
            "page_range": page_range,
            "search_query": search,
            "selected_status": status_filter,
            "base_query": base_query,
            "current_type": "tickets",
        },
    )


# CSV import
@login_required
@require_POST
def circuit_import(request):
    circuit_type = request.POST.get("circuit_type", DEFAULT_TYPE)
    if circuit_type not in CIRCUIT_REGISTRY:
        circuit_type = DEFAULT_TYPE
    registry = CIRCUIT_REGISTRY[circuit_type]
    FormClass = registry["form"]
    redirect_url = _mainpage_url(circuit_type)

    _require_perm(request, "add", registry["model"])

    csv_file = request.FILES.get("csv_file")
    if not csv_file:
        messages.error(request, "No file was uploaded.")
        return redirect(redirect_url)

    if not csv_file.name.lower().endswith(".csv"):
        messages.error(request, "This is not a CSV file.")
        return redirect(redirect_url)

    if csv_file.size > MAX_IMPORT_BYTES:
        messages.error(
            request,
            f"File is too large. Maximum size is {MAX_IMPORT_BYTES // (1024 * 1024)} MB.",
        )
        return redirect(redirect_url)

    try:
        text = csv_file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        messages.error(request, "Could not read the file. Please save it as CSV (UTF-8).")
        return redirect(redirect_url)

    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip() for h in (reader.fieldnames or [])]
    missing = [col for col in CSV_REQUIRED_COLUMNS if col not in headers]
    if missing:
        messages.error(request, f"Missing required column(s): {', '.join(missing)}.")
        return redirect(redirect_url)

    valid_forms = []
    errors = []

    for line_no, row in enumerate(reader, start=2):
        clean = {
            key.strip(): (value or "").strip()
            for key, value in row.items()
            if key is not None
        }
        if not any(clean.values()):
            continue

        data = {field: clean.get(column, "") for field, column in CSV_COLUMN_MAP.items()}

        form = FormClass(data)
        if form.is_valid():
            valid_forms.append(form)
        else:
            details = "; ".join(
                f"{field}: {' '.join(errs)}" for field, errs in form.errors.items()
            )
            errors.append(f"Row {line_no}: {details}")

    if errors:
        shown = " | ".join(errors[:MAX_ERRORS_SHOWN])
        extra = len(errors) - MAX_ERRORS_SHOWN
        suffix = f" ...and {extra} more." if extra > 0 else ""
        messages.error(
            request,
            f"Import cancelled, nothing was saved. {len(errors)} problem(s) found. {shown}{suffix}",
        )
        return redirect(redirect_url)

    if not valid_forms:
        messages.warning(request, "The file contained no rows to import.")
        return redirect(redirect_url)

    try:
        with transaction.atomic():
            for form in valid_forms:
                form.save()
    except IntegrityError:
        messages.error(
            request,
            "Import cancelled, nothing was saved. A Circuit ID was added by someone else during import. Please try again.",
        )
        return redirect(redirect_url)

    messages.success(
        request, f"{len(valid_forms)} {registry['label']} circuit(s) imported successfully."
    )
    return redirect(redirect_url)