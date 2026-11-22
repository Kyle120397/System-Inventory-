from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from openpyxl import Workbook

from core.utils import csv_safe

from ..models import ChatReport
from ..queries import apply_filters
from ._common import filter_context, remembered_params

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
        "reports": [
            {"obj": r, "at": timezone.localtime(r.reported_at)} for r in page.object_list
        ],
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
