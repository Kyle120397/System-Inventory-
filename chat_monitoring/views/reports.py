from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from datetime import datetime

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from openpyxl import Workbook

from core.utils import csv_safe

from ..forms import ChatReportForm
from ..models import ChatReport, ConcernType, Local
from ..queries import _hour_range, apply_filters
from ._common import concern_groups, editable_by, filter_context, remembered_params

REPORTS_PER_PAGE = 25
EXPORT_LIMIT = 100000


def _without(query, key):
    copy = query.copy()
    copy.pop(key, None)
    return copy.urlencode()


def _filtered(request, remember=True):
    qs = ChatReport.objects.select_related("local", "concern")
    params = remembered_params(request, "cm_report_filters") if remember else request.GET
    return apply_filters(qs, params), params


@login_required
@permission_required("chat_monitoring.view_chatreport", raise_exception=True)
def report_list(request):
    (qs, filters), params = _filtered(request)
    can_change = request.user.has_perm("chat_monitoring.change_chatreport")
    paginator = Paginator(qs, REPORTS_PER_PAGE)
    page = paginator.get_page(request.GET.get("page"))
    query = params.copy()
    query.pop("page", None)
    query.pop("reset", None)
    context = {
        "page_obj": page,
        "page_range": paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1),
        "pagination_ellipsis": paginator.ELLIPSIS,
        "list_query": query.urlencode(),
        "export_query": query.urlencode(),
        "clear_name_query": _without(query, "name"),
        "clear_outage_query": _without(query, "outage"),
        "clear_hour_query": _without(query, "hour"),
        "hour_label": _hour_range(int(filters["hour"])) if filters["hour"] else "",
        "reports": [
            {"obj": r, "at": timezone.localtime(r.reported_at), "can_edit": can_change and editable_by(request.user, r)}
            for r in page.object_list
        ],
        "can_change": can_change,
        **filter_context(filters),
    }
    return render(request, "chat_monitoring/report_list.html", context)


@login_required
@permission_required("chat_monitoring.view_chatreport", raise_exception=True)
def report_export(request):
    (qs, filters), _ = _filtered(request, remember=False)
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Chat reports")
    sheet.append(["AGENT", "LOCAL", "FACEBOOK NAME", "CONCERN", "GROUP", "DATE", "TIME", "REMARKS"])
    for report in qs[:EXPORT_LIMIT]:
        at = timezone.localtime(report.reported_at)
        sheet.append([
            csv_safe(report.agent_label),
            csv_safe(report.local.name if report.local else ""),
            csv_safe(report.facebook_name),
            csv_safe(report.concern.name if report.concern else ""),
            report.concern.get_group_display() if report.concern else "",
            at.date(),
            at.time().replace(tzinfo=None) if report.time_known else None,
            csv_safe(report.remarks),
        ])
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="chat-reports-{filters["date_from"]}-{filters["date_to"]}.xlsx"'
    workbook.save(response)
    return response



@login_required
@permission_required("chat_monitoring.change_chatreport", raise_exception=True)
def report_edit(request, pk):
    with transaction.atomic():
        report = get_object_or_404(ChatReport.objects.select_for_update(), pk=pk)
        if not editable_by(request.user, report):
            return HttpResponseForbidden("You can only edit your own chats.")
        at = timezone.localtime(report.reported_at)
        if request.method == "POST":
            form = ChatReportForm(request.POST)
            if form.is_valid():
                data = form.cleaned_data
                report.local, report.concern = data["local"], data["concern"]
                report.facebook_name, report.remarks = data["facebook_name"], data["remarks"]
                report.reported_at = timezone.make_aware(datetime.combine(data["date"], data["time"]))
                report.time_known = True
                report.save()
                messages.success(request, "Chat updated.")
                return redirect("chat_monitoring:report_list")
        else:
            form = ChatReportForm(initial={
                "local": report.local_id, "concern": report.concern_id, "facebook_name": report.facebook_name,
                "date": at.date(), "time": at.strftime("%H:%M") if report.time_known else "", "remarks": report.remarks,
            })
    return render(request, "chat_monitoring/report_edit.html", {
        "form": form, "report": report,
        "selected_concern": ConcernType.objects.filter(pk=str(form["concern"].value() or "")).first() if str(form["concern"].value() or "").isdigit() else None, "locals": Local.objects.filter(is_active=True),
        "concern_groups": concern_groups(),
    })
