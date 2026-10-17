"""Google Sheets-compatible CSV exports."""

import csv
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse
from core.utils import csv_safe
from ..models import RequestRecord
from .filters import _filtered_records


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
        writer.writerow(
            [
                csv_safe(f"{record.account_number} - {record.client_name}"),
                formatted_date,
                csv_safe(record.local.name),
                status,
                csv_safe(record.remarks),
            ]
        )
    return response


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
