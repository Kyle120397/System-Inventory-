"""Shared validated filters and pagination for lists and exports."""

from datetime import date
from django.core.paginator import Paginator
from django.db.models import Q
from django.utils import timezone
from ..models import RequestRecord

LIST_PAGE_SIZE = 25


def _normalize_iso_date(value):
    """Return YYYY-MM-DD for a valid date query value, otherwise None."""
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return None


def _normalize_local_id(value):
    """Return a safe positive Local primary-key string, otherwise empty."""
    if not value:
        return ""
    try:
        local_id = int(value)
    except (TypeError, ValueError):
        return ""
    return str(local_id) if local_id > 0 else ""


def _apply_request_date_range(queryset, start_date, end_date):
    """Apply the shared From/To filter without trusting raw query strings."""
    start_date = _normalize_iso_date(start_date)
    end_date = _normalize_iso_date(end_date)

    if start_date and end_date:
        queryset = queryset.filter(request_date__range=[start_date, end_date])
    elif start_date:
        queryset = queryset.filter(request_date__gte=start_date)
    elif end_date:
        queryset = queryset.filter(request_date__lte=end_date)
    else:
        today = timezone.localdate()
        start_date = today.isoformat()
        end_date = today.isoformat()
        queryset = queryset.filter(request_date=today)

    return queryset, start_date, end_date


def _filtered_records(request, request_types):
    """Apply the existing date, Local, and Account/Client filters to exports."""
    records = RequestRecord.objects.filter(request_type__in=request_types)
    records, start_date, end_date = _apply_request_date_range(
        records,
        request.GET.get("start_date"),
        request.GET.get("end_date"),
    )

    selected_local = _normalize_local_id(request.GET.get("local"))
    if selected_local:
        records = records.filter(local_id=selected_local)

    selected_search = request.GET.get("search", "").strip()
    if selected_search:
        records = records.filter(
            Q(account_number__icontains=selected_search)
            | Q(client_name__icontains=selected_search)
        )
    return records, start_date, end_date


def _paginate_records(request, queryset, total_count):
    """Paginate normal list views while allowing a full filtered print view."""
    query_params = request.GET.copy()
    query_params.pop("page", None)
    query_params.pop("all", None)
    list_query = query_params.urlencode()

    if request.GET.get("all") == "1":
        return queryset, None, list_query, [], True

    paginator = Paginator(queryset, LIST_PAGE_SIZE)
    # We already calculated the filtered total in the summary aggregate. Reuse
    # it instead of issuing a second COUNT(*) query just for pagination.
    paginator.__dict__["count"] = total_count

    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(
        page_obj.number,
        on_each_side=2,
        on_ends=1,
    )

    return (
        page_obj.object_list,
        page_obj,
        list_query,
        page_range,
        False,
    )
