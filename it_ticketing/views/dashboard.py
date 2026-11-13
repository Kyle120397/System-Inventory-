from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from ..models import Ticket
from ..queries import can_manage_tickets, visible_tickets


def _greeting(now):
    if now.hour < 12:
        return "Good morning"
    if now.hour < 18:
        return "Good afternoon"
    return "Good evening"


@login_required
@permission_required("it_ticketing.view_ticket", raise_exception=True)
def dashboard(request):
    now = timezone.localtime()
    today = now.date()
    user = request.user
    tickets = visible_tickets(user)
    open_tickets = tickets.filter(status__in=Ticket.OPEN_STATUSES)
    agent = can_manage_tickets(user)

    assigned_to_me = open_tickets.filter(assignee=user)
    my_requests = open_tickets.filter(requester=user)
    unassigned = open_tickets.filter(assignee__isnull=True)
    urgent = open_tickets.filter(priority=Ticket.Priority.URGENT)
    solved_today = tickets.filter(status=Ticket.Status.SOLVED, solved_at__date=today)
    waiting = assigned_to_me if agent else my_requests
    oldest = open_tickets.order_by("created_at")[:5]
    recent = tickets.order_by("-updated_at")[:10]

    if agent:
        headline_total = open_tickets.count()
        subtitle = "Your assigned work, unassigned tickets and urgent items."
        workspace = "Ticketing desk"
    else:
        headline_total = my_requests.count()
        subtitle = "Your open requests and the latest replies on your tickets."
        workspace = "My tickets"

    categories = [
        {
            "label": "Assigned to me",
            "hint": "Tickets waiting on you",
            "icon": "bi-person-check",
            "url": reverse("it_ticketing:ticket_list") + "?view=assigned",
            "count": assigned_to_me.count(),
        },
        {
            "label": "My requests",
            "hint": "Tickets you submitted",
            "icon": "bi-inbox",
            "url": reverse("it_ticketing:ticket_list") + "?view=mine",
            "count": my_requests.count(),
        },
        {
            "label": "Unassigned",
            "hint": "No agent yet",
            "icon": "bi-person-dash",
            "url": reverse("it_ticketing:ticket_list") + "?view=unassigned",
            "count": unassigned.count() if agent else 0,
        },
        {
            "label": "Urgent",
            "hint": "Highest urgency",
            "icon": "bi-exclamation-triangle",
            "url": reverse("it_ticketing:ticket_list") + "?view=urgent",
            "count": urgent.count(),
        },
        {
            "label": "Open queue",
            "hint": "New, open, pending, hold",
            "icon": "bi-kanban",
            "url": reverse("it_ticketing:ticket_list") + "?view=open",
            "count": open_tickets.count(),
        },
        {
            "label": "All tickets",
            "hint": "Search the full list",
            "icon": "bi-ticket-detailed",
            "url": reverse("it_ticketing:ticket_list"),
            "count": tickets.count(),
        },
    ]
    if not agent:
        categories = [item for item in categories if item["label"] != "Unassigned"]

    display_name = user.first_name or user.get_username()
    return render(
        request,
        "it_ticketing/dashboard.html",
        {
            "today": today,
            "greeting": _greeting(now),
            "display_name": display_name,
            "subtitle": subtitle,
            "workspace": workspace,
            "is_agent": agent,
            "headline_total": headline_total,
            "assigned_count": assigned_to_me.count(),
            "my_open_count": my_requests.count(),
            "unassigned_count": unassigned.count(),
            "urgent_count": urgent.count(),
            "solved_today": solved_today.count(),
            "waiting": waiting.order_by("created_at")[:6],
            "oldest": oldest,
            "recent": recent,
            "categories": categories,
            "open_count": open_tickets.count(),
        },
    )
