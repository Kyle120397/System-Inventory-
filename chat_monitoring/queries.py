"""Filtering and dashboard aggregation for chat reports."""

from datetime import date, timedelta

from django.db.models import Count, Q
from django.db.models.functions import ExtractHour, TruncDate, TruncHour
from django.utils import timezone

from .models import ChatReport, ConcernType

GROUPS = {value for value, _ in ConcernType.Group.choices}


def can_manage(user):
    """Supervisors: may edit anyone's rows and manage CS accounts and lists."""
    return user.has_perm("chat_monitoring.change_csprofile")


def _parse_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def default_range():
    today = timezone.localdate()
    return today.replace(day=1), today


def apply_filters(qs, params):
    """Return (queryset, cleaned filters). Unknown or malformed values are ignored."""
    start, end = default_range()
    date_from = _parse_date(params.get("date_from")) or start
    date_to = _parse_date(params.get("date_to")) or end
    qs = qs.filter(reported_at__date__gte=date_from, reported_at__date__lte=date_to)
    cleaned = {"date_from": date_from, "date_to": date_to, "local": "", "agent": "", "group": "", "concern": "", "search": "", "name": "", "hour": "", "outage": ""}
    local = params.get("local", "")
    if local.isdigit():
        qs = qs.filter(local_id=int(local))
        cleaned["local"] = local
    elif local == "none":
        qs = qs.filter(local__isnull=True)
        cleaned["local"] = local
    concern = params.get("concern", "")
    if concern.isdigit():
        qs = qs.filter(concern_id=int(concern))
        cleaned["concern"] = concern
    group = params.get("group", "")
    if group in GROUPS:
        qs = qs.filter(concern__group=group)
        cleaned["group"] = group
    agent = params.get("agent", "").strip()
    if agent:
        qs = qs.filter(agent_label=agent)
        cleaned["agent"] = agent
    name = params.get("name", "").strip()
    if name:
        qs = qs.filter(facebook_name__iexact=name)
        cleaned["name"] = name
    hour = params.get("hour", "")
    if hour.isdigit() and int(hour) < 24:
        qs = qs.filter(time_known=True, reported_at__hour=int(hour))
        cleaned["hour"] = hour
    if params.get("outage") == "1":
        qs = qs.filter(concern__is_outage=True)
        cleaned["outage"] = "1"
    search = params.get("search", "").strip()
    if search:
        qs = qs.filter(facebook_name__icontains=search)
        cleaned["search"] = search
    return qs, cleaned


def _with_pct(rows, key="n"):
    top = max((row[key] for row in rows), default=0)
    for row in rows:
        row["pct"] = round(row[key] * 100 / top) if top else 0
    return rows


def _hour_label(h):
    return f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}"


def _hour_short(h):
    return f"{h % 12 or 12}{'a' if h < 12 else 'p'}"


def _share(n, whole):
    return round(n * 100 / whole, 1) if whole else 0


HOURS_START, HOURS_END = 7, 22
OUTAGE_ALERT_RATE = 15


def _hour_range(h):
    return f"{_hour_label(h)} to {_hour_label((h + 1) % 24)}"


MAX_DAILY_BARS = 92


def dashboard_data(qs, start=None, end=None):
    total = qs.count()
    outage_count = qs.filter(concern__is_outage=True).count()
    group_counts = {row["concern__group"]: row["n"] for row in qs.values("concern__group").annotate(n=Count("id"))}
    labels = dict(ConcernType.Group.choices)
    other_n = total - group_counts.get("network", 0) - group_counts.get("service", 0)
    by_group = [
        {"key": key, "label": labels[key], "n": n, "pct": _share(n, total)}
        for key, n in (("network", group_counts.get("network", 0)), ("service", group_counts.get("service", 0)), ("other", other_n))
    ]
    concern_rows = [
        {"id": row["concern_id"], "label": row["concern__name"] or "Not specified", "group": row["concern__group"] or "other", "n": row["n"]}
        for row in qs.values("concern_id", "concern__name", "concern__group").annotate(n=Count("id")).order_by("-n", "concern__name")
    ]
    concerns = _with_pct(concern_rows)
    by_local = _with_pct([
        {"local_id": row["local_id"], "label": row["local__name"] or "No local", "n": row["n"], "outages": row["outages"],
         "rate": _share(row["outages"], row["n"]), "alert": row["n"] and row["outages"] * 100 / row["n"] >= OUTAGE_ALERT_RATE}
        for row in qs.values("local_id", "local__name").annotate(n=Count("id"), outages=Count("id", filter=Q(concern__is_outage=True))).order_by("-n", "local__name")
    ])
    hours = {row["h"]: row["n"] for row in qs.filter(time_known=True).annotate(h=ExtractHour("reported_at")).values("h").annotate(n=Count("id"))}
    active_hours = [h for h, n in hours.items() if n]
    first_hour = min([HOURS_START] + active_hours)
    last_hour = max([HOURS_END] + active_hours)
    window = _with_pct([
        {"hour": h, "label": _hour_label(h), "short": _hour_short(h), "range": _hour_range(h), "n": hours.get(h, 0)}
        for h in range(first_hour, last_hour + 1)
    ])
    peak_hour = max(window, key=lambda row: row["n"]) if any(row["n"] for row in window) else None
    for row in window:
        row["is_peak"] = peak_hour is not None and row is peak_hour
    outside_n = sum(n for h, n in hours.items() if not first_hour <= h <= last_hour)
    hour_rows = window
    counts = {row["day"]: row["n"] for row in qs.annotate(day=TruncDate("reported_at")).values("day").annotate(n=Count("id"))}
    if counts:
        first = start or min(counts)
        last = end or max(counts)
        first = max(first, last - timedelta(days=MAX_DAILY_BARS - 1))
        days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    else:
        days = []
    daily = _with_pct([{"day": day, "n": counts.get(day, 0)} for day in days])
    top_day = max(daily, key=lambda row: row["n"]) if daily and any(row["n"] for row in daily) else None
    for index, row in enumerate(daily):
        row["is_peak"] = top_day is not None and row is top_day
        row["show_value"] = len(daily) <= 31 or row["is_peak"]
        row["new_month"] = index == 0 or row["day"].day == 1
    busiest_slot = (
        qs.filter(time_known=True).annotate(slot=TruncHour("reported_at")).values("slot")
        .annotate(n=Count("id")).order_by("-n", "-slot").first()
    )
    if busiest_slot:
        slot = timezone.localtime(busiest_slot["slot"])
        busiest_slot = {"day": slot.date(), "hour": slot.hour, "range": _hour_range(slot.hour), "n": busiest_slot["n"]}
    average = round(sum(row["n"] for row in daily) / len(daily), 1) if daily else 0
    agent_rows = _with_pct([
        {"label": row["agent_label"] or "Unassigned", "n": row["n"]}
        for row in qs.values("agent_label").annotate(n=Count("id")).order_by("-n", "agent_label")
    ])
    repeat_rows = _with_pct([
        {"label": row["facebook_name"], "n": row["n"]}
        for row in qs.exclude(facebook_name="").values("facebook_name").annotate(n=Count("id")).filter(n__gte=3).order_by("-n", "facebook_name")
    ])
    span = len(days) or ((end - start).days + 1 if start and end else 0)
    return {
        "total": total,
        "days": span,
        "per_day": round(total / span) if span else 0,
        "outage_count": outage_count,
        "outage_pct": _share(outage_count, total),
        "network_count": group_counts.get("network", 0),
        "service_count": group_counts.get("service", 0),
        "by_group": by_group,
        "concerns": concerns,
        "by_local": by_local,
        "by_agent": agent_rows,
        "repeat_names": repeat_rows,
        "hours": hour_rows,
        "hours_outside": outside_n,
        "hours_window": f"{_hour_label(first_hour)} to {_hour_label((last_hour + 1) % 24)}",
        "peak_hour": peak_hour,
        "busiest_slot": busiest_slot,
        "daily": daily,
        "top_day": top_day,
        "daily_average": average,
    }


def agent_choices():
    return list(ChatReport.objects.exclude(agent_label="").order_by("agent_label").values_list("agent_label", flat=True).distinct())
