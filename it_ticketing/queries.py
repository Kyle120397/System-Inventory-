from django.db.models import Q

from .models import Ticket


def can_manage_tickets(user):
    return user.has_perm("it_ticketing.change_ticket")


def can_configure_ticketing(user):
    return user.has_perm("it_ticketing.change_department")


def visible_tickets(user):
    qs = Ticket.objects.select_related(
        "requester",
        "assignee",
        "department",
        "category",
        "created_by",
    )
    if can_manage_tickets(user):
        return qs
    return qs.filter(Q(requester=user) | Q(created_by=user) | Q(assignee=user))


def apply_ticket_filters(qs, params):
    view = (params.get("view") or "all").strip()
    search = (params.get("search") or "").strip()
    status = (params.get("status") or "").strip()
    priority = (params.get("priority") or "").strip()
    department = (params.get("department") or "").strip()
    category = (params.get("category") or "").strip()
    user_id = params.get("_user_id")

    if view == "mine" and user_id:
        qs = qs.filter(Q(requester_id=user_id) | Q(created_by_id=user_id))
    elif view == "assigned" and user_id:
        qs = qs.filter(assignee_id=user_id)
    elif view == "unassigned":
        qs = qs.filter(assignee__isnull=True).exclude(
            status__in=[Ticket.Status.SOLVED, Ticket.Status.CLOSED]
        )
    elif view == "urgent":
        qs = qs.filter(priority=Ticket.Priority.URGENT).exclude(
            status__in=[Ticket.Status.SOLVED, Ticket.Status.CLOSED]
        )
    elif view == "open":
        qs = qs.filter(status__in=Ticket.OPEN_STATUSES)

    if search:
        qs = qs.filter(
            Q(ticket_number__icontains=search)
            | Q(subject__icontains=search)
            | Q(description__icontains=search)
            | Q(requester__username__icontains=search)
            | Q(requester__first_name__icontains=search)
            | Q(requester__last_name__icontains=search)
        )
    if status in dict(Ticket.Status.choices):
        qs = qs.filter(status=status)
    if priority in dict(Ticket.Priority.choices):
        qs = qs.filter(priority=priority)
    if department.isdigit():
        qs = qs.filter(department_id=int(department))
    if category.isdigit():
        qs = qs.filter(category_id=int(category))
    return qs, view, search
