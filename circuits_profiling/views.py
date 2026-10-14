import csv
import io
import os
import re
from urllib.parse import unquote, urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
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
from .models import LOCAL_CHOICES, CorporateCircuit, TransportCircuit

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
    "bandwidth" : "Bandwidth",
    "location_link": "Location Link",
}


# Fields that can be edited inline from the detail page
INLINE_EDITABLE_FIELDS = {
    "company_name",
    "circuit_id",
    "local",
    "activation_date",
    "powermeter_rx",
    "powermeter_tx",
    "location_link",
    "bandwidth",
    "attachment",
}

# Patterns used to pull a lat/lng pair out of a Google Maps link
_COORD_PATTERNS = [
    re.compile(r"[?&]query=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)"),
    re.compile(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)"),
    re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)"),
]


# Helpers
def _get_registry_or_404(circuit_type):
    """Strict lookup: unknown circuit types are a 404, never a silent fallback."""
    try:
        return CIRCUIT_REGISTRY[circuit_type]
    except KeyError:
        raise Http404("Unknown circuit type.")


def _mainpage_url(circuit_type):
    return f"{reverse('circuits_profiling:mainpage')}?{urlencode({'type': circuit_type})}"


def _require_perm(request, action, model):
    """
    Raise 403 unless the user has the Django model permission
    (e.g. circuits_profiling.delete_corporatecircuit). Superusers always pass.
    """
    perm = f"{model._meta.app_label}.{action}_{model._meta.model_name}"
    if not request.user.has_perm(perm):
        raise PermissionDenied


def _extract_coords(link):
    """Return {"lat": float, "lng": float} parsed from a Google Maps link, or None."""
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
    """What the browser needs to redraw one field after a successful save."""
    url = None
    if field == "activation_date":
        value = circuit.activation_date.isoformat()
        display = date_format(circuit.activation_date, "M d, Y")
    elif field == "local":
        value = circuit.local or ""
        display = circuit.get_local_display() or ""
    elif field == "attachment":
        value = ""
        display = os.path.basename(circuit.attachment.name) if circuit.attachment else ""
        url = circuit.attachment.url if circuit.attachment else None
    else:
        value = getattr(circuit, field) or ""
        display = value
    return {"value": value, "display": display, "url": url}


# List page
@login_required
def mainpage(request):
    # The list page is the only place where an unknown type falls back to default.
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

    # "-pk" keeps ordering stable between pages when dates are equal
    circuits = circuits.order_by("-activation_date", "-pk")

    paginator = Paginator(circuits, ITEMS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    # Properly URL-encoded querystring (without "page") reused by pagination links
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
    is_edit = instance is not None

    if request.method == "POST":
        form = FormClass(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            if is_edit:
                messages.success(request, f"{registry['label']} circuit updated successfully.")
            else:
                messages.success(request, f"{registry['label']} circuit added successfully.")
            return redirect(_mainpage_url(circuit_type))
    else:
        form = FormClass(instance=instance)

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


# Detail page (read-only layout with inline editing)
@login_required
def circuit_detail(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
    model = registry["model"]
    circuit = get_object_or_404(model, pk=pk)

    return render(
        request,
        "circuits_profiling/circuit_detail.html",
        {
            "circuit": circuit,
            "circuit_type": circuit_type,
            "label": registry["label"],
            "icon": registry["icon"],
            "locals": LOCAL_CHOICES,
            "map_data": _extract_coords(circuit.location_link),
            "mainpage_url": _mainpage_url(circuit_type),
            "can_delete": request.user.has_perm(
                f"{model._meta.app_label}.delete_{model._meta.model_name}"
            ),
        },
    )


# Inline edit endpoint: saves ONE field and answers with JSON
@login_required
@require_POST
def circuit_field_update(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    FormClass = registry["form"]

    field = request.POST.get("field", "")
    if field not in INLINE_EDITABLE_FIELDS or field not in FormClass.base_fields:
        return JsonResponse({"ok": False, "error": "This field cannot be edited."}, status=400)

    if field == "attachment" and "attachment" not in request.FILES:
        return JsonResponse({"ok": False, "error": "Choose a file first."}, status=400)

    # Start from the circuit's current values and override only the edited field,
    # so the normal form validation (required, unique Circuit ID, URL format) still runs.
    data = model_to_dict(circuit, fields=list(FormClass.base_fields))
    if field != "attachment":
        data[field] = request.POST.get("value", "").strip()

    form = FormClass(data, request.FILES if field == "attachment" else None, instance=circuit)
    if not form.is_valid():
        errors = list(form.errors.get(field, [])) or [
            message for messages_ in form.errors.values() for message in messages_
        ]
        return JsonResponse({"ok": False, "error": " ".join(errors)}, status=400)

    form.save()
    return JsonResponse({"ok": True, **_field_payload(circuit, field)})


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
    # Resolve the type BEFORE anything else so every code path can redirect safely.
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
        # utf-8-sig strips the BOM that Excel adds to exported CSVs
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
    seen_ids = set()

    # Validate every row through the same form used for manual entry
    for line_no, row in enumerate(reader, start=2):  # line 1 is the header
        clean = {
            key.strip(): (value or "").strip()
            for key, value in row.items()
            if key is not None
        }
        if not any(clean.values()):
            continue  # skip blank lines

        data = {field: clean.get(column, "") for field, column in CSV_COLUMN_MAP.items()}

        #circuit_id = data["circuit_id"]
        #if circuit_id in seen_ids:
        #    errors.append(f"Row {line_no}: Circuit ID '{circuit_id}' appears more than once in the file.")
        #    continue
        #seen_ids.add(circuit_id)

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

    # All-or-nothing save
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