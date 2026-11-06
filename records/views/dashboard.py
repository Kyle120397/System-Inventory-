"""Daily dashboard and the legacy account-settings view name."""

from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from core.views import account_settings as settings_page
from ..models import RequestRecord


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

    # Outstanding regardless of date
    processing = RequestRecord.objects.filter(
        status=RequestRecord.Status.PROCESSING
    )
    processing_total = processing.count()
    oldest_processing = processing.order_by("request_date", "created_at")[:4]

    # One tile per category page; labels and icons match the sidebar.
    categories = [
        {"label": "Activation", "hint": "New service turned on",
         "icon": "bi-lightning-charge", "url": reverse("activation_list"),
         "count": activations_today},
        {"label": "Reactivation", "hint": "Returning accounts",
         "icon": "bi-arrow-clockwise", "url": reverse("reactivation_list"),
         "count": reactivations_today},
        {"label": "Reconnection", "hint": "Paid accounts restored",
         "icon": "bi-arrow-repeat", "url": reverse("reconnection_list"),
         "count": reconnections_today},
        {"label": "Change Plan", "hint": "Upgrades and downgrades",
         "icon": "bi-sliders", "url": reverse("change_plan_list"),
         "count": change_plans_today},
        {"label": "Disconnection", "hint": "Service ended",
         "icon": "bi-power", "url": reverse("disconnection_list"),
         "count": disconnections_today},
        {"label": "Requests queue", "hint": "Log and process requests",
         "icon": "bi-clipboard-check", "url": reverse("request_list"),
         "count": processing_total},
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
        "categories": categories,
        "recent_requests": recent_requests,
    }

    return render(request, "records/dashboard.html", context)
