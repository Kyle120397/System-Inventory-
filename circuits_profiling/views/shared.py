"""Circuit shared views and helpers."""

import re
from uuid import uuid4
from urllib.parse import unquote, urlencode
from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.db import transaction
from django.http import Http404
from django.core.exceptions import PermissionDenied
from core.modules import permitted_circuit_types
from django.urls import reverse
from django.utils.formats import date_format
from ..forms import CorporateCircuitForm, TransportCircuitForm
from ..models import (
    CircuitRelatedLink,
    CircuitTicket,
    CorporateCircuit,
    TransportCircuit,
)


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
        "template": "circuits_profiling/circuit_form.html",
    },
}

DEFAULT_TYPE = "corporate"

ITEMS_PER_PAGE = 10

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
    "remarks": "Remarks",
}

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
    "remarks",
}

MAX_ATTACHMENTS = 100

TICKETS_PER_PAGE = 10

CORPORATE_CIRCUIT_ID_PREFIX = "0221"

CORPORATE_CIRCUIT_ID_MAX_LENGTH = 12

_COORD_PATTERNS = [
    re.compile(r"[?&]query=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)"),
    re.compile(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)"),
    re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)"),
]


def _get_registry_or_404(circuit_type, user=None):
    try:
        registry = CIRCUIT_REGISTRY[circuit_type]
    except KeyError:
        raise Http404("Unknown circuit type.")
    if user is not None and circuit_type not in permitted_circuit_types(user):
        raise PermissionDenied("Your account cannot view this circuit type.")
    return registry


def _opposite_circuit_type(circuit_type):
    """Return the circuit type that can be linked to the given type."""
    return "transport" if circuit_type == "corporate" else "corporate"


def _related_links_for_circuit(circuit, user=None):
    """Return a list of dicts describing every circuit linked to `circuit`."""
    content_type = ContentType.objects.get_for_model(circuit)
    corporate_ct = ContentType.objects.get_for_model(CorporateCircuit)
    transport_ct = ContentType.objects.get_for_model(TransportCircuit)

    links = list(
        CircuitRelatedLink.objects.filter(
            Q(source_content_type=content_type, source_object_id=circuit.pk)
            | Q(target_content_type=content_type, target_object_id=circuit.pk)
        )
    )
    if not links:
        return []

    other_ids = {corporate_ct: set(), transport_ct: set()}
    for link in links:
        if (link.source_content_type_id == content_type.pk
                and link.source_object_id == circuit.pk):
            other_ct_id, other_obj_id = link.target_content_type_id, link.target_object_id
        else:
            other_ct_id, other_obj_id = link.source_content_type_id, link.source_object_id
        if other_ct_id in (corporate_ct.pk, transport_ct.pk):
            other_ids[ContentType.objects.get_for_id(other_ct_id)].add(other_obj_id)

    fetched = {}
    if other_ids[corporate_ct]:
        for obj in CorporateCircuit.objects.filter(pk__in=other_ids[corporate_ct]):
            fetched[(corporate_ct.pk, obj.pk)] = obj
    if other_ids[transport_ct]:
        for obj in TransportCircuit.objects.filter(pk__in=other_ids[transport_ct]):
            fetched[(transport_ct.pk, obj.pk)] = obj

    results = []
    for link in links:
        if (link.source_content_type_id == content_type.pk
                and link.source_object_id == circuit.pk):
            other_key = (link.target_content_type_id, link.target_object_id)
        else:
            other_key = (link.source_content_type_id, link.source_object_id)

        other = fetched.get(other_key)
        if not other:
            continue
        other_type = "corporate" if isinstance(other, CorporateCircuit) else "transport"
        if user is not None and other_type not in permitted_circuit_types(user):
            continue
        results.append({
            "link_id": link.pk,
            "circuit": other,
            "type": other_type,
            "label": CIRCUIT_REGISTRY[other_type]["label"],
            "url": reverse(
                "circuits_profiling:circuit_detail",
                kwargs={"circuit_type": other_type, "pk": other.pk},
            ),
        })
    return results


def _circuit_belongs_to_link(circuit, link):
    """Return True if `circuit` is either end of the related link."""
    content_type = ContentType.objects.get_for_model(circuit)
    return (
        link.source_content_type == content_type and link.source_object_id == circuit.pk
    ) or (
        link.target_content_type == content_type and link.target_object_id == circuit.pk
    )


def _mainpage_url(circuit_type):
    return (
        f"{reverse('circuits_profiling:mainpage')}?{urlencode({'type': circuit_type})}"
    )

def _ticket_paginator_for_circuit(circuit, page_number):
    content_type = ContentType.objects.get_for_model(circuit)
    tickets = (
        CircuitTicket.objects.filter(
            content_type=content_type, object_id=circuit.pk
        )
        .select_related("created_by", "closed_by")
        .prefetch_related("attachments")         
    )
    paginator = Paginator(tickets, TICKETS_PER_PAGE)
    return paginator.get_page(page_number)


@transaction.atomic
def _save_numbered_ticket(ticket):
    """Never insert a shared empty value into the unique ticket-number column."""
    creating = ticket.pk is None
    assign_number = creating or not ticket.ticket_number
    if creating and not ticket.ticket_number:
        ticket.ticket_number = uuid4().hex[:20]
    ticket.save()
    if assign_number:
        ticket.ticket_number = f"TICK-{ticket.pk:06d}"
        ticket.save(update_fields=["ticket_number"])
    return ticket


def _ticket_counts_for_circuits(circuits, model):
    """Return a dict mapping circuit pk -> open/closed ticket counts."""
    if not circuits:
        return {}
    content_type = ContentType.objects.get_for_model(model)
    pks = [c.pk for c in circuits]
    counts = (
        CircuitTicket.objects.filter(content_type=content_type, object_id__in=pks)
        .values("object_id", "status")
        .annotate(total=Count("id"))
    )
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
