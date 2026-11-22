from datetime import datetime
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required, permission_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Min
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..forms import ChatReportForm
from ..models import ChatReport, ConcernType, Local
from ..services import normalize
from ._common import agent_label_for, concern_groups, editable_by

MAX_PASTE_LINES = 200
RECENT_LIMIT = 10


def _aware(day, at):
    return timezone.make_aware(datetime.combine(day, at))


@login_required
@permission_required("chat_monitoring.add_chatreport", raise_exception=True)
def log(request):
    mine = ChatReport.objects.filter(agent=request.user)
    now = timezone.localtime()
    recent = mine.select_related("local", "concern").order_by("-reported_at", "-id")[:RECENT_LIMIT]
    first = mine.aggregate(first=Min("reported_at"))["first"]
    label = agent_label_for(request.user)
    see_more = urlencode({
        "agent": label,
        "date_from": (timezone.localtime(first).date() if first else now.date()).isoformat(),
        "date_to": now.date().isoformat(),
    })
    context = {
        "today": now.date(),
        "now_time": now.strftime("%H:%M"),
        "recent": [{"obj": r, "at": timezone.localtime(r.reported_at)} for r in recent],
        "can_delete": request.user.has_perm("chat_monitoring.change_chatreport"),
        "see_more_url": f"{reverse('chat_monitoring:report_list')}?{see_more}",
        "locals": Local.objects.filter(is_active=True),
        "concern_groups": concern_groups(),
        "agent_label": label,
    }
    return render(request, "chat_monitoring/log.html", context)


@login_required
@permission_required("chat_monitoring.add_chatreport", raise_exception=True)
@require_POST
def row_save(request):
    form = ChatReportForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"ok": False, "errors": form.errors.get_json_data()}, status=400)
    data = form.cleaned_data
    reported_at = _aware(data["date"], data["time"])
    pk = request.POST.get("id", "")
    with transaction.atomic():
        if pk.isdigit():
            report = get_object_or_404(ChatReport.objects.select_for_update(), pk=int(pk))
            if not editable_by(request.user, report):
                return HttpResponseForbidden("You can only edit your own chats.")
            if not request.user.has_perm("chat_monitoring.change_chatreport"):
                return HttpResponseForbidden("You can't edit saved chats.")
        else:
            report = ChatReport(agent=request.user, agent_label=agent_label_for(request.user))
        report.local, report.concern = data["local"], data["concern"]
        report.facebook_name, report.remarks = data["facebook_name"], data["remarks"]
        report.reported_at, report.time_known = reported_at, True
        report.save()
    messages.success(request, "Chat logged.")
    return JsonResponse({"ok": True, "id": report.pk})


@login_required
@permission_required("chat_monitoring.change_chatreport", raise_exception=True)
@require_POST
def row_delete(request, pk):
    report = get_object_or_404(ChatReport, pk=pk)
    if not editable_by(request.user, report):
        return HttpResponseForbidden("You can only delete your own chats.")
    report.delete()
    return JsonResponse({"ok": True})


@login_required
@permission_required("chat_monitoring.add_chatreport", raise_exception=True)
@require_POST
def row_paste(request):
    """Create rows from text copied out of Excel. Columns: Local, Facebook Name, Concern, Date, Time."""
    lines = [line for line in request.POST.get("text", "").splitlines() if line.strip()]
    if len(lines) > MAX_PASTE_LINES:
        return JsonResponse({"ok": False, "errors": [f"Paste at most {MAX_PASTE_LINES} rows at a time."]}, status=400)
    locals_ = {obj.name: obj for obj in Local.objects.filter(is_active=True)}
    concerns = {obj.name: obj for obj in ConcernType.objects.filter(is_active=True)}
    label = agent_label_for(request.user)
    now = timezone.localtime()
    created, errors = [], []
    for number, line in enumerate(lines, start=1):
        cells = [c.strip() for c in line.split("\t")]
        cells += [""] * (5 - len(cells))
        local_raw, fb, concern_raw, date_raw, time_raw = cells[:5]
        local_name, _ = normalize.normalize_local(local_raw)
        concern_name, _ = normalize.normalize_concern(concern_raw)
        local = locals_.get(local_name) if local_name else None
        concern = concerns.get(concern_name)
        if local_name and local is None:
            errors.append(f"Row {number}: unknown local '{local_raw}'.")
            continue
        if concern is None:
            errors.append(f"Row {number}: unknown concern '{concern_raw}'.")
            continue
        day = normalize.parse_date(date_raw) if date_raw else now.date()
        at = normalize.parse_time(time_raw) if time_raw else now.time().replace(microsecond=0)
        if day is None or at is None:
            errors.append(f"Row {number}: unreadable date or time.")
            continue
        created.append(ChatReport(
            agent=request.user, agent_label=label, local=local, concern=concern,
            facebook_name=normalize.clean_text(fb, 200), reported_at=_aware(day, at),
        ))
    if errors:
        return JsonResponse({"ok": False, "errors": errors[:10]}, status=400)
    ChatReport.objects.bulk_create(created)
    return JsonResponse({"ok": True, "created": len(created)})
