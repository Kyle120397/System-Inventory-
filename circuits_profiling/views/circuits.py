"""Circuit circuits views and helpers."""

from urllib.parse import urlencode
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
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
from core.permissions import require_model_permission as _require_perm


@login_required
def mainpage(request):
    current_type = request.GET.get("type", DEFAULT_TYPE)
    if current_type not in CIRCUIT_REGISTRY:
        current_type = DEFAULT_TYPE
    registry = CIRCUIT_REGISTRY[current_type]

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
            "can_delete": request.user.has_perm(
                f"{registry['model']._meta.app_label}.delete_{registry['model']._meta.model_name}"
            ),
        },
    )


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
        related_links = _related_links_for_circuit(instance)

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
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    return _circuit_form_view(request, circuit_type, instance=circuit)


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
            "opposite_label": CIRCUIT_REGISTRY[_opposite_circuit_type(circuit_type)][
                "label"
            ],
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


@login_required
def circuit_tickets_json(request, circuit_type, pk):
    """Return every ticket for a circuit as JSON (used by the mainpage modal)."""
    registry = _get_registry_or_404(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    content_type = ContentType.objects.get_for_model(registry["model"])
    tickets = (
        CircuitTicket.objects.filter(content_type=content_type, object_id=circuit.pk)
        .select_related("created_by", "closed_by")
        .prefetch_related("attachments")
        .order_by("-created_at")
    )
    data = []
    for ticket in tickets:
        data.append(
            {
                "id": ticket.pk,
                "ticket_number": ticket.ticket_number,
                "description": ticket.description,
                "remarks": ticket.remarks,
                "status": ticket.status,
                "status_display": ticket.get_status_display(),
                "created_by": ticket.created_by.username if ticket.created_by else "Unknown",
                "created_at": ticket.created_at.strftime("%b %d, %Y %H:%M"),
                "downtime_start": (
                    ticket.downtime_start.strftime("%b %d, %Y %H:%M")
                    if ticket.downtime_start
                    else None
                ),
                "downtime_end": (
                    ticket.downtime_end.strftime("%b %d, %Y %H:%M")
                    if ticket.downtime_end
                    else None
                ),
                "attachment_count": ticket.attachments.count(),
                "url": reverse(
                    "circuits_profiling:circuit_ticket_update",
                    kwargs={
                        "circuit_type": circuit_type,
                        "pk": circuit.pk,
                        "ticket_id": ticket.pk,
                    },
                ),
            }
        )
    return JsonResponse({"circuit": {"id": circuit.pk, "company_name": circuit.company_name, "circuit_id": circuit.circuit_id, "type": circuit_type}, "tickets": data})


@login_required
@require_POST
def circuit_field_update(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type)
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
        raise PermissionDenied(
            "This related link does not belong to the current circuit."
        )
    link.delete()
    return JsonResponse({"ok": True})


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


@login_required
@require_POST
def circuit_toggle_status(request, circuit_type, pk):
    """Set a circuit active/inactive from the main list, then return to the same page."""
    registry = _get_registry_or_404(circuit_type)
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
def corporate_circuit_id_generate(request):
    """AJAX endpoint to return the next auto-generated corporate circuit ID."""
    if (
        request.method == "POST"
        and request.headers.get("x-requested-with") == "XMLHttpRequest"
    ):
        try:
            next_id = _generate_corporate_circuit_id()
            return JsonResponse({"circuit_id": next_id})
        except Exception as exc:
            return JsonResponse({"error": str(exc)}, status=500)
    return JsonResponse({"error": "Invalid request"}, status=400)