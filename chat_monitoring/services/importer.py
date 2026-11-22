"""One-time (and repeatable) import of the CS 'Chat Monitoring' workbook."""

import re
from collections import Counter
from datetime import datetime, time

from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook

from ..models import ChatReport, ConcernType, CSProfile, Local
from . import normalize

SHEET_RE = re.compile(
    r"^(JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)\s+\d{4}$", re.I
)
BATCH = 2000
MAX_ERRORS = 20


def import_workbook(source, *, dry_run=False):
    """Import every month sheet. Columns are read by position: AGENT, LOCAL, FACEBOOK NAME, CONCERN, DATE, TIME."""
    workbook = load_workbook(source, read_only=True, data_only=True)
    locals_ = {obj.name: obj for obj in Local.objects.all()}
    concerns = {obj.name: obj for obj in ConcernType.objects.all()}
    profiles = {p.cs_number: p for p in CSProfile.objects.select_related("user")}
    summary = Counter()
    errors, new_locals, new_concerns = [], set(), set()
    pending = []

    def local_for(name):
        if not name:
            return None
        if name not in locals_:
            new_locals.add(name)
            locals_[name] = Local(name=name)
            if not dry_run:
                locals_[name].save()
        return locals_[name]

    def concern_for(name):
        if not name:
            return None
        if name not in concerns:
            new_concerns.add(name)
            concerns[name] = ConcernType(name=name, group=ConcernType.Group.OTHER)
            if not dry_run:
                concerns[name].save()
        return concerns[name]

    def note(sheet, number, reason):
        summary["skipped"] += 1
        if len(errors) < MAX_ERRORS:
            errors.append(f"{sheet} row {number}: {reason}")

    with transaction.atomic():
        for sheet in workbook.worksheets:
            if not SHEET_RE.match(sheet.title.strip()):
                continue
            summary["sheets"] += 1
            for number, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
                cells = list(row[:6]) + [None] * (6 - len(row[:6]))
                agent_raw, local_raw, fb_raw, concern_raw, date_raw, time_raw = cells
                local_name, local_known = normalize.normalize_local(local_raw)
                concern_name, _ = normalize.normalize_concern(concern_raw)
                if not local_known:
                    moved, moved_known = normalize.normalize_concern(local_raw)
                    if moved_known and moved:
                        concern_name, local_name = concern_name or moved, ""
                facebook = normalize.clean_text(fb_raw, 200)
                if not (local_name or facebook or concern_name):
                    summary["blank"] += 1
                    continue
                if isinstance(date_raw, time) and not isinstance(date_raw, datetime):
                    note(sheet.title, number, "time found in the DATE column")
                    continue
                day = normalize.parse_date(date_raw)
                if day is None:
                    note(sheet.title, number, "no readable date")
                    continue
                at = normalize.parse_time(time_raw)
                label, cs_number = normalize.parse_agent(agent_raw)
                profile = profiles.get(cs_number) if cs_number else None
                if profile:
                    label = profile.label
                reported_at = timezone.make_aware(datetime.combine(day, at or time(0, 0)))
                pending.append(ChatReport(
                    agent=profile.user if profile else None, agent_label=label,
                    local=local_for(local_name), concern=concern_for(concern_name),
                    facebook_name=facebook, reported_at=reported_at, time_known=at is not None,
                    is_imported=True,
                ))
                if at is None:
                    summary["time_missing"] += 1

        existing = Counter()
        if pending:
            low = min(r.reported_at for r in pending)
            high = max(r.reported_at for r in pending)
            existing = Counter(
                ChatReport.objects.filter(is_imported=True, reported_at__gte=low, reported_at__lte=high)
                .values_list("agent_label", "facebook_name", "reported_at")
            )
        fresh = []
        for report in pending:
            ident = (report.agent_label, report.facebook_name, report.reported_at)
            # Match against rows already saved, one for one, so identical chats
            # inside the same file are kept but a re-upload adds nothing.
            if existing[ident] > 0:
                existing[ident] -= 1
                summary["duplicates"] += 1
                continue
            fresh.append(report)
        summary["created"] = len(fresh)
        if not dry_run:
            ChatReport.objects.bulk_create(fresh, batch_size=BATCH)
        else:
            transaction.set_rollback(True)
    workbook.close()
    return {
        **summary,
        "errors": errors,
        "new_locals": sorted(new_locals),
        "new_concerns": sorted(new_concerns),
        "dry_run": dry_run,
    }
