"""Request creation, viewing, editing, completion, and audit history."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_cache_control
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from ..forms import RequestCompletionForm, RequestForm
from ..models import Client, RequestActivity, RequestRecord
from .dialogs import (
    is_dialog_request,
    render_dialog,
    return_location,
    saved_dialog_response,
)


def _request_change_summary(form):
    labels = {
        "client_entry": "Client / Account",
        "request_type": "Request Type",
        "request_date": "Date",
        "local": "Local",
        "status": "Status",
        "remarks": "Remarks",
    }
    return ", ".join(labels.get(name, name) for name in form.changed_data)


def _record_request_activity(request_record, user, action, details=""):
    RequestActivity.objects.create(
        request_record=request_record,
        user=user,
        action=action,
        details=details,
    )


def _change_details(summary, previous_remarks, current_remarks):
    """Keep the field list short and preserve the full text of changed remarks."""
    details = f"Changed: {summary}"
    if previous_remarks != current_remarks:
        details += (
            f"\nBefore: {previous_remarks or '(none)'}"
            f"\nAfter: {current_remarks or '(cleared)'}"
        )
    return details


def _request_client(form):
    account_number, client_name = form.cleaned_data["client_entry"]
    # Existing Client identity never changes through a historical request edit.
    client, _created = Client.objects.get_or_create(
        account_number=account_number,
        defaults={"client_name": client_name, "local": form.cleaned_data["local"]},
    )
    return client, account_number, client_name


def _create_request(form, user):
    with transaction.atomic():
        client, account_number, client_name = _request_client(form)
        record = form.save(commit=False)
        record.client = client
        record.account_number = account_number
        record.client_name = client_name
        record.created_by = user
        record.last_updated_by = user
        if record.status == RequestRecord.Status.COMPLETED:
            record.processed_by = user
            record.processed_at = timezone.now()
        record.save()
        details = "Request created."
        if record.remarks:
            details += f"\nRemarks: {record.remarks}"
        _record_request_activity(record, user, RequestActivity.Action.CREATED, details)
        if record.status == RequestRecord.Status.COMPLETED:
            _record_request_activity(
                record,
                user,
                RequestActivity.Action.COMPLETED,
                "Request was created as Completed.",
            )
    return record


def _created_response(request, form):
    _create_request(form, request.user)
    if is_dialog_request(request):
        repeat_form = None
        if request.POST.get("save_action") == "another":
            # Keep the repetitive choices; the next account and remarks start blank.
            repeat_form = RequestForm(
                initial={
                    name: form.cleaned_data[name]
                    for name in ("request_type", "request_date", "local", "status")
                }
            )
        return saved_dialog_response(request, "Request saved.", repeat_form)
    messages.success(request, "Request saved.")
    return redirect(return_location(request))


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
@require_http_methods(["GET", "POST"])
def request_list(request):
    # Inline Entry: Keep repeated choices in this browser session.
    defaults = request.session.get("records_request_entry_defaults", {})
    form = RequestForm(
        request.POST if request.method == "POST" else None,
        initial=defaults,
        auto_id="request_entry_%s",
    )
    if request.method == "POST":
        if not request.user.has_perm("records.add_requestrecord"):
            raise PermissionDenied
        if form.is_valid():
            if request.POST.get("inline_entry") == "1":
                _create_request(form, request.user)
                request.session["records_request_entry_defaults"] = {
                    "request_type": form.cleaned_data["request_type"],
                    "request_date": form.cleaned_data["request_date"].isoformat(),
                    "local": form.cleaned_data["local"].pk,
                    "status": form.cleaned_data["status"],
                }
                messages.success(request, "Request saved. Ready for the next client.")
                return redirect(reverse("request_list") + "?entry=ready#request-entry")
            # Retain the previous POST contract for bookmarked forms/integrations.
            return _created_response(request, form)
        if is_dialog_request(request):
            return render_dialog(request, "form", form=form, creating=True, status=422)

    processing_requests = (
        RequestRecord.objects.filter(status=RequestRecord.Status.PROCESSING)
        .select_related("client", "local", "created_by", "processed_by")
        .order_by("request_date", "created_at")
    )
    return render(
        request,
        "records/request_list.html",
        {
            "entry_form": form,
            "entry_ready": request.GET.get("entry") == "ready",
            "processing_requests": processing_requests,
            "processing_count": processing_requests.count(),
        },
    )


@login_required
@permission_required(
    ("records.view_requestrecord", "records.add_requestrecord"), raise_exception=True
)
@require_http_methods(["GET", "POST"])
def request_new(request):
    if request.method == "POST":
        form = RequestForm(request.POST)
        if form.is_valid():
            return _created_response(request, form)
    else:
        initial = {}
        if request.GET.get("request_type") in RequestRecord.RequestType.values:
            initial["request_type"] = request.GET["request_type"]
        form = RequestForm(initial=initial)
    return render_dialog(
        request,
        "form",
        form=form,
        creating=True,
        status=422 if form.is_bound and is_dialog_request(request) else 200,
    )


@login_required
@permission_required("records.view_requestrecord", raise_exception=True)
@require_GET
def request_detail(request, pk):
    record = get_object_or_404(
        RequestRecord.objects.select_related(
            "local", "created_by", "processed_by", "last_updated_by"
        ),
        pk=pk,
    )
    return render_dialog(request, "detail", record=record)


@login_required
@permission_required("records.change_requestrecord", raise_exception=True)
@require_http_methods(["GET", "POST"])
def request_edit(request, pk):
    with transaction.atomic():
        records = RequestRecord.objects.all()
        if request.method == "POST":
            records = records.select_for_update()
        record = get_object_or_404(records, pk=pk)
        previous_status = record.status
        previous_processed_by = record.processed_by
        previous_processed_at = record.processed_at
        # ModelForm validation changes its instance; capture remarks first.
        previous_remarks = record.remarks
        form = RequestForm(
            request.POST if request.method == "POST" else None, instance=record
        )
        if request.method == "POST" and form.is_valid():
            if not form.changed_data:
                if is_dialog_request(request):
                    return saved_dialog_response(request, "No changes to save.")
                messages.info(request, "No changes to save.")
                return redirect(return_location(request))
            client, account_number, client_name = _request_client(form)
            record = form.save(commit=False)
            record.client = client
            record.account_number = account_number
            record.client_name = client_name
            record.last_updated_by = request.user
            changed_summary = _request_change_summary(form)
            if (
                previous_status != RequestRecord.Status.COMPLETED
                and record.status == RequestRecord.Status.COMPLETED
            ):
                record.processed_by = request.user
                record.processed_at = timezone.now()
                action = RequestActivity.Action.COMPLETED
            elif (
                previous_status == RequestRecord.Status.COMPLETED
                and record.status == RequestRecord.Status.PROCESSING
            ):
                record.processed_by = None
                record.processed_at = None
                action = RequestActivity.Action.REOPENED
            else:
                record.processed_by = previous_processed_by
                record.processed_at = previous_processed_at
                action = RequestActivity.Action.UPDATED
            details = _change_details(changed_summary, previous_remarks, record.remarks)
            record.save()
            _record_request_activity(record, request.user, action, details)
            if is_dialog_request(request):
                return saved_dialog_response(request, "Changes saved.")
            messages.success(request, "Changes saved.")
            return redirect(return_location(request))
        if request.method == "POST":
            record.refresh_from_db()
    return render_dialog(
        request,
        "form",
        record=record,
        form=form,
        creating=False,
        status=422 if form.is_bound and is_dialog_request(request) else 200,
    )


@login_required
@permission_required("records.change_requestrecord", raise_exception=True)
@require_GET
def request_complete_confirm(request, pk):
    # Compatibility for old bookmarks: GET only displays details, never completes.
    record = get_object_or_404(RequestRecord.objects.select_related("local"), pk=pk)
    return render_dialog(request, "detail", record=record)


@login_required
@require_POST
@permission_required("records.change_requestrecord", raise_exception=True)
def request_complete(request, pk):
    with transaction.atomic():
        record = get_object_or_404(RequestRecord.objects.select_for_update(), pk=pk)
        # A repeated submission never changes the processor or adds a note twice.
        if record.status == RequestRecord.Status.COMPLETED:
            message = "This request is already completed."
        else:
            form = RequestCompletionForm(request.POST)
            if not form.is_valid():
                message = " ".join(str(error) for errors in form.errors.values() for error in errors)
                if is_dialog_request(request):
                    response = JsonResponse({"saved": False, "message": message}, status=422)
                    response["X-Records-Dialog"] = "1"
                    patch_cache_control(response, no_store=True, private=True)
                    return response
                messages.error(request, message)
                return redirect(return_location(request))
            note = form.cleaned_data["completion_note"]
            previous_remarks = record.remarks
            if note:
                record.remarks = "\n".join(
                    part for part in (record.remarks, note) if part
                )
            record.status = RequestRecord.Status.COMPLETED
            record.processed_by = request.user
            record.processed_at = timezone.now()
            record.last_updated_by = request.user
            record.save()
            details = _change_details(
                "Status, Remarks" if note else "Status", previous_remarks, record.remarks
            )
            _record_request_activity(
                record, request.user, RequestActivity.Action.COMPLETED, details
            )
            message = "Request completed."
    if is_dialog_request(request):
        return saved_dialog_response(request, message)
    messages.success(request, message)
    return redirect(return_location(request))
