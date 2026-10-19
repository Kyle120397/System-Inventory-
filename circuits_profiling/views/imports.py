"""Circuit imports views and helpers."""

import csv
import io
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from .shared import (
    _mainpage_url,
    _get_registry_or_404,
    CIRCUIT_REGISTRY,
    CSV_COLUMN_MAP,
    CSV_REQUIRED_COLUMNS,
    DEFAULT_TYPE,
    MAX_ERRORS_SHOWN,
    MAX_IMPORT_BYTES,
)
from core.permissions import require_model_permission as _require_perm


@login_required
@require_POST
def circuit_import(request):
    circuit_type = request.POST.get("circuit_type", DEFAULT_TYPE)
    if circuit_type not in CIRCUIT_REGISTRY:
        circuit_type = DEFAULT_TYPE
    registry = _get_registry_or_404(circuit_type, request.user)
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
        messages.error(
            request, "Could not read the file. Please save it as CSV (UTF-8)."
        )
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

        data = {
            field: clean.get(column, "") for field, column in CSV_COLUMN_MAP.items()
        }
        # Older CSVs have no Status column; the form still requires this value.
        data["status"] = clean.get("Status", "").lower() or "active"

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
        request,
        f"{len(valid_forms)} {registry['label']} circuit(s) imported successfully.",
    )
    return redirect(redirect_url)
