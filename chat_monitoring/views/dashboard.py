from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render
from django.urls import reverse

from ..models import ChatReport
from ..queries import apply_filters, dashboard_data
from ._common import filter_context, remembered_params


def _report_links(filters, data):
    """Attach an All reports link to each clickable row. It keeps the dashboard's date range and filters."""
    base = {key: value for key, value in filters.items() if value}
    base["date_from"], base["date_to"] = filters["date_from"].isoformat(), filters["date_to"].isoformat()
    target = reverse("chat_monitoring:report_list")

    def link(**override):
        params = {**base, **override}
        return f"{target}?{urlencode(params)}"

    data["total_url"] = link()
    data["outage_url"] = link(outage=1)
    for row in data["concerns"]:
        row["url"] = link(concern=row["id"]) if row["id"] else None
    for row in data["by_local"]:
        row["url"] = link(local=row["local_id"] or "none")
    for row in data["by_agent"]:
        row["url"] = link(agent=row["label"]) if row["label"] != "Unassigned" else None
    for row in data["hours"]:
        row["url"] = link(hour=row["hour"]) if row["n"] else None
    slot = data["busiest_slot"]
    if slot:
        day = slot["day"].isoformat()
        slot["url"] = link(date_from=day, date_to=day, hour=slot["hour"])
    for row in data["repeat_names"]:
        row["url"] = link(name=row["label"])


@login_required
@permission_required("chat_monitoring.view_chatreport", raise_exception=True)
def dashboard(request):
    qs, filters = apply_filters(ChatReport.objects.all(), remembered_params(request, "cm_dashboard_filters"))
    data = dashboard_data(qs, filters["date_from"], filters["date_to"])
    _report_links(filters, data)
    context = {"data": data, **filter_context(filters)}
    return render(request, "chat_monitoring/dashboard.html", context)
