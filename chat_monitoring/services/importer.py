"""One-time (and repeatable) import of the CS 'Chat Monitoring' workbook."""

import re
from collections import Counter
from datetime import datetime, time

import types

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook

from . import normalize

SHEET_RE = re.compile(
    r"^(JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)\s+\d{4}$", re.I
)
BATCH = 2000
MAX_ERRORS = 20
MIN_AGENT_CHATS = 5  # a CS number seen fewer times than this is treated as a typo, not an agent
AGENT_GROUP = "Chat Monitoring Agent"


def real_models():
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group

    from ..models import ChatReport, ConcernType, CSProfile, Local

    return types.SimpleNamespace(
        ChatReport=ChatReport, ConcernType=ConcernType, CSProfile=CSProfile, Local=Local,
        User=get_user_model(), Group=Group,
    )


def _label(display_name, cs_number):
    return f"{display_name} {cs_number}"


def _username_for(models, name, number, taken):
    base = "".join(ch for ch in name.lower() if ch.isalnum()) or "agent"
    candidate = f"{base}{number}"
    suffix = 2
    while candidate in taken or models.User.objects.filter(username__iexact=candidate).exists():
        candidate = f"{base}{number}-{suffix}"
        suffix += 1
    taken.add(candidate)
    return candidate


def _create_agents(models, wanted, profiles, dry_run):
    """Create a CS profile (login with no usable password) for each new CS number that appears often enough.

    A manager sets the password later in Settings > CS agents. Returns the labels created.
    """
    created, taken = [], set()
    group = None if dry_run else models.Group.objects.get_or_create(name=AGENT_GROUP)[0]
    for number, names in sorted(wanted.items()):
        if number in profiles or sum(names.values()) < MIN_AGENT_CHATS:
            continue
        name = names.most_common(1)[0][0][:100]
        label = _label(name, number)
        created.append(label)
        if dry_run:
            continue
        user = models.User.objects.create(
            username=_username_for(models, name, number, taken), first_name=name[:150], password=make_password(None),
        )
        user.groups.add(group)
        profiles[number] = models.CSProfile.objects.create(user=user, cs_number=number, display_name=name)
    return created


def import_workbook(source, *, dry_run=False, models=None, create_agents=True):
    """Import every month sheet. Columns are read by position: AGENT, LOCAL, FACEBOOK NAME, CONCERN, DATE, TIME."""
    models = models or real_models()
    ChatReport, ConcernType, CSProfile, Local = models.ChatReport, models.ConcernType, models.CSProfile, models.Local
    workbook = load_workbook(source, read_only=True, data_only=True)
    locals_ = {obj.name: obj for obj in Local.objects.all()}
    concerns = {obj.name: obj for obj in ConcernType.objects.all()}
    profiles = {p.cs_number: p for p in CSProfile.objects.all()}
    summary = Counter()
    errors, new_locals, new_concerns, new_agents = [], set(), set(), []
    pending, pending_numbers, agent_seen = [], [], {}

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
            concerns[name] = ConcernType(name=name, group="other")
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
                if cs_number:
                    agent_seen.setdefault(cs_number, Counter())[label.rsplit(" ", 1)[0]] += 1
                reported_at = timezone.make_aware(datetime.combine(day, at or time(0, 0)))
                pending.append(ChatReport(
                    agent_label=label,
                    local=local_for(local_name), concern=concern_for(concern_name),
                    facebook_name=facebook, reported_at=reported_at, time_known=at is not None,
                    is_imported=True,
                ))
                pending_numbers.append(cs_number)
                if at is None:
                    summary["time_missing"] += 1

        if create_agents:
            new_agents = _create_agents(models, agent_seen, profiles, dry_run)
        for report, number in zip(pending, pending_numbers):
            profile = profiles.get(number) if number else None
            if profile:
                report.agent_id = profile.user_id
                report.agent_label = _label(profile.display_name, profile.cs_number)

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
        "new_agents": new_agents,
        "dry_run": dry_run,
    }
