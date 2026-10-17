"""Request creation, editing, completion, and audit history."""

from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from ..forms import RequestForm
from ..models import Client, RequestActivity, RequestRecord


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


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
def request_list(request):

    # Handle new request
    if request.method == "POST":
        # View-only users cannot create requests
        if not request.user.has_perm("records.add_requestrecord"):
            raise PermissionDenied

        form = RequestForm(request.POST)

        if form.is_valid():
            account_number, client_name = form.cleaned_data["client_entry"]

            local = form.cleaned_data["local"]
            request_type = form.cleaned_data["request_type"]
            request_date = form.cleaned_data["request_date"]

            client = Client.objects.filter(account_number=account_number).first()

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
                    "This client already has this request type for the selected date.",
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
    processing_requests = (
        RequestRecord.objects.filter(
            status=RequestRecord.Status.PROCESSING,
        )
        .select_related(
            "client",
            "local",
            "created_by",
            "processed_by",
        )
        .order_by("request_date", "created_at")
    )

    context = {
        "form": form,
        "processing_requests": processing_requests,
        "processing_count": processing_requests.count(),
    }

    return render(request, "records/request_list.html", context)


@login_required
@permission_required("records.change_requestrecord", raise_exception=True)
def request_edit(request, pk):

    request_record = get_object_or_404(RequestRecord, pk=pk)

    # Capture the persisted completion state before ModelForm validation mutates
    # the in-memory instance. This prevents an ordinary edit from stealing
    # processed_by attribution.
    previous_status = request_record.status
    previous_processed_by = request_record.processed_by
    previous_processed_at = request_record.processed_at

    if request.method == "POST":
        form = RequestForm(request.POST, instance=request_record)

        if form.is_valid():
            account_number, client_name = form.cleaned_data["client_entry"]

            local = form.cleaned_data["local"]

            client = Client.objects.filter(account_number=account_number).first()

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

    activities = request_record.activities.select_related("user").order_by(
        "-created_at", "-id"
    )[:50]

    return render(
        request,
        "records/request_form.html",
        {
            "form": form,
            "editing": True,
            "request_record": request_record,
            "activities": activities,
        },
    )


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
