"""Daily dashboard and the legacy account-settings view name."""

from datetime import date
from calendar import monthrange

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Min
from django.db.models.functions import TruncMonth
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from core.views import account_settings as settings_page
from ..models import RequestRecord

QUEUE_PREVIEW = 6


def _chart_period(request, today):
    """Month (?chart=month&month=2026-11) or whole year (?chart=year&year=2026); defaults to this month."""
    if request.GET.get("chart") == "year":
        try:
            year = int(request.GET.get("year") or "")
        except ValueError:
            year = today.year
        if not 2000 <= year <= today.year + 1:
            year = today.year
        return "year", date(year, 1, 1), date(year, 12, 31)
    try:
        year, month = (int(part) for part in (request.GET.get("month") or "").split("-"))
        start = date(year, month, 1)
    except (TypeError, ValueError):
        start = today.replace(day=1)
    return "month", start, start.replace(day=monthrange(start.year, start.month)[1])


def _activation_chart(request, today):
    """Activation requests per day (month view) or per month (year view), by request date."""
    mode, start, end = _chart_period(request, today)
    activations = RequestRecord.objects.filter(
        request_type=RequestRecord.RequestType.ACTIVATION, request_date__range=(start, end)
    )
    list_url = reverse("activation_list")
    bars = []
    if mode == "year":
        counts = {
            row["month"].month: row["n"]
            for row in activations.annotate(month=TruncMonth("request_date")).values("month").annotate(n=Count("id"))
        }
        for month in range(1, 13):
            first = date(start.year, month, 1)
            last = first.replace(day=monthrange(start.year, month)[1])
            bars.append({
                "value": counts.get(month, 0), "tick": first.strftime("%b"),
                "name": first.strftime("%B %Y"), "future": first > today,
                "url": f"{list_url}?start_date={first.isoformat()}&end_date={last.isoformat()}",
            })
    else:
        counts = dict(activations.values_list("request_date").annotate(n=Count("id")))
        for day in range(1, end.day + 1):
            when = start.replace(day=day)
            bars.append({
                "value": counts.get(when, 0),
                "tick": str(day) if day in (1, 5, 10, 15, 20, 25) or day == end.day else "",
                "name": f"{when:%a}, {when:%b} {day}", "future": when > today,
                "url": f"{list_url}?start_date={when.isoformat()}&end_date={when.isoformat()}",
            })
    peak = max([bar["value"] for bar in bars] + [0])
    for bar in bars:
        bar["pct"] = round(bar["value"] * 100 / peak) if peak else 0
    busiest = max(bars, key=lambda bar: bar["value"]) if peak else None

    first_date = RequestRecord.objects.aggregate(first=Min("request_date"))["first"]
    first_year = min(first_date.year if first_date else today.year, today.year)
    return {
        "mode": mode,
        "label": str(start.year) if mode == "year" else start.strftime("%B %Y"),
        "month_value": start.strftime("%Y-%m") if mode == "month" else (
            today.strftime("%Y-%m") if start.year == today.year else f"{start.year}-12"
        ),
        "year": start.year,
        "years": list(range(today.year, first_year - 1, -1)),
        "bars": bars,
        "columns": len(bars),
        "total": sum(bar["value"] for bar in bars),
        "peak": peak,
        "busiest": busiest,
    }


def _greeting(now):
    if now.hour < 12:
        return "Good morning"
    if now.hour < 18:
        return "Good afternoon"
    return "Good evening"


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def dashboard(request):
    now = timezone.localtime()
    today = now.date()
    types = RequestRecord.RequestType

    today_requests = RequestRecord.objects.filter(request_date=today)
    total_today = today_requests.count()
    completed_today = today_requests.filter(
        status=RequestRecord.Status.COMPLETED
    ).count()

    def count(*request_types):
        return today_requests.filter(request_type__in=request_types).count()

    activations_today = count(types.ACTIVATION)
    reactivations_today = count(types.REACTIVATION)
    reconnections_today = count(types.RECONNECTION)
    change_plans_today = count(types.UPGRADE, types.DOWNGRADE)
    disconnections_today = count(types.DISCONNECTION)

    # Outstanding regardless of date, oldest first.
    processing = RequestRecord.objects.filter(
        status=RequestRecord.Status.PROCESSING
    )
    processing_total = processing.count()
    oldest_processing = list(
        processing.select_related("local").order_by("request_date", "created_at")[:QUEUE_PREVIEW]
    )
    for item in oldest_processing:
        item.days_waiting = (today - item.request_date).days

    # Today's count per request list; each opens that list (which shows today by default).
    request_types = [
        {"label": "Activation", "icon": "bi-lightning-charge",
         "url": reverse("activation_list"), "count": activations_today},
        {"label": "Reactivation", "icon": "bi-arrow-clockwise",
         "url": reverse("reactivation_list"), "count": reactivations_today},
        {"label": "Reconnection", "icon": "bi-arrow-repeat",
         "url": reverse("reconnection_list"), "count": reconnections_today},
        {"label": "Change plan", "icon": "bi-sliders",
         "url": reverse("change_plan_list"), "count": change_plans_today},
        {"label": "Disconnection", "icon": "bi-power",
         "url": reverse("disconnection_list"), "count": disconnections_today},
    ]

    recent_requests = RequestRecord.objects.select_related(
        "client",
        "local",
        "created_by",
        "processed_by",
    ).order_by("-request_date", "-created_at")[:10]

    user = request.user
    display_name = user.first_name or user.get_username()

    context = {
        "today": today,
        "greeting": _greeting(now),
        "display_name": display_name,
        "total_today": total_today,
        "completed_today": completed_today,
        "processing_today": total_today - completed_today,
        "activations_today": activations_today,
        "reactivations_today": reactivations_today,
        "reconnections_today": reconnections_today,
        "change_plans_today": change_plans_today,
        "disconnections_today": disconnections_today,
        "processing_total": processing_total,
        "oldest_processing": oldest_processing,
        "queue_more": max(processing_total - len(oldest_processing), 0),
        "request_types": request_types,
        "activation_chart": _activation_chart(request, today),
        "recent_requests": recent_requests,
    }

    return render(request, "records/dashboard.html", context)
