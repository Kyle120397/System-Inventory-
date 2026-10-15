import csv
import io
import os
import re
from urllib.parse import unquote, urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.forms.models import model_to_dict
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.formats import date_format
from django.views.decorators.http import require_POST

from .forms import CorporateCircuitForm, TransportCircuitForm
from .models import (
    LOCAL_CHOICES,
    STATUS_CHOICES,
    CircuitAttachment,
    CircuitRelatedLink,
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