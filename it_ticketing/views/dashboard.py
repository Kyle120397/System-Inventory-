from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Min
from django.db.models.functions import TruncDate, TruncMonth
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from core.charts import build_chart, chart_period

from ..models import Ticket
from ..queries import can_manage_tickets, visible_tickets

QUEUE_PREVIEW = 6


def _greeting(now):
    if now.hour < 12:
        return "Good morning"
    if now.hour < 18:
        return "Good afternoon"
    return "Good evening"


def _tickets_chart(request, tickets, today):
    """Tickets opened per day (month view) or per month (year view)."""
    mode, start, end = chart_period(request, today)
    period = tickets.filter(created_at__date__range=(start, end))
    if mode == "year":
        counts = {
            row["month"].month: row["n"]
            for row in period.annotate(month=TruncMonth("created_at")).values("month").annotate(n=Count("id"))
        }
    else:
        counts = {
            row["day"]: row["n"]
            for row in period.annotate(day=TruncDate("created_at")).values("day").annotate(n=Count("id"))
        }
    first = tickets.aggregate(first=Min("created_at"))["first"]
    chart = build_chart(
        mode=mode, start=start, end=end, today=today, counts=counts, url_for=None,
        first_year=timezone.localtime(first).year if first else None, unit="ticket",
    )
    # What the tickets were about: top categories in the period.
    by_category = list(
        period.values("category__name").annotate(n=Count("id")).order_by("-n", "category__name")
    )
    top = [{"label": row["category__name"] or "No category", "count": row["n"]} for row in by_category[:4]]
    rest = sum(row["n"] for row in by_category[4:])
    if rest:
        top.append({"label": "Other", "count": rest})
    chart["categories"] = top
    chart["solved"] = tickets.filter(solved_at__date__range=(start, end)).count()
    return chart


@login_required
@permission_required("it_ticketing.view_ticket", raise_exception=True)
def dashboard(request):
    now = timezone.localtime()
    today = now.date()
    user = request.user
    tickets = visible_tickets(user)
    open_tickets = tickets.filter(status__in=Ticket.OPEN_STATUSES)
    agent = can_manage_tickets(user)
    list_url = reverse("it_ticketing:ticket_list")

    # One row of numbers; each opens the ticket list behind it.
    if agent:
        summary = [
            {"label": "Open", "count": open_tickets.count(), "url": f"{list_url}?view=open"},
            {"label": "Assigned to you", "count": open_tickets.filter(assignee=user).count(),
             "url": f"{list_url}?view=assigned"},
            {"label": "Urgent", "count": open_tickets.filter(priority=Ticket.Priority.URGENT).count(),
             "url": f"{list_url}?view=urgent", "flag": True},
            {"label": "Unassigned", "count": open_tickets.filter(assignee__isnull=True).count(),
             "url": f"{list_url}?view=unassigned", "flag": True},
        ]
    else:
        summary = [
            {"label": "Your open tickets", "count": open_tickets.count(), "url": f"{list_url}?view=open"},
            {"label": "Urgent", "count": open_tickets.filter(priority=Ticket.Priority.URGENT).count(),
             "url": f"{list_url}?view=urgent", "flag": True},
            {"label": "Solved today", "count": tickets.filter(solved_at__date=today).count(),
             "url": f"{list_url}?status=solved"},
        ]

    # Open tickets by status.
    status_counts = dict(open_tickets.values_list("status").annotate(n=Count("id")))
    statuses = [
        {"label": label, "count": status_counts.get(value, 0), "url": f"{list_url}?status={value}"}
        for value, label in Ticket.Status.choices
        if value in Ticket.OPEN_STATUSES
    ]

    oldest = list(open_tickets.order_by("created_at")[:QUEUE_PREVIEW])
    for item in oldest:
        item.days_waiting = (today - timezone.localtime(item.created_at).date()).days

    open_total = summary[0]["count"]
    return render(
        request,
        "it_ticketing/dashboard.html",
        {
            "today": today,
            "greeting": _greeting(now),
            "display_name": user.first_name or user.get_username(),
            "is_agent": agent,
            "summary": summary,
            "statuses": statuses,
            "oldest": oldest,
            "open_total": open_total,
            "queue_more": max(open_total - len(oldest), 0),
            "recent": tickets.order_by("-updated_at")[:10],
            "tickets_chart": _tickets_chart(request, tickets, today),
        },
    )
