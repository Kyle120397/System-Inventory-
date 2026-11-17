from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..emails import notify_ticket_comment, notify_ticket_created, notify_ticket_solved
from ..forms import TicketCommentForm, TicketForm, TicketPropertiesForm
from ..models import Category, Department, Ticket, TicketAttachment, TicketComment, TicketEvent
from ..queries import apply_ticket_filters, can_manage_tickets, visible_tickets

TICKETS_PER_PAGE = 10


def _user_label(user):
    if user is None:
        return ""
    return user.get_full_name() or user.get_username()


def _record_event(ticket, user, field, old, new):
    old_text = str(old or "")
    new_text = str(new or "")
    if old_text == new_text:
        return
    TicketEvent.objects.create(
        ticket=ticket, actor=user, field=field, old_value=old_text, new_value=new_text
    )


def _save_attachments(request, ticket):
    for upload in request.FILES.getlist("ticket_attachments"):
        TicketAttachment.objects.create(
            ticket=ticket, file=upload, filename=upload.name, uploaded_by=request.user
        )


@login_required
@permission_required("it_ticketing.view_ticket", raise_exception=True)
def ticket_list(request):
    params = request.GET.copy()
    params["_user_id"] = request.user.pk
    qs, view, search = apply_ticket_filters(visible_tickets(request.user), params)
    paginator = Paginator(qs, TICKETS_PER_PAGE)
    page = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)
    query = request.GET.copy()
    query.pop("page", None)
    list_query = query.urlencode()
    return render(
        request,
        "it_ticketing/ticket_list.html",
        {
            "page_obj": page,
            "page_range": page_range,
            "view": view,
            "search_query": search,
            "selected_status": request.GET.get("status", ""),
            "selected_priority": request.GET.get("priority", ""),
            "selected_department": request.GET.get("department", ""),
            "selected_category": request.GET.get("category", ""),
            "departments": Department.objects.filter(is_active=True),
            "categories": Category.objects.filter(is_active=True),
            "status_choices": Ticket.Status.choices,
            "priority_choices": Ticket.Priority.choices,
            "is_agent": can_manage_tickets(request.user),
            "list_query": list_query,
        },
    )


@login_required
@permission_required("it_ticketing.add_ticket", raise_exception=True)
def ticket_create(request):
    can_assign = can_manage_tickets(request.user)
    if request.method == "POST":
        form = TicketForm(request.POST, user=request.user, can_assign=can_assign)
        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.requester = request.user
            if not can_assign:
                ticket.assignee = None
            ticket.created_by = request.user
            ticket.status = Ticket.Status.NEW
            ticket.save()
            _save_attachments(request, ticket)
            notify_ticket_created(ticket)
            messages.success(request, f"{ticket.ticket_number} was created.")
            return redirect("it_ticketing:ticket_detail", pk=ticket.pk)
    else:
        form = TicketForm(
            user=request.user,
            can_assign=can_assign,
            initial={"requester": request.user, "notify_email": True},
        )
    return render(
        request,
        "it_ticketing/ticket_form.html",
        {"form": form, "is_edit": False, "can_assign": can_assign},
    )


@login_required
@permission_required("it_ticketing.change_ticket", raise_exception=True)
def ticket_update(request, pk):
    ticket = get_object_or_404(visible_tickets(request.user), pk=pk)
    if request.method == "POST":
        form = TicketForm(request.POST, instance=ticket, user=request.user, can_assign=True)
        if form.is_valid():
            before = Ticket.objects.get(pk=ticket.pk)
            ticket = form.save(commit=False)
            ticket.requester = before.requester
            ticket.save()
            form.save_m2m()
            for field in ("subject", "assignee", "department", "category", "priority"):
                _record_event(
                    ticket,
                    request.user,
                    field,
                    getattr(before, field),
                    getattr(ticket, field),
                )
            _save_attachments(request, ticket)
            messages.success(request, f"{ticket.ticket_number} was updated.")
            return redirect("it_ticketing:ticket_detail", pk=ticket.pk)
    else:
        form = TicketForm(instance=ticket, user=request.user, can_assign=True)
    return render(
        request,
        "it_ticketing/ticket_form.html",
        {"form": form, "is_edit": True, "ticket": ticket, "can_assign": True},
    )


@login_required
@permission_required("it_ticketing.view_ticket", raise_exception=True)
def ticket_detail(request, pk):
    ticket = get_object_or_404(visible_tickets(request.user), pk=pk)
    comments = ticket.comments.select_related("author")
    if not can_manage_tickets(request.user):
        comments = comments.filter(is_public=True)
    properties_form = TicketPropertiesForm(instance=ticket)
    comment_form = TicketCommentForm(initial={"is_public": True, "notify_email": ticket.notify_email})
    if request.method == "POST" and "save_properties" in request.POST:
        if not can_manage_tickets(request.user):
            messages.error(request, "You cannot update ticket properties.")
            return redirect("it_ticketing:ticket_detail", pk=ticket.pk)
        properties_form = TicketPropertiesForm(request.POST, instance=ticket)
        if properties_form.is_valid():
            before = Ticket.objects.get(pk=ticket.pk)
            ticket = properties_form.save(commit=False)
            now = timezone.now()
            if ticket.status == Ticket.Status.SOLVED and before.status != Ticket.Status.SOLVED:
                ticket.solved_at = now
            if ticket.status == Ticket.Status.CLOSED and before.status != Ticket.Status.CLOSED:
                ticket.closed_at = now
                ticket.closed_by = request.user
            ticket.save()
            for field in ("status", "priority", "assignee", "department", "category"):
                _record_event(
                    ticket,
                    request.user,
                    field,
                    getattr(before, field),
                    getattr(ticket, field),
                )
            if ticket.status == Ticket.Status.SOLVED and before.status != Ticket.Status.SOLVED:
                notify_ticket_solved(ticket)
            messages.success(request, f"{ticket.ticket_number} was updated.")
            return redirect("it_ticketing:ticket_detail", pk=ticket.pk)
    return render(
        request,
        "it_ticketing/ticket_detail.html",
        {
            "ticket": ticket,
            "comments": comments,
            "events": ticket.events.select_related("actor"),
            "comment_form": comment_form,
            "properties_form": properties_form,
            "is_agent": can_manage_tickets(request.user),
        },
    )


@login_required
@require_POST
@permission_required("it_ticketing.view_ticket", raise_exception=True)
def ticket_comment(request, pk):
    ticket = get_object_or_404(visible_tickets(request.user), pk=pk)
    form = TicketCommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a comment before submitting.")
        return redirect("it_ticketing:ticket_detail", pk=ticket.pk)
    is_public = form.cleaned_data["is_public"]
    if not can_manage_tickets(request.user):
        is_public = True
    comment = TicketComment.objects.create(
        ticket=ticket,
        author=request.user,
        body=form.cleaned_data["body"],
        is_public=is_public,
        notify_email=form.cleaned_data["notify_email"],
    )
    if ticket.status == Ticket.Status.NEW:
        old = ticket.status
        ticket.status = Ticket.Status.OPEN
        ticket.save(update_fields=["status", "updated_at"])
        _record_event(ticket, request.user, "status", old, ticket.status)
    notify_ticket_comment(comment)
    messages.success(request, "Comment added.")
    return redirect("it_ticketing:ticket_detail", pk=ticket.pk)
