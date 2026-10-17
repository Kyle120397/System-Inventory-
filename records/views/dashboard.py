"""Daily dashboard and account settings."""

from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User, Group
from django.shortcuts import render
from django.utils import timezone
from ..models import RequestRecord


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def dashboard(request):
    today = timezone.localdate()

    today_requests = RequestRecord.objects.filter(request_date=today)

    total_today = today_requests.count()

    activations_today = today_requests.filter(
        request_type=RequestRecord.RequestType.ACTIVATION
    ).count()

    reactivations_today = today_requests.filter(
        request_type=RequestRecord.RequestType.REACTIVATION
    ).count()

    reconnections_today = today_requests.filter(
        request_type=RequestRecord.RequestType.RECONNECTION
    ).count()

    change_plans_today = today_requests.filter(
        request_type__in=[
            RequestRecord.RequestType.UPGRADE,
            RequestRecord.RequestType.DOWNGRADE,
        ]
    ).count()

    disconnections_today = today_requests.filter(
        request_type=RequestRecord.RequestType.DISCONNECTION
    ).count()

    # Outstanding regardless of date
    processing_total = RequestRecord.objects.filter(
        status=RequestRecord.Status.PROCESSING
    ).count()

    recent_requests = RequestRecord.objects.select_related(
        "client",
        "local",
        "created_by",
        "processed_by",
    ).order_by("-request_date", "-created_at")[:10]

    context = {
        "today": today,
        "total_today": total_today,
        "activations_today": activations_today,
        "reactivations_today": reactivations_today,
        "reconnections_today": reconnections_today,
        "change_plans_today": change_plans_today,
        "disconnections_today": disconnections_today,
        "processing_total": processing_total,
        "recent_requests": recent_requests,
    }

    return render(request, "records/dashboard.html", context)


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def settings_page(request):

    users = None
    groups = None

    if request.user.has_perm("auth.view_user"):
        users = User.objects.prefetch_related("groups").order_by("username")

    if request.user.has_perm("auth.view_group"):
        groups = Group.objects.prefetch_related("user_set").order_by("name")

    context = {
        "users": users,
        "groups": groups,
    }

    return render(request, "records/settings.html", context)
