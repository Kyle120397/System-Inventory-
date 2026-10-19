"""Circuit circuits views and helpers."""

from urllib.parse import urlencode
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import BadRequest, PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.forms.models import model_to_dict
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from ..models import (
    LOCAL_CHOICES,
    STATUS_CHOICES,
    CircuitAttachment,
    CircuitRelatedLink,
    CircuitTicket,
)
from .shared import (
    _get_registry_or_404,
    _opposite_circuit_type,
    _related_links_for_circuit,
    _circuit_belongs_to_link,
    _mainpage_url,
    _ticket_paginator_for_circuit,
    _ticket_counts_for_circuits,
    _generate_corporate_circuit_id,
    _extract_coords,
    _field_payload,
    CIRCUIT_REGISTRY,
    DEFAULT_TYPE,
    INLINE_EDITABLE_FIELDS,
    ITEMS_PER_PAGE,
    MAX_ATTACHMENTS,
)
from core.modules import permitted_circuit_types
from core.permissions import require_model_permission as _require_perm


def _selected_ids(request, name):
    values = request.POST.getlist(name)
    if any(len(value) > 19 or not value.isdecimal() or not 0 < int(value) <= 2**63 - 1 for value in values):
        raise BadRequest("Invalid selected attachment or related circuit.")
    return list({int(value) for value in values})


@login_required
def mainpage(request):
    allowed_types = permitted_circuit_types(request.user)
    default_type = DEFAULT_TYPE if DEFAULT_TYPE in allowed_types else allowed_types[0]
    current_type = request.GET.get("type", default_type)
    if current_type not in CIRCUIT_REGISTRY:
        current_type = default_type
    registry = _get_registry_or_404(current_type, request.user)

    query = request.GET.get("search", "").strip()
    selected_local = request.GET.get("local", "").strip()
    selected_status = request.GET.get("status", "").strip()
    if selected_status not in dict(STATUS_CHOICES):
        selected_status = ""

    circuits = registry["model"].objects.all()

    if query:
        circuits = circuits.filter(
            Q(company_name__icontains=query) | Q(circuit_id__icontains=query)
        )

    if selected_local:
        circuits = circuits.filter(local=selected_local)

    if selected_status:
        circuits = circuits.filter(status=selected_status)

    circuits = circuits.order_by("-activation_date", "-pk")

    paginator = Paginator(circuits, ITEMS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    base_query = urlencode(
        {
            "type": current_type,
            "search": query,
            "local": selected_local,
            "status": selected_status,
        }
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
            "selected_status": selected_status,
            "locals": LOCAL_CHOICES,
            "status_choices": STATUS_CHOICES,
            "current_type": current_type,
            "ticket_counts": ticket_counts,
            "can_add": request.user.has_perm(f"circuits_profiling.add_{registry['model']._meta.model_name}"),
            "can_change": request.user.has_perm(f"circuits_profiling.change_{registry['model']._meta.model_name}"),
            "can_delete": request.user.has_perm(
                f"{registry['model']._meta.app_label}.delete_{registry['model']._meta.model_name}"
            ),
        },
    )


@transaction.atomic
def _circuit_form_view(request, circuit_type, instance=None):
    registry = _get_registry_or_404(circuit_type, request.user)
    FormClass = registry["form"]
    model = registry["model"]
    is_edit = instance is not None
    _require_perm(request, "change" if is_edit else "add", model)
    content_type = ContentType.objects.get_for_model(model)

    if request.method == "POST":
        # Check every nested mutation before saving the circuit or any uploads.
        if request.FILES.getlist("attachments"):
            _require_perm(request, "add", CircuitAttachment)
        if request.POST.getlist("delete_attachments"):
            _require_perm(request, "delete", CircuitAttachment)
        if request.POST.getlist("delete_related_links"):
            _require_perm(request, "delete", CircuitRelatedLink)
        if request.POST.get("related_target_id", "").strip():
            _require_perm(request, "add", CircuitRelatedLink)
        delete_ids = _selected_ids(request, "delete_attachments")
        delete_link_ids = _selected_ids(request, "delete_related_links")
        form = FormClass(request.POST, request.FILES, instance=instance)
        existing = CircuitAttachment.objects.filter(content_type=content_type, object_id=instance.pk) if is_edit else CircuitAttachment.objects.none()
        remaining = existing.exclude(pk__in=delete_ids).count()
        if remaining + len(request.FILES.getlist("attachments")) > MAX_ATTACHMENTS:
            form.add_error(None, f"Maximum {MAX_ATTACHMENTS} attachments allowed. Remove files and try again.")
        if form.is_valid():
            circuit = form.save()

            # Delete checked existing attachments (edit mode only)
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
                if delete_link_ids:
                    CircuitRelatedLink.objects.filter(
                        pk__in=delete_link_ids,
                    ).filter(
                        Q(source_content_type=content_type, source_object_id=circuit.pk)
                        | Q(
                            target_content_type=content_type,
                            target_object_id=circuit.pk,
                        )
                    ).delete()

            # Add a new related circuit link if a valid opposite-type target was selected
            target_type_str = request.POST.get("related_target_type", "").strip()
            target_id = request.POST.get("related_target_id", "").strip()
            if target_type_str and target_id:
                opposite_type = _opposite_circuit_type(circuit_type)
                if target_type_str == opposite_type:
                    _get_registry_or_404(opposite_type, request.user)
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
                messages.success(
                    request, f"{registry['label']} circuit updated successfully."
                )
            else:
                messages.success(
                    request, f"{registry['label']} circuit added successfully."
                )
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
        related_links = _related_links_for_circuit(instance, request.user)

    title = (
        f"Edit {registry['label']} Circuit"
        if is_edit
        else f"Add {registry['label']} Circuit"
    )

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
            "opposite_label": CIRCUIT_REGISTRY[_opposite_circuit_type(circuit_type)][
                "label"
            ],
        },
    )


@login_required
def circuit_create(request, circuit_type):
    return _circuit_form_view(request, circuit_type)


@login_required
def circuit_update(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type, request.user)
    circuit = get_object_or_404(registry["model"], pk=pk)
    return _circuit_form_view(request, circuit_type, instance=circuit)


@login_required
def circuit_detail(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type, request.user)
    model = registry["model"]
    circuit = get_object_or_404(model, pk=pk)

    content_type = ContentType.objects.get_for_model(model)
    attachment_count = CircuitAttachment.objects.filter(
        content_type=content_type, object_id=circuit.pk
    ).count()
    ticket_count = CircuitTicket.objects.filter(
        content_type=content_type, object_id=circuit.pk
    ).count()

    tab = request.GET.get("tab", "details")
    if tab not in {"details", "attachments", "tickets"}:
        tab = "details"

    context = {
        "circuit": circuit,
        "circuit_type": circuit_type,
        "label": registry["label"],
        "icon": registry["icon"],
        "mainpage_url": _mainpage_url(circuit_type),
        "can_change": request.user.has_perm(f"circuits_profiling.change_{model._meta.model_name}"),
        "can_delete": request.user.has_perm(
            f"{model._meta.app_label}.delete_{model._meta.model_name}"
        ),
        "tab": tab,
        "attachment_count": attachment_count,
        "ticket_count": ticket_count,
    }

    if tab == "details":
        context.update(
            {
                "locals": LOCAL_CHOICES,
                "status_choices": STATUS_CHOICES,
                "related_links": _related_links_for_circuit(circuit, request.user),
                "can_view_related": _opposite_circuit_type(circuit_type) in permitted_circuit_types(request.user),
                "opposite_type": _opposite_circuit_type(circuit_type),
                "opposite_label": CIRCUIT_REGISTRY[
                    _opposite_circuit_type(circuit_type)
                ]["label"],
                "related_search_url": reverse(
                    "circuits_profiling:related_circuit_search",
                    kwargs={"circuit_type": circuit_type},
                ),
                "map_data": _extract_coords(circuit.location_link),
            }
        )
    elif tab == "attachments":
        attachments = CircuitAttachment.objects.filter(
            content_type=content_type, object_id=circuit.pk
        )
        paginator = Paginator(attachments, ITEMS_PER_PAGE)
        page_obj = paginator.get_page(request.GET.get("page"))
        page_range = paginator.get_elided_page_range(
            page_obj.number, on_each_side=1, on_ends=1
        )
        context.update(
            {
                "attachment_page_obj": page_obj,
                "attachment_page_range": page_range,
            }
        )
    elif tab == "tickets":
        page_obj = _ticket_paginator_for_circuit(
            circuit, request.GET.get("page")
        )
        page_range = page_obj.paginator.get_elided_page_range(
            page_obj.number, on_each_side=1, on_ends=1
        )
        context.update(
            {
                "ticket_page_obj": page_obj,
                "ticket_page_range": page_range,
            }
        )

    return render(
        request,
        "circuits_profiling/circuit_detail.html",
        context,
    )


@login_required
@require_POST
def circuit_field_update(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type, request.user)
    _require_perm(request, "change", registry["model"])
    circuit = get_object_or_404(registry["model"], pk=pk)
    FormClass = registry["form"]

    field = request.POST.get("field", "")
    if field not in INLINE_EDITABLE_FIELDS or field not in FormClass.base_fields:
        return JsonResponse(
            {"ok": False, "error": "This field cannot be edited."}, status=400
        )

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


@login_required
def related_circuit_search(request, circuit_type):
    """AJAX search for circuits of the opposite type."""
    if circuit_type not in CIRCUIT_REGISTRY:
        raise Http404("Unknown circuit type.")

    _get_registry_or_404(circuit_type, request.user)
    opposite_type = _opposite_circuit_type(circuit_type)
    _get_registry_or_404(opposite_type, request.user)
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
    registry = _get_registry_or_404(circuit_type, request.user)
    _require_perm(request, "change", registry["model"])
    _require_perm(request, "delete", CircuitRelatedLink)
    circuit = get_object_or_404(registry["model"], pk=pk)

    link = get_object_or_404(CircuitRelatedLink, pk=link_id)
    if not _circuit_belongs_to_link(circuit, link):
        raise PermissionDenied(
            "This related link does not belong to the current circuit."
        )
    link.delete()
    return JsonResponse({"ok": True})


@login_required
def circuit_delete(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type, request.user)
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


@login_required
@require_POST
def circuit_toggle_status(request, circuit_type, pk):
    """Set a circuit active/inactive from the main list, then return to the same page."""
    registry = _get_registry_or_404(circuit_type, request.user)
    _require_perm(request, "change", registry["model"])
    circuit = get_object_or_404(registry["model"], pk=pk)

    new_status = request.POST.get("status", "")
    if new_status not in dict(STATUS_CHOICES):
        messages.error(request, "Invalid status.")
    elif circuit.status != new_status:
        circuit.status = new_status
        circuit.save(update_fields=["status"])
        messages.success(
            request,
            f"{circuit.company_name} ({circuit.circuit_id}) is now "
            f"{circuit.get_status_display().lower()}.",
        )

    # Go back to the exact list page (filters + page number) the user came from
    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = _mainpage_url(circuit_type)
    return redirect(next_url)


@login_required
@require_POST
def corporate_circuit_id_generate(request):
    """AJAX endpoint to return the next auto-generated corporate circuit ID."""
    _get_registry_or_404("corporate", request.user)
    _require_perm(request, "add", CIRCUIT_REGISTRY["corporate"]["model"])
    if (
        request.method == "POST"
        and request.headers.get("x-requested-with") == "XMLHttpRequest"
    ):
        try:
            next_id = _generate_corporate_circuit_id()
            return JsonResponse({"circuit_id": next_id})
        except RuntimeError as exc:
            return JsonResponse({"error": str(exc)}, status=500)
    return JsonResponse({"error": "Invalid request"}, status=400)
