"""Add chats pasted from Excel, skipping any that already exist."""

from datetime import datetime, time

from django.db import transaction
from django.utils import timezone

from ..models import ChatReport, ConcernType, CSProfile, Local
from . import normalize

MAX_ROWS = 2000
MAX_ERRORS = 20


def _key(name, local_id, reported_at):
    return (" ".join((name or "").split()).casefold(), local_id, reported_at)


def paste_reports(text, user, agent_label, *, dry_run=False):
    """Columns: Agent, Local, Facebook Name, Concern, Date, Time (tab separated, as copied from Excel).

    Agent is a label such as "Vernize 212". A manager (change_csprofile) may paste rows for any
    existing CS agent; everyone else may only paste rows for their own agent label. A blank agent
    cell means the person pasting. An unknown CS number rejects the row.

    A row is a duplicate when the Facebook name, local, date and time match a saved chat
    or an earlier pasted row. Only the unique rows are created.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    if lines and "facebook" in lines[0].lower():
        lines = lines[1:]
    result = {"created": 0, "duplicates": 0, "errors": [], "skipped": 0, "dry_run": dry_run, "rows": len(lines)}
    if len(lines) > MAX_ROWS:
        result["errors"].append(f"Paste at most {MAX_ROWS} rows at a time.")
        return result
    locals_ = {obj.name: obj for obj in Local.objects.filter(is_active=True)}
    concerns = {obj.name: obj for obj in ConcernType.objects.filter(is_active=True)}
    manager = user.has_perm("chat_monitoring.change_csprofile")
    profiles = {p.cs_number: p for p in CSProfile.objects.select_related("user")} if manager else {}
    own_number = normalize.parse_agent(agent_label)[1]
    parsed = []

    def fail(number, reason):
        result["skipped"] += 1
        if len(result["errors"]) < MAX_ERRORS:
            result["errors"].append(f"Row {number}: {reason}")

    for number, line in enumerate(lines, start=1):
        cells = [c.strip() for c in line.split("\t")]
        cells += [""] * (6 - len(cells))
        agent_raw, local_raw, fb, concern_raw, date_raw, time_raw = cells[:6]
        row_user, row_label = user, agent_label
        if agent_raw:
            label, cs_number = normalize.parse_agent(agent_raw)
            if manager:
                profile = profiles.get(cs_number) if cs_number else None
                if profile is None:
                    fail(number, f"unknown agent '{agent_raw}'.")
                    continue
                row_user, row_label = profile.user, profile.label
            elif cs_number != own_number or (own_number is None and label != agent_label):
                fail(number, f"you can only paste your own chats, not '{agent_raw}'.")
                continue
        local_name, _ = normalize.normalize_local(local_raw)
        concern_name, _ = normalize.normalize_concern(concern_raw)
        local = locals_.get(local_name) if local_name else None
        concern = concerns.get(concern_name) if concern_name else None
        if local_name and local is None:
            fail(number, f"unknown local '{local_raw}'.")
        elif concern is None:
            fail(number, f"unknown concern '{concern_raw}'.")
        else:
            day = normalize.parse_date(date_raw) if date_raw else None
            at = normalize.parse_time(time_raw) if time_raw else None
            if day is None:
                fail(number, "unreadable or missing date.")
                continue
            reported_at = timezone.make_aware(datetime.combine(day, at or time(0, 0)))
            parsed.append(ChatReport(
                agent=row_user, agent_label=row_label, local=local, concern=concern,
                facebook_name=normalize.clean_text(fb, 200), reported_at=reported_at, time_known=at is not None,
            ))
    if not parsed:
        return result
    seen = {
        _key(*row) for row in ChatReport.objects.filter(
            reported_at__gte=min(r.reported_at for r in parsed),
            reported_at__lte=max(r.reported_at for r in parsed),
        ).values_list("facebook_name", "local_id", "reported_at")
    }
    fresh = []
    for report in parsed:
        ident = _key(report.facebook_name, report.local_id, report.reported_at)
        if ident in seen:
            result["duplicates"] += 1
            continue
        seen.add(ident)
        fresh.append(report)
    result["created"] = len(fresh)
    if not dry_run:
        with transaction.atomic():
            ChatReport.objects.bulk_create(fresh)
    return result