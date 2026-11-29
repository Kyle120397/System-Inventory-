"""Week view data: shift styles, daily counts and per-day coverage timelines.

Everything here is computed from StaffMember, ShiftType and ShiftAssignment.
Counts describe the planned schedule only; nothing here tracks attendance.
"""

from datetime import time, timedelta
from types import SimpleNamespace

from django.utils import timezone

from .models import ShiftAssignment, ShiftType, StaffMember

STANDARD_START = time(8, 0)
STANDARD_END = time(17, 0)

# Style key -> (legend label, solid colour used for timeline bars)
STYLE_INFO = {
    "standard": ("Standard day", "#5b6573"),
    "early": ("Early", "#2e7d5b"),
    "mid": ("Mid", "#1f77a6"),
    "late": ("Late", "#6b4bc0"),
    "night": ("Night", "#2b2f6b"),
}

SCHEDULED_CATEGORIES = {ShiftType.Category.WORK, ShiftType.Category.REMOTE}


def _hours(value):
    return value.hour + value.minute / 60


def _short_date(value):
    return f"{value:%b} {value.day}"


def _clock(hours):
    """6.5 -> '6:30am', 24 -> '12am'."""
    whole = int(hours) % 24
    minutes = round((hours - int(hours)) * 60)
    suffix = "am" if whole < 12 else "pm"
    shown = whole % 12 or 12
    return f"{shown}:{minutes:02d}{suffix}" if minutes else f"{shown}{suffix}"


def initials(name):
    parts = name.split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return name[:2].upper() or "?"


def week_start_for(value):
    return value - timedelta(days=value.weekday())


def effective_shift(assignment):
    """The shift to show for a day. A "Custom" day acts as a work shift with the day's own hours."""
    shift = assignment.shift_type
    if not assignment.is_custom:
        return shift
    return SimpleNamespace(
        id=shift.id, code=shift.code, category=shift.category, label=assignment.label,
        start_time=assignment.custom_start, end_time=assignment.custom_end, is_custom=True,
    )


def is_timed(shift):
    return (
        shift.category == ShiftType.Category.WORK
        and shift.start_time is not None
        and shift.end_time is not None
    )


def is_overnight(shift):
    return is_timed(shift) and shift.end_time <= shift.start_time


def shift_style(shift):
    """Visual style key for a shift type, from its category and hours."""
    if shift.category == ShiftType.Category.REST:
        return "rest"
    if shift.category == ShiftType.Category.LEAVE:
        return "leave"
    if shift.category == ShiftType.Category.ABSENT:
        return "absent"
    if shift.category == ShiftType.Category.REMOTE:
        return "remote"
    if not is_timed(shift):
        return "extra"  # working code without fixed hours, e.g. RDOT
    if is_overnight(shift):
        return "night"
    if shift.start_time == STANDARD_START and shift.end_time == STANDARD_END:
        return "standard"
    if shift.start_time < STANDARD_START:
        return "early"
    if shift.start_time >= time(12, 0):
        return "late"
    return "mid"


def shift_kind_name(shift):
    """Short legend name for a shift type: Early, Late, Rest day, Leave..."""
    style = shift_style(shift)
    if style in STYLE_INFO:
        return STYLE_INFO[style][0]
    return {
        "rest": "Rest day",
        "leave": "Leave",
        "absent": "Absent",
        "remote": "Remote",
        "extra": "No fixed hours",
    }[style]


def shift_text(shift):
    if shift.category == ShiftType.Category.REST:
        return "off"
    if is_timed(shift):
        return f"{_clock(_hours(shift.start_time))}–{_clock(_hours(shift.end_time))}"
    return shift.label


def bar_segments(shift):
    """Where a timed shift sits in the 24-hour day, as left/width percentages."""
    if not is_timed(shift):
        return []
    start, end = _hours(shift.start_time), _hours(shift.end_time)
    pct = lambda hours: round(hours / 24 * 100, 3)
    if end > start:
        return [{"left": pct(start), "width": pct(end - start)}]
    segments = []
    if end > 0:
        segments.append({"left": 0, "width": pct(end)})
    segments.append({"left": pct(start), "width": pct(24 - start)})
    return segments


def _cell(shift, notes=""):
    style = shift_style(shift)
    label = shift_text(shift)
    sr_label = {
        "rest": "Rest day",
        "leave": f"Leave: {shift.label}",
        "absent": "Absent",
        "remote": "Remote",
        "extra": shift.label,
    }.get(style, f"{STYLE_INFO.get(style, ('Shift',))[0]} shift {label}")
    return {
        "style": style,
        "label": label,
        "sr_label": sr_label,
        "segments": bar_segments(shift),
        "notes": notes,
    }


def _timeline_for(day, members, assignments, now):
    previous = day - timedelta(days=1)
    rows, no_fixed, off, leave, absent, unscheduled = [], [], [], [], [], []

    for member in members:
        bars = []
        carried = assignments.get((member.id, previous))
        if carried and is_overnight(effective_shift(carried)):
            end = _hours(effective_shift(carried).end_time)
            bars.append({
                "start": 0,
                "end": end,
                "label": f"From {_short_date(previous)} · until {_clock(end)}",
                "style": "night",
            })

        current = assignments.get((member.id, day))
        if current:
            shift = effective_shift(current)
            if is_timed(shift):
                start, end = _hours(shift.start_time), _hours(shift.end_time)
                if is_overnight(shift):
                    bars.append({"start": start, "end": 24, "label": f"{_clock(start)}→", "style": "night"})
                else:
                    bars.append({"start": start, "end": end, "label": shift_text(shift), "style": shift_style(shift)})
            elif shift.category in SCHEDULED_CATEGORIES:
                no_fixed.append(f"{member.name} ({shift.label})")
            elif shift.category == ShiftType.Category.REST:
                off.append(member.name)
            elif shift.category == ShiftType.Category.LEAVE:
                leave.append(f"{member.name} ({shift.label})")
            elif shift.category == ShiftType.Category.ABSENT:
                absent.append(member.name)
        elif not bars:
            unscheduled.append(member.name)

        if bars:
            for bar in bars:
                bar["left"] = round(bar["start"] / 24 * 100, 3)
                bar["width"] = round((bar["end"] - bar["start"]) / 24 * 100, 3)
                bar["color"] = STYLE_INFO[bar["style"]][1]
            rows.append({"member": member, "initials": initials(member.name), "bars": bars})

    now_pct = None
    now_label = ""
    if day == now.date():
        current_hours = now.hour + now.minute / 60
        now_pct = round(current_hours / 24 * 100, 3)
        now_label = _clock(round(current_hours * 60) / 60)

    return {
        "rows": rows,
        "no_fixed": no_fixed,
        "off": off,
        "leave": leave,
        "absent": absent,
        "unscheduled": unscheduled,
        "now_pct": now_pct,
        "now_label": now_label,
    }


def build_week(selected_day, now=None):
    now = now or timezone.localtime()
    week_start = week_start_for(selected_day)
    days = [week_start + timedelta(days=offset) for offset in range(7)]
    today = now.date()

    members = list(
        StaffMember.objects.filter(is_active=True)
        .select_related("team")
        .order_by("team__display_order", "display_order", "name")
    )
    # One extra day before Monday so an overnight shift from Sunday carries in.
    assignments = {
        (item.staff_member_id, item.date): item
        for item in ShiftAssignment.objects.filter(
            staff_member__in=members,
            date__range=(week_start - timedelta(days=1), days[-1]),
        ).select_related("shift_type")
    }

    groups, current = [], None
    for member in members:
        if current is None or current["team"].id != member.team_id:
            current = {"team": member.team, "rows": []}
            groups.append(current)
        cells = []
        for day in days:
            assignment = assignments.get((member.id, day))
            cell = _cell(effective_shift(assignment), assignment.notes) if assignment else None
            cells.append({"date": day, "cell": cell})
        current["rows"].append({
            "member": member,
            "cells": cells,
            "has_shifts": any(item["cell"] for item in cells),
            "initials": initials(member.name),
        })

    day_info = []
    for day in days:
        planned = [assignments.get((member.id, day)) for member in members]
        planned = [item for item in planned if item]
        category = lambda value: sum(1 for item in planned if item.shift_type.category == value)
        day_info.append({
            "date": day,
            "iso": day.isoformat(),
            "is_today": day == today,
            "is_selected": day == selected_day,
            "is_weekend": day.weekday() >= 5,
            "scheduled": sum(1 for item in planned if item.shift_type.category in SCHEDULED_CATEGORIES),
            "rest": category(ShiftType.Category.REST),
            "leave": category(ShiftType.Category.LEAVE),
            "absent": category(ShiftType.Category.ABSENT),
            "timeline": _timeline_for(day, members, assignments, now),
        })

    end = days[-1]
    if week_start.year != end.year:
        range_label = f"{week_start:%b} {week_start.day}, {week_start.year} – {end:%b} {end.day}, {end.year}"
    elif week_start.month != end.month:
        range_label = f"{week_start:%b} {week_start.day} – {end:%b} {end.day}, {end.year}"
    else:
        range_label = f"{week_start:%b} {week_start.day} – {end.day}, {end.year}"

    return {
        "week_days": day_info,
        "week_groups": groups,
        "week_start": week_start,
        "week_range_label": range_label,
        "previous_week": (week_start - timedelta(days=7)).isoformat(),
        "next_week": (week_start + timedelta(days=7)).isoformat(),
        "selected_day": selected_day,
        "today": today,
        "axis_hours": [
            {"hour": hour, "left": round(hour / 24 * 100, 3), "label": "12a" if hour == 0 else "12p" if hour == 12 else f"{hour % 12}{'a' if hour < 12 else 'p'}"}
            for hour in range(0, 24, 3)
        ],
    }
