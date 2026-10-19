"""One list implementation for the five request categories."""

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import render

from core.permissions import request_view_required
from ..models import Local, RequestRecord
from .filters import _filtered_records, _normalize_local_id, _paginate_records

T = RequestRecord.RequestType
LISTS = {
    "activation": {
        "title": "Activation",
        "description": "Client activation records",
        "types": [T.ACTIVATION],
        "completed": "Activated",
        "rows_key": "activations",
        "count_key": "total_activated",
    },
    "reactivation": {
        "title": "Reactivation",
        "description": "Client reactivation records",
        "types": [T.REACTIVATION],
        "completed": "Reactivated",
        "rows_key": "reactivations",
        "count_key": "total_reactivated",
    },
    "reconnection": {
        "title": "Reconnection",
        "description": "Client reconnection records",
        "types": [T.RECONNECTION],
        "completed": "Reconnected",
        "rows_key": "reconnections",
        "count_key": "total_reconnected",
    },
    "change_plan": {
        "title": "Change Plan",
        "description": "Client upgrade and downgrade records",
        "types": [T.UPGRADE, T.DOWNGRADE],
        "completed": "Completed",
        "rows_key": "change_plans",
        "count_key": "total_completed",
    },
    "disconnection": {
        "title": "Disconnections",
        "description": "Client disconnection records",
        "types": [T.DISCONNECTION],
        "completed": "Disconnected",
        "rows_key": "disconnections",
        "count_key": "total_disconnected",
    },
}


def _record_list(request, category):
    config = LISTS[category]
    records, start_date, end_date = _filtered_records(request, config["types"])
    completed = Q(status=RequestRecord.Status.COMPLETED)
    summary = records.aggregate(
        total_entries=Count("id"),
        total_completed=Count("id", filter=completed),
        total_processing=Count("id", filter=Q(status=RequestRecord.Status.PROCESSING)),
        total_upgraded=Count("id", filter=completed & Q(request_type=T.UPGRADE)),
        total_downgraded=Count("id", filter=completed & Q(request_type=T.DOWNGRADE)),
    )
    sort_fields = {"status": "status", "processed_by": "processed_by__username"}
    show_change_type = category == "change_plan"
    if show_change_type:
        sort_fields["type"] = "request_type"
    sort = request.GET.get("sort", "")
    sort = sort if sort in sort_fields else ""
    direction = "desc" if request.GET.get("direction") == "desc" else "asc"
    records = records.select_related("client", "local", "processed_by", "created_by")
    if sort:
        field = ("-" if direction == "desc" else "") + sort_fields[sort]
        records = records.order_by(field, "-created_at", "-pk")
    else:
        records = records.order_by("-request_date", "-created_at", "-pk")
    records, page_obj, list_query, page_range, print_all = _paginate_records(
        request, records, summary["total_entries"]
    )
    context = {
        **summary,
        "records": records,
        # Preserve the previous context names for integrations and regression tests.
        config["rows_key"]: records,
        config["count_key"]: summary["total_completed"],
        "page_title": config["title"],
        "page_description": config["description"],
        "completed_label": config["completed"],
        "show_change_type": show_change_type,
        "list_route": category + "_list",
        "export_route": category + "_export",
        "new_request_type": config["types"][0],
        "locals": Local.objects.order_by("name"),
        "selected_start_date": start_date,
        "selected_end_date": end_date,
        "selected_local": _normalize_local_id(request.GET.get("local")),
        "selected_search": request.GET.get("search", "").strip(),
        "selected_sort": sort,
        "selected_direction": direction,
        "page_obj": page_obj,
        "page_range": page_range,
        "pagination_ellipsis": Paginator.ELLIPSIS,
        "list_query": list_query,
        "print_all": print_all,
    }
    return render(request, "records/record_list.html", context)


@login_required
@request_view_required
def activation_list(request):
    return _record_list(request, "activation")


@login_required
@request_view_required
def reactivation_list(request):
    return _record_list(request, "reactivation")


@login_required
@request_view_required
def reconnection_list(request):
    return _record_list(request, "reconnection")


@login_required
@request_view_required
def change_plan_list(request):
    return _record_list(request, "change_plan")


@login_required
@request_view_required
def disconnection_list(request):
    return _record_list(request, "disconnection")
