
from datetime import datetime
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET
from core.modules import permitted_circuit_types
from core.permissions import require_model_permission
from ..forms import CircuitTicketForm
from ..models import CircuitTicket, CircuitTicketAttachment, CorporateCircuit, TransportCircuit
from .attachments import _save_ticket_attachments
from .shared import _get_registry_or_404, _save_numbered_ticket, CIRCUIT_REGISTRY, DEFAULT_TYPE, ITEMS_PER_PAGE


def _parse_downtime_datetime(request, prefix):
    date_str = request.POST.get(f"{prefix}_date", "").strip()
    time_str = request.POST.get(f"{prefix}_time", "").strip()
    if not date_str and not time_str:
        return None
    if not date_str:
        raise ValueError(
            f"{prefix.replace('_', ' ').title()} date is required when a time is provided."
        )
    if not time_str:
        time_str = "00:00"
    naive = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    return timezone.make_aware(naive, timezone.get_current_timezone())


@transaction.atomic
def _ticket_create_or_update(request, circuit_type, circuit, ticket=None):
    registry = _get_registry_or_404(circuit_type, request.user)
    is_edit = ticket is not None
    require_model_permission(request, "change" if is_edit else "add", CircuitTicket)

    if request.method == "POST":
        if request.FILES.getlist("ticket_attachments"):
            require_model_permission(request, "add", CircuitTicketAttachment)
        if request.POST.get("ticket_action", "").strip().lower() in {"close", "reopen"}:
            require_model_permission(request, "change", CircuitTicket)

        # Handle status changes (close/reopen) FIRST — they don't need form data
        action = request.POST.get("ticket_action", "").strip().lower()
        if action == "close" and ticket.status != "closed":
            ticket.status = "closed"
            ticket.closed_by = request.user
            ticket.closed_at = timezone.now()
            ticket.save(update_fields=["status", "closed_by", "closed_at"])
            return redirect(
                reverse(
                    "circuits_profiling:circuit_detail",
                    kwargs={"circuit_type": circuit_type, "pk": circuit.pk},
                )
                + "?tab=tickets"
            )
        elif action == "reopen" and ticket.status != "open":
            ticket.status = "open"
            ticket.closed_by = None
            ticket.closed_at = None
            ticket.save(update_fields=["status", "closed_by", "closed_at"])
            # Reload ticket and fall through to show edit page with preserved data
            ticket.refresh_from_db()
            # Fall through to GET logic below to render the form with data

        # Only process form data if no status action was taken
        if not action or action not in {"close", "reopen"}:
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
                _save_numbered_ticket(ticket)

                _save_ticket_attachments(ticket, request)
                return redirect(
                    reverse(
                        "circuits_profiling:circuit_detail",
                        kwargs={"circuit_type": circuit_type, "pk": circuit.pk},
                    )
                    + "?tab=tickets"
                )
        else:
            # Status action was handled; re-render form with current ticket data
            form = CircuitTicketForm(instance=ticket)
    else:
        form = CircuitTicketForm(instance=ticket)

    is_closed = ticket.status == "closed" if ticket else False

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
            "is_readonly": is_closed,
            "is_closed": is_closed,
        },
    )


@login_required
def circuit_ticket_create(request, circuit_type, pk):
    registry = _get_registry_or_404(circuit_type, request.user)
    circuit = get_object_or_404(registry["model"], pk=pk)
    return _ticket_create_or_update(request, circuit_type, circuit)


@login_required
def circuit_ticket_update(request, circuit_type, pk, ticket_id):
    registry = _get_registry_or_404(circuit_type, request.user)
    circuit = get_object_or_404(registry["model"], pk=pk)
    content_type = ContentType.objects.get_for_model(registry["model"])
    ticket = get_object_or_404(
        CircuitTicket,
        pk=ticket_id,
        content_type=content_type,
        object_id=circuit.pk,
    )

    if ticket.status == "closed":
        if request.method == "POST":
            action = request.POST.get("ticket_action", "").strip().lower()
            if action == "reopen":
                # Reopen the ticket and fall through to the edit page
                return _ticket_create_or_update(request, circuit_type, circuit, ticket=ticket)
            else:
                # Reject all other edits on closed tickets
                return redirect(
                    reverse(
                        "circuits_profiling:circuit_detail",
                        kwargs={"circuit_type": circuit_type, "pk": circuit.pk},
                    )
                    + "?tab=tickets"
                )
        form = CircuitTicketForm(instance=ticket, readonly=True)
        return render(
            request,
            "circuits_profiling/ticket_form.html",
            {
                "form": form,
                "circuit": circuit,
                "circuit_type": circuit_type,
                "label": registry["label"],
                "ticket": ticket,
                "is_edit": True,
                "is_readonly": True,
                "is_closed": True,
            },
        )

    return _ticket_create_or_update(request, circuit_type, circuit, ticket=ticket)


@login_required
@require_GET
def circuit_ticket_detail(request, circuit_type, pk, ticket_id):
    registry = _get_registry_or_404(circuit_type, request.user)
    circuit = get_object_or_404(registry["model"], pk=pk)
    ticket = get_object_or_404(
        CircuitTicket.objects.select_related("created_by", "closed_by").prefetch_related("attachments"),
        pk=ticket_id, content_type=ContentType.objects.get_for_model(circuit), object_id=circuit.pk,
    )
    return render(request, "circuits_profiling/ticket_detail.html", {
        "ticket": ticket, "circuit": circuit, "circuit_type": circuit_type,
        "label": registry["label"],
    })


@login_required
def ticket_list(request):
    search = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "").strip()

    corporate_ct = ContentType.objects.get_for_model(CorporateCircuit)
    transport_ct = ContentType.objects.get_for_model(TransportCircuit)

    tickets = (
        CircuitTicket.objects.filter(content_type__app_label="circuits_profiling", content_type__model__in=[kind + "circuit" for kind in permitted_circuit_types(request.user)])
        .select_related("created_by", "closed_by", "content_type")
        .prefetch_related("attachments", "content_object")
    )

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


@login_required
@transaction.atomic
def ticket_create(request):
    is_edit = False
    require_model_permission(request, "add", CircuitTicket)

    if request.method == "POST":
        if request.FILES.getlist("ticket_attachments"):
            require_model_permission(request, "add", CircuitTicketAttachment)
        circuit_type = request.POST.get("circuit_type", "").strip()
        circuit_id = request.POST.get("circuit_id", "").strip()
        registry = _get_registry_or_404(circuit_type, request.user) if circuit_type else None
        circuit = None
        if registry and len(circuit_id) <= 19 and circuit_id.isdecimal() and 0 < int(circuit_id) <= 2**63 - 1:
            circuit = get_object_or_404(registry["model"], pk=circuit_id)

        form = CircuitTicketForm(request.POST)

        downtime_start = None
        downtime_end = None
        try:
            downtime_start = _parse_downtime_datetime(request, "downtime_start")
            downtime_end = _parse_downtime_datetime(request, "downtime_end")
        except ValueError as exc:
            form.add_error(None, str(exc))

        if not circuit:
            form.add_error(None, "Please select a circuit.")

        if downtime_start and downtime_end and downtime_end <= downtime_start:
            form.add_error(None, "Downtime end must be after the downtime start.")

        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.content_object = circuit
            ticket.downtime_start = downtime_start
            ticket.downtime_end = downtime_end
            ticket.created_by = request.user
            _save_numbered_ticket(ticket)

            _save_ticket_attachments(ticket, request)
            return redirect(reverse("circuits_profiling:ticket_list"))
    else:
        form = CircuitTicketForm()
        circuit_type = ""
        circuit_id = ""

    corporate_circuits = CorporateCircuit.objects.order_by("company_name", "circuit_id") if "corporate" in permitted_circuit_types(request.user) else CorporateCircuit.objects.none()
    transport_circuits = TransportCircuit.objects.order_by("company_name", "circuit_id") if "transport" in permitted_circuit_types(request.user) else TransportCircuit.objects.none()

    return render(
        request,
        "circuits_profiling/ticket_form.html",
        {
            "form": form,
            "circuit": None,
            "circuit_type": circuit_type,
            "circuit_id": circuit_id,
            "label": "Circuit",
            "ticket": None,
            "is_edit": is_edit,
            "corporate_circuits": corporate_circuits,
            "transport_circuits": transport_circuits,
        },
    )
