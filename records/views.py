import csv

from datetime import date

from django.contrib.auth.models import User, Group
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import (
    ActivationRecord,
    ReconnectionRecord,
    RequestRecord,
    Local,
    Client,
    UserPreference,
    RequestActivity,
)
from .forms import ActivationForm, ReconnectionForm, RequestForm



def _request_change_summary(form):
    """Return a short audit-friendly summary of fields changed in a RequestForm."""
    labels = {
        "client_entry": "Client / Account",
        "request_type": "Request Type",
        "request_date": "Date",
        "local": "Local",
        "status": "Status",
        "remarks": "Remarks",
    }
    changed = [labels.get(name, name) for name in form.changed_data]
    return ", ".join(changed)


def _record_request_activity(request_record, user, action, details=""):
    RequestActivity.objects.create(
        request_record=request_record,
        user=user,
        action=action,
        details=details,
    )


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


@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def dashboard(request):
    today = timezone.localdate()

    today_requests = RequestRecord.objects.filter(
        request_date=today
    )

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

    recent_requests = (
        RequestRecord.objects
        .select_related(
            "client",
            "local",
            "created_by",
            "processed_by",
        )
        .order_by(
            "-request_date",
            "-created_at"
        )[:10]
    )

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

    return render(
        request,
        "records/dashboard.html",
        context
    )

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


def _filtered_activations(request):
    """Maintain identical filters for Activation list and CSV export."""
    return _filtered_records(request, [RequestRecord.RequestType.ACTIVATION])



LIST_PAGE_SIZE = 25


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

def _sheet_cell(value):
    """Prevent imported spreadsheet cells from executing CSV formulas."""
    text = str(value) if value is not None else ""
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def _export_records_csv(request, request_types, filename):
    """CSV compatible with the existing five-column Google Sheets layout."""
    records, _start, _end = _filtered_records(request, request_types)
    records = records.select_related("client", "local").order_by(
        "request_date", "created_at"
    )

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["NAME:", "Date", "Locals", "Status:", "Remarks:"])

    completed_labels = {
        RequestRecord.RequestType.ACTIVATION: "Activated",
        RequestRecord.RequestType.REACTIVATION: "Reactivated",
        RequestRecord.RequestType.RECONNECTION: "Reconnected",
        RequestRecord.RequestType.UPGRADE: "Upgraded",
        RequestRecord.RequestType.DOWNGRADE: "Downgraded",
        RequestRecord.RequestType.DISCONNECTION: "Disconnected",
    }

    for record in records.iterator():
        formatted_date = (
            f"{record.request_date.strftime('%B')} "
            f"{record.request_date.day} {record.request_date.year}"
        )
        status = (
            completed_labels[record.request_type]
            if record.status == RequestRecord.Status.COMPLETED
            else "Processing"
        )
        writer.writerow([
            _sheet_cell(f"{record.account_number} - {record.client_name}"),
            formatted_date,
            _sheet_cell(record.local.name),
            status,
            _sheet_cell(record.remarks),
        ])
    return response


@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def activation_list(request):
    selected_local = _normalize_local_id(request.GET.get("local"))
    selected_search = request.GET.get("search", "").strip()
    selected_sort = request.GET.get("sort", "")
    selected_direction = request.GET.get("direction", "asc")

    activations, selected_start_date, selected_end_date = _filtered_activations(
        request
    )

    summary = activations.aggregate(
        total_entries=Count("id"),
        total_activated=Count(
            "id",
            filter=Q(status=RequestRecord.Status.COMPLETED),
        ),
        total_processing=Count(
            "id",
            filter=Q(status=RequestRecord.Status.PROCESSING),
        ),
    )

    sort_fields = {
        "status": "status",
        "processed_by": "processed_by__username",
    }

    activations = activations.select_related(
        "client",
        "local",
        "processed_by",
        "created_by",
    )

    if selected_sort in sort_fields:
        sort_field = sort_fields[selected_sort]
        if selected_direction == "desc":
            sort_field = f"-{sort_field}"
        activations = activations.order_by(sort_field, "-created_at")
    else:
        activations = activations.order_by("-request_date", "-created_at")

    (
        activations,
        page_obj,
        list_query,
        page_range,
        print_all,
    ) = _paginate_records(request, activations, summary["total_entries"])

    locals = Local.objects.all().order_by("name")

    context = {
        "activations": activations,
        "locals": locals,
        "selected_start_date": selected_start_date,
        "selected_end_date": selected_end_date,
        "selected_local": selected_local,
        "selected_search": selected_search,
        "selected_sort": selected_sort,
        "selected_direction": selected_direction,
        "total_entries": summary["total_entries"],
        "total_activated": summary["total_activated"],
        "total_processing": summary["total_processing"],
        "page_obj": page_obj,
        "page_range": page_range,
        "pagination_ellipsis": Paginator.ELLIPSIS,
        "list_query": list_query,
        "print_all": print_all,
    }

    return render(request, "records/activation_list.html", context)

@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def reactivation_list(request):
    selected_local = _normalize_local_id(request.GET.get("local"))
    selected_search = request.GET.get("search", "").strip()
    selected_sort = request.GET.get("sort", "")
    selected_direction = request.GET.get("direction", "asc")

    reactivations, selected_start_date, selected_end_date = _filtered_records(
        request,
        [RequestRecord.RequestType.REACTIVATION],
    )

    summary = reactivations.aggregate(
        total_entries=Count("id"),
        total_reactivated=Count(
            "id",
            filter=Q(status=RequestRecord.Status.COMPLETED),
        ),
        total_processing=Count(
            "id",
            filter=Q(status=RequestRecord.Status.PROCESSING),
        ),
    )

    sort_fields = {
        "status": "status",
        "processed_by": "processed_by__username",
    }

    reactivations = reactivations.select_related(
        "client",
        "local",
        "processed_by",
        "created_by",
    )

    if selected_sort in sort_fields:
        sort_field = sort_fields[selected_sort]
        if selected_direction == "desc":
            sort_field = f"-{sort_field}"
        reactivations = reactivations.order_by(sort_field, "-created_at")
    else:
        reactivations = reactivations.order_by("-request_date", "-created_at")

    (
        reactivations,
        page_obj,
        list_query,
        page_range,
        print_all,
    ) = _paginate_records(request, reactivations, summary["total_entries"])

    locals = Local.objects.all().order_by("name")

    context = {
        "reactivations": reactivations,
        "locals": locals,
        "selected_start_date": selected_start_date,
        "selected_end_date": selected_end_date,
        "selected_local": selected_local,
        "selected_search": selected_search,
        "selected_sort": selected_sort,
        "selected_direction": selected_direction,
        "total_entries": summary["total_entries"],
        "total_reactivated": summary["total_reactivated"],
        "total_processing": summary["total_processing"],
        "page_obj": page_obj,
        "page_range": page_range,
        "pagination_ellipsis": Paginator.ELLIPSIS,
        "list_query": list_query,
        "print_all": print_all,
    }

    return render(request, "records/reactivation_list.html", context)


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def activation_export(request):
    return _export_records_csv(
        request,
        [RequestRecord.RequestType.ACTIVATION],
        "activation_records_google_sheets.csv",
    )

@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def reactivation_export(request):
    return _export_records_csv(
        request,
        [RequestRecord.RequestType.REACTIVATION],
        "reactivation_records_google_sheets.csv",
    )


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def reconnection_export(request):
    return _export_records_csv(
        request,
        [RequestRecord.RequestType.RECONNECTION],
        "reconnection_records_google_sheets.csv",
    )


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def change_plan_export(request):
    return _export_records_csv(
        request,
        [RequestRecord.RequestType.UPGRADE, RequestRecord.RequestType.DOWNGRADE],
        "change_plan_records_google_sheets.csv",
    )


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def disconnection_export(request):
    return _export_records_csv(
        request,
        [RequestRecord.RequestType.DISCONNECTION],
        "disconnection_records_google_sheets.csv",
    )


@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def reconnection_list(request):
    selected_local = _normalize_local_id(request.GET.get("local"))
    selected_search = request.GET.get("search", "").strip()
    selected_sort = request.GET.get("sort", "")
    selected_direction = request.GET.get("direction", "asc")

    reconnections, selected_start_date, selected_end_date = _filtered_records(
        request,
        [RequestRecord.RequestType.RECONNECTION],
    )

    summary = reconnections.aggregate(
        total_entries=Count("id"),
        total_reconnected=Count(
            "id",
            filter=Q(status=RequestRecord.Status.COMPLETED),
        ),
        total_processing=Count(
            "id",
            filter=Q(status=RequestRecord.Status.PROCESSING),
        ),
    )

    sort_fields = {
        "status": "status",
        "processed_by": "processed_by__username",
    }

    reconnections = reconnections.select_related(
        "client",
        "local",
        "processed_by",
        "created_by",
    )

    if selected_sort in sort_fields:
        sort_field = sort_fields[selected_sort]
        if selected_direction == "desc":
            sort_field = f"-{sort_field}"
        reconnections = reconnections.order_by(sort_field, "-created_at")
    else:
        reconnections = reconnections.order_by("-request_date", "-created_at")

    (
        reconnections,
        page_obj,
        list_query,
        page_range,
        print_all,
    ) = _paginate_records(request, reconnections, summary["total_entries"])

    locals = Local.objects.all().order_by("name")

    context = {
        "reconnections": reconnections,
        "locals": locals,
        "selected_start_date": selected_start_date,
        "selected_end_date": selected_end_date,
        "selected_local": selected_local,
        "selected_search": selected_search,
        "selected_sort": selected_sort,
        "selected_direction": selected_direction,
        "total_entries": summary["total_entries"],
        "total_reconnected": summary["total_reconnected"],
        "total_processing": summary["total_processing"],
        "page_obj": page_obj,
        "page_range": page_range,
        "pagination_ellipsis": Paginator.ELLIPSIS,
        "list_query": list_query,
        "print_all": print_all,
    }

    return render(request, "records/reconnection_list.html", context)

@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def settings_page(request):

    users = None
    groups = None

    if request.user.has_perm("auth.view_user"):
        users = (
            User.objects
            .prefetch_related("groups")
            .order_by("username")
        )

    if request.user.has_perm("auth.view_group"):
        groups = (
            Group.objects
            .prefetch_related("user_set")
            .order_by("name")
        )

    context = {
        "users": users,
        "groups": groups,
    }

    return render(
        request,
        "records/settings.html",
        context
    )




@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def request_list(request):

    # Handle new request
    if request.method == "POST":

        # View-only users cannot create requests
        if not request.user.has_perm("records.add_requestrecord"):
            raise PermissionDenied

        form = RequestForm(request.POST)

        if form.is_valid():
            account_number, client_name = (
                form.cleaned_data["client_entry"]
            )

            local = form.cleaned_data["local"]
            request_type = form.cleaned_data["request_type"]
            request_date = form.cleaned_data["request_date"]

            client = Client.objects.filter(
                account_number=account_number
            ).first()

            duplicate = False

            if client:
                duplicate = RequestRecord.objects.filter(
                    client=client,
                    request_type=request_type,
                    request_date=request_date,
                ).exists()

            if duplicate:
                form.add_error(
                    "client_entry",
                    "This client already has this request type "
                    "for the selected date."
                )

            else:
                if client is None:
                    client = Client.objects.create(
                        account_number=account_number,
                        client_name=client_name,
                        local=local,
                    )

                # Never rewrite an existing Client from a new request. The
                # submitted ID/name are stored on RequestRecord as a historical
                # snapshot, so a typo today cannot rename older records.
                request_record = form.save(commit=False)

                request_record.client = client
                request_record.account_number = account_number
                request_record.client_name = client_name
                request_record.created_by = request.user
                request_record.last_updated_by = request.user

                if request_record.status == RequestRecord.Status.COMPLETED:
                    request_record.processed_by = request.user
                    request_record.processed_at = timezone.now()

                request_record.save()

                _record_request_activity(
                    request_record,
                    request.user,
                    RequestActivity.Action.CREATED,
                    "Request created.",
                )

                if request_record.status == RequestRecord.Status.COMPLETED:
                    _record_request_activity(
                        request_record,
                        request.user,
                        RequestActivity.Action.COMPLETED,
                        "Request was created as Completed.",
                    )

                return redirect("request_list")

    else:
        form = RequestForm()

    # All unfinished requests stay here even after the day ends
    processing_requests = RequestRecord.objects.filter(
        status=RequestRecord.Status.PROCESSING,
    ).select_related(
        "client",
        "local",
        "created_by",
        "processed_by",
    ).order_by(
        "request_date",
        "created_at"
    )

    context = {
        "form": form,
        "processing_requests": processing_requests,
        "processing_count": processing_requests.count(),
    }
    

    return render(
        request,
        "records/request_list.html",
        context
    )


@login_required
@permission_required(
    "records.change_requestrecord",
    raise_exception=True
)



def request_edit(request, pk):

    request_record = get_object_or_404(
        RequestRecord,
        pk=pk
    )

    # Capture the persisted completion state before ModelForm validation mutates
    # the in-memory instance. This prevents an ordinary edit from stealing
    # processed_by attribution.
    previous_status = request_record.status
    previous_processed_by = request_record.processed_by
    previous_processed_at = request_record.processed_at

    if request.method == "POST":
        form = RequestForm(
            request.POST,
            instance=request_record
        )

        if form.is_valid():

            account_number, client_name = (
                form.cleaned_data["client_entry"]
            )

            local = form.cleaned_data["local"]

            client = Client.objects.filter(
                account_number=account_number
            ).first()

            if client is None:
                client = Client.objects.create(
                    account_number=account_number,
                    client_name=client_name,
                    local=local,
                )

            request_record = form.save(commit=False)
            request_record.client = client
            request_record.account_number = account_number
            request_record.client_name = client_name
            request_record.last_updated_by = request.user

            changed_summary = _request_change_summary(form)
            new_status = request_record.status

            if (
                previous_status != RequestRecord.Status.COMPLETED
                and new_status == RequestRecord.Status.COMPLETED
            ):
                # Only the Processing -> Completed transition assigns the
                # processor. Later remarks edits preserve this attribution.
                request_record.processed_by = request.user
                request_record.processed_at = timezone.now()
                audit_action = RequestActivity.Action.COMPLETED
                audit_details = "Marked request as Completed."

            elif (
                previous_status == RequestRecord.Status.COMPLETED
                and new_status == RequestRecord.Status.PROCESSING
            ):
                # The current request is no longer completed. Historical
                # completion attribution remains available in RequestActivity.
                request_record.processed_by = None
                request_record.processed_at = None
                audit_action = RequestActivity.Action.REOPENED
                audit_details = "Reopened request to Processing."

            else:
                # Status did not transition. Keep the original completion
                # attribution exactly as it was.
                request_record.processed_by = previous_processed_by
                request_record.processed_at = previous_processed_at
                audit_action = RequestActivity.Action.UPDATED
                audit_details = "Request updated."

            if changed_summary:
                audit_details += f" Changed: {changed_summary}."

            request_record.save()

            _record_request_activity(
                request_record,
                request.user,
                audit_action,
                audit_details,
            )

            return redirect("request_list")

    else:
        form = RequestForm(instance=request_record)

    activities = (
        request_record.activities
        .select_related("user")
        .order_by("-created_at", "-id")[:50]
    )

    return render(
        request,
        "records/request_form.html",
        {
            "form": form,
            "editing": True,
            "request_record": request_record,
            "activities": activities,
        }
    )

@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def change_plan_list(request):
    selected_local = _normalize_local_id(request.GET.get("local"))
    selected_search = request.GET.get("search", "").strip()
    selected_sort = request.GET.get("sort", "")
    selected_direction = request.GET.get("direction", "asc")

    change_plans, selected_start_date, selected_end_date = _filtered_records(
        request,
        [RequestRecord.RequestType.UPGRADE, RequestRecord.RequestType.DOWNGRADE],
    )

    summary = change_plans.aggregate(
        total_entries=Count("id"),
        total_upgraded=Count(
            "id",
            filter=Q(
                request_type=RequestRecord.RequestType.UPGRADE,
                status=RequestRecord.Status.COMPLETED,
            ),
        ),
        total_downgraded=Count(
            "id",
            filter=Q(
                request_type=RequestRecord.RequestType.DOWNGRADE,
                status=RequestRecord.Status.COMPLETED,
            ),
        ),
        total_processing=Count(
            "id",
            filter=Q(status=RequestRecord.Status.PROCESSING),
        ),
    )

    sort_fields = {
        "type": "request_type",
        "status": "status",
        "processed_by": "processed_by__username",
    }

    change_plans = change_plans.select_related(
        "client",
        "local",
        "processed_by",
        "created_by",
    )

    if selected_sort in sort_fields:
        sort_field = sort_fields[selected_sort]
        if selected_direction == "desc":
            sort_field = f"-{sort_field}"
        change_plans = change_plans.order_by(sort_field, "-created_at")
    else:
        change_plans = change_plans.order_by("-request_date", "-created_at")

    (
        change_plans,
        page_obj,
        list_query,
        page_range,
        print_all,
    ) = _paginate_records(request, change_plans, summary["total_entries"])

    locals = Local.objects.all().order_by("name")

    context = {
        "change_plans": change_plans,
        "locals": locals,
        "selected_start_date": selected_start_date,
        "selected_end_date": selected_end_date,
        "selected_local": selected_local,
        "selected_search": selected_search,
        "selected_sort": selected_sort,
        "selected_direction": selected_direction,
        "total_entries": summary["total_entries"],
        "total_upgraded": summary["total_upgraded"],
        "total_downgraded": summary["total_downgraded"],
        "total_processing": summary["total_processing"],
        "page_obj": page_obj,
        "page_range": page_range,
        "pagination_ellipsis": Paginator.ELLIPSIS,
        "list_query": list_query,
        "print_all": print_all,
    }

    return render(request, "records/change_plan_list.html", context)

@login_required
@permission_required(
    "records.view_requestrecord",
    raise_exception=True
)
def disconnection_list(request):
    selected_local = _normalize_local_id(request.GET.get("local"))
    selected_search = request.GET.get("search", "").strip()
    selected_sort = request.GET.get("sort", "")
    selected_direction = request.GET.get("direction", "asc")

    disconnections, selected_start_date, selected_end_date = _filtered_records(
        request,
        [RequestRecord.RequestType.DISCONNECTION],
    )

    summary = disconnections.aggregate(
        total_entries=Count("id"),
        total_disconnected=Count(
            "id",
            filter=Q(status=RequestRecord.Status.COMPLETED),
        ),
        total_processing=Count(
            "id",
            filter=Q(status=RequestRecord.Status.PROCESSING),
        ),
    )

    sort_fields = {
        "status": "status",
        "processed_by": "processed_by__username",
    }

    disconnections = disconnections.select_related(
        "client",
        "local",
        "processed_by",
        "created_by",
    )

    if selected_sort in sort_fields:
        sort_field = sort_fields[selected_sort]
        if selected_direction == "desc":
            sort_field = f"-{sort_field}"
        disconnections = disconnections.order_by(sort_field, "-created_at")
    else:
        disconnections = disconnections.order_by("-request_date", "-created_at")

    (
        disconnections,
        page_obj,
        list_query,
        page_range,
        print_all,
    ) = _paginate_records(request, disconnections, summary["total_entries"])

    locals = Local.objects.all().order_by("name")

    context = {
        "disconnections": disconnections,
        "locals": locals,
        "selected_start_date": selected_start_date,
        "selected_end_date": selected_end_date,
        "selected_local": selected_local,
        "selected_search": selected_search,
        "selected_sort": selected_sort,
        "selected_direction": selected_direction,
        "total_entries": summary["total_entries"],
        "total_disconnected": summary["total_disconnected"],
        "total_processing": summary["total_processing"],
        "page_obj": page_obj,
        "page_range": page_range,
        "pagination_ellipsis": Paginator.ELLIPSIS,
        "list_query": list_query,
        "print_all": print_all,
    }

    return render(request, "records/disconnection_list.html", context)


@login_required
@require_POST
def save_theme(request):
    theme = request.POST.get("theme", "")
    valid_themes = {value for value, _label in UserPreference.Theme.choices}

    if theme not in valid_themes:
        return JsonResponse(
            {"ok": False, "error": "Invalid theme."},
            status=400
        )

    preference, _created = UserPreference.objects.get_or_create(
        user=request.user
    )

    if preference.theme != theme:
        preference.theme = theme
        preference.save(update_fields=["theme"])

    return JsonResponse({"ok": True, "theme": theme})

@login_required
@require_POST
@permission_required("records.change_requestrecord", raise_exception=True)
def request_complete(request, pk):
    request_record = get_object_or_404(RequestRecord, pk=pk)

    # Idempotent completion: clicking Complete again on an already-completed
    # record must never replace the original processor.
    if request_record.status != RequestRecord.Status.COMPLETED:
        request_record.status = RequestRecord.Status.COMPLETED
        request_record.processed_by = request.user
        request_record.processed_at = timezone.now()
        request_record.last_updated_by = request.user
        request_record.save()

        _record_request_activity(
            request_record,
            request.user,
            RequestActivity.Action.COMPLETED,
            "Completed from the Outstanding Processing queue.",
        )

    return redirect("request_list")
