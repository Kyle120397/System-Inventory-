import calendar
import csv
import re
from collections import OrderedDict
from datetime import date, time, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.permissions import can_edit_schedule as _can_edit, require_model_permission
from core.utils import csv_safe

from .models import ShiftAssignment, ShiftType, StaffMember, Team
from .week import build_week, effective_shift, shift_kind_name, shift_style, shift_text


ASSIGNMENT_FIELD = re.compile(r"^assignment_(\d+)_(\d{4}-\d{2}-\d{2})$")
TEAM_NAME_FIELD = re.compile(r"^team_name_(\d+)$")
MEMBER_NAME_FIELD = re.compile(r"^member_name_(\d+)$")
CUSTOM_VALUE = re.compile(r"^custom:(\d{2}):(\d{2})-(\d{2}):(\d{2})$")


def _parse_custom(raw_value):
    """"custom:06:30-15:30" -> (time(6, 30), time(15, 30)), or None if it is not valid."""
    match = CUSTOM_VALUE.match(raw_value or "")
    if not match:
        return None
    try:
        start = time(int(match.group(1)), int(match.group(2)))
        end = time(int(match.group(3)), int(match.group(4)))
    except ValueError:
        return None
    return (start, end) if start != end else None


def _month_from_value(value):
    today = timezone.localdate()
    if value:
        try:
            year, month = (int(part) for part in value.split("-", 1))
            return date(year, month, 1)
        except (TypeError, ValueError):
            pass
    return today.replace(day=1)


def _shift_month(month_start, offset):
    month_index = month_start.year * 12 + month_start.month - 1 + offset
    return date(month_index // 12, month_index % 12 + 1, 1)


def _month_days(month_start):
    total_days = calendar.monthrange(month_start.year, month_start.month)[1]
    return [month_start.replace(day=day_number) for day_number in range(1, total_days + 1)]


def _schedule_context(request):
    month_start = _month_from_value(request.GET.get("month"))
    days = _month_days(month_start)
    month_end = days[-1]
    today = timezone.localdate()

    requested_day = request.GET.get("day")
    try:
        selected_day = date.fromisoformat(requested_day) if requested_day else today
    except ValueError:
        selected_day = today
    if selected_day < month_start or selected_day > month_end:
        selected_day = today if month_start <= today <= month_end else month_start

    teams = list(Team.objects.order_by("display_order", "name"))
    staff_members = list(
        StaffMember.objects.filter(is_active=True)
        .select_related("team")
        .order_by("team__display_order", "display_order", "name")
    )
    shift_types = list(ShiftType.objects.filter(is_active=True))
    for shift in shift_types:
        shift.np_style = shift_style(shift)
        shift.np_text = shift_text(shift)
        shift.np_name = "Your own start and end time" if shift.is_custom else shift_kind_name(shift)
    assignments = {
        (assignment.staff_member_id, assignment.date): assignment
        for assignment in ShiftAssignment.objects.filter(
            staff_member__in=staff_members,
            date__range=(month_start, month_end),
        ).select_related("shift_type")
    }

    team_counts = {}
    for member in staff_members:
        team_counts[member.team_id] = team_counts.get(member.team_id, 0) + 1

    seen_teams = set()
    rows = []
    for member in staff_members:
        is_new_team = member.team_id not in seen_teams
        cells = []
        for day in days:
            assignment = assignments.get((member.id, day))
            if assignment:
                assignment.shift_type.np_style = shift_style(assignment.shift_type)
                assignment.shift_type.np_text = shift_text(assignment.shift_type)
                # What the day shows; a custom day is styled by its own hours.
                shown = effective_shift(assignment)
                assignment.np_style = shift_style(shown)
                assignment.np_text = shift_text(shown)
                if assignment.is_custom and len(assignment.np_text) > 11:
                    # Narrow month cells: "6:30am–3:30pm" -> "6:30a–3:30p" (full text in the tooltip).
                    assignment.np_text = assignment.np_text.replace("am", "a").replace("pm", "p")
            cells.append({"date": day, "assignment": assignment})
        rows.append(
            {
                "member": member,
                "cells": cells,
                "show_team": is_new_team,
                "show_separator": is_new_team and bool(seen_teams),
                "team_rowspan": team_counts[member.team_id],
            }
        )
        seen_teams.add(member.team_id)

    selected_assignments = [
        assignments[(member.id, selected_day)]
        for member in staff_members
        if (member.id, selected_day) in assignments
    ]
    coverage = OrderedDict()
    for shift in shift_types:
        matching = [
            f"{assignment.staff_member.name} ({assignment.label})" if assignment.is_custom
            else assignment.staff_member.name
            for assignment in selected_assignments
            if assignment.shift_type_id == shift.id
        ]
        if matching:
            coverage[shift] = matching

    working_count = sum(
        1
        for assignment in selected_assignments
        if assignment.shift_type.category == ShiftType.Category.WORK
    )
    rest_count = sum(
        1
        for assignment in selected_assignments
        if assignment.shift_type.category == ShiftType.Category.REST
    )
    unavailable_count = sum(
        1
        for assignment in selected_assignments
        if assignment.shift_type.category in {
            ShiftType.Category.LEAVE,
            ShiftType.Category.ABSENT,
        }
    )

    can_edit = _can_edit(request.user)
    return {
        "month_start": month_start,
        "month_value": month_start.strftime("%Y-%m"),
        "month_label": month_start.strftime("%B %Y"),
        "previous_month": _shift_month(month_start, -1).strftime("%Y-%m"),
        "next_month": _shift_month(month_start, 1).strftime("%Y-%m"),
        "days": days,
        "rows": rows,
        "teams": teams,
        "shift_types": shift_types,
        "fill_work_shifts": [
            shift for shift in shift_types
            if shift.category in {ShiftType.Category.WORK, ShiftType.Category.REMOTE} and not shift.is_custom
        ],
        "fill_leave_shifts": [shift for shift in shift_types if shift.category == ShiftType.Category.LEAVE],
        "selected_day": selected_day,
        "coverage": coverage,
        "working_count": working_count,
        "rest_count": rest_count,
        "unavailable_count": unavailable_count,
        "unassigned_count": max(len(staff_members) - len(selected_assignments), 0),
        "can_edit": can_edit,
        "can_edit_staff": request.user.has_perm("technical_schedule.change_staffmember"),
        "can_add_staff": request.user.has_perms(("technical_schedule.add_staffmember", "technical_schedule.change_staffmember")),
        "edit_mode": can_edit and request.GET.get("edit") == "1",
        "today_month": today.strftime("%Y-%m"),
        "today_iso": today.isoformat(),
        "table_min_width": 345 + len(days) * 84,
    }


def _wants_month_view(request):
    """Month view keeps the existing table and editor; Week is the default."""
    view = request.GET.get("view")
    if view in {"week", "month"}:
        return view == "month"
    return "month" in request.GET or request.GET.get("edit") == "1"


def _week_context(request):
    today = timezone.localdate()
    selected_day = today
    for key in ("day", "week"):
        value = request.GET.get(key)
        if value:
            try:
                selected_day = date.fromisoformat(value)
                break
            except ValueError:
                continue
    # A week link without a day selects today when it is in that week, else Monday.
    if request.GET.get("week") and not request.GET.get("day"):
        monday = selected_day - timedelta(days=selected_day.weekday())
        selected_day = today if monday <= today <= monday + timedelta(days=6) else monday

    context = build_week(selected_day)
    context.update({
        "can_edit": _can_edit(request.user),
        "month_value": selected_day.strftime("%Y-%m"),
    })
    return context


@login_required
def schedule_view(request):
    if _wants_month_view(request):
        return render(
            request,
            "technical_schedule/schedule.html",
            _schedule_context(request),
        )
    return render(
        request,
        "technical_schedule/week.html",
        _week_context(request),
    )


@login_required
@require_POST
def save_schedule(request):
    if not _can_edit(request.user):
        raise PermissionDenied

    month_start = _month_from_value(request.POST.get("month"))
    month_end = _month_days(month_start)[-1]
    teams = {team.id: team for team in Team.objects.all()}
    all_members = {member.id: member for member in StaffMember.objects.select_related("team")}
    members = {
        member_id: member
        for member_id, member in all_members.items()
        if member.is_active
    }
    shift_types = {shift.id: shift for shift in ShiftType.objects.filter(is_active=True)}
    custom_shift = next((shift for shift in shift_types.values() if shift.is_custom), None)

    team_name_updates = {}
    member_name_updates = {}
    changes = []

    for field_name, raw_value in request.POST.items():
        team_match = TEAM_NAME_FIELD.match(field_name)
        if team_match:
            team_id = int(team_match.group(1))
            if team_id in teams:
                team_name_updates[team_id] = raw_value.strip()
            continue

        member_match = MEMBER_NAME_FIELD.match(field_name)
        if member_match:
            member_id = int(member_match.group(1))
            if member_id in members:
                member_name_updates[member_id] = raw_value.strip()
            continue

        match = ASSIGNMENT_FIELD.match(field_name)
        if not match:
            continue

        member_id = int(match.group(1))
        try:
            assignment_date = date.fromisoformat(match.group(2))
        except ValueError:
            continue
        if (
            member_id not in members
            or assignment_date < month_start
            or assignment_date > month_end
        ):
            continue
        custom_times = None
        if raw_value.startswith("custom:"):
            custom_times = _parse_custom(raw_value)
            if custom_times is None or custom_shift is None:
                continue
            shift_id = custom_shift.id
        else:
            try:
                shift_id = int(raw_value) if raw_value else None
            except ValueError:
                shift_id = None
            if shift_id is not None and (shift_id not in shift_types or shift_types[shift_id].is_custom):
                continue  # "Custom" needs its times
        changes.append((member_id, assignment_date, shift_id, custom_times))

    # Validate editable team headings.
    if any(teams[pk].name != name for pk, name in team_name_updates.items()):
        require_model_permission(request, "change", Team)
    if any(members[pk].name != name for pk, name in member_name_updates.items()):
        require_model_permission(request, "change", StaffMember)
    if any(not name for name in team_name_updates.values()):
        messages.error(request, "Team headings cannot be blank.")
        return redirect(
            f"{reverse('technical_schedule:schedule')}?month={month_start.strftime('%Y-%m')}&edit=1"
        )

    final_team_names = {
        team_id: team_name_updates.get(team_id, team.name)
        for team_id, team in teams.items()
    }
    normalized_team_names = [name.casefold() for name in final_team_names.values()]
    if len(normalized_team_names) != len(set(normalized_team_names)):
        messages.error(request, "Team headings must be unique.")
        return redirect(
            f"{reverse('technical_schedule:schedule')}?month={month_start.strftime('%Y-%m')}&edit=1"
        )

    # Validate editable staff names against the existing per-team uniqueness rule.
    if any(not name for name in member_name_updates.values()):
        messages.error(request, "Staff names cannot be blank.")
        return redirect(
            f"{reverse('technical_schedule:schedule')}?month={month_start.strftime('%Y-%m')}&edit=1"
        )

    names_per_team = {}
    for member_id, member in all_members.items():
        final_name = member_name_updates.get(member_id, member.name)
        normalized = final_name.casefold()
        team_names = names_per_team.setdefault(member.team_id, set())
        if normalized in team_names:
            messages.error(
                request,
                f"Duplicate staff name '{final_name}' in {member.team.name}.",
            )
            return redirect(
                f"{reverse('technical_schedule:schedule')}?month={month_start.strftime('%Y-%m')}&edit=1"
            )
        team_names.add(normalized)

    with transaction.atomic():
        # Temporary values make safe heading/name swaps possible without tripping
        # the database uniqueness constraints halfway through the save.
        changed_teams = [
            teams[team_id]
            for team_id, new_name in team_name_updates.items()
            if teams[team_id].name != new_name
        ]
        for team in changed_teams:
            team.name = f"__tmp_team_{team.pk}__"
            team.save(update_fields=["name"])
        for team in changed_teams:
            team.name = team_name_updates[team.pk]
            team.save(update_fields=["name"])

        changed_members = [
            members[member_id]
            for member_id, new_name in member_name_updates.items()
            if members[member_id].name != new_name
        ]
        for member in changed_members:
            member.name = f"__tmp_member_{member.pk}__"
            member.save(update_fields=["name"])
        for member in changed_members:
            member.name = member_name_updates[member.pk]
            member.save(update_fields=["name"])

        for member_id, assignment_date, shift_id, custom_times in changes:
            if shift_id is None:
                ShiftAssignment.objects.filter(
                    staff_member_id=member_id,
                    date=assignment_date,
                ).delete()
            else:
                ShiftAssignment.objects.update_or_create(
                    staff_member_id=member_id,
                    date=assignment_date,
                    defaults={
                        "shift_type_id": shift_id,
                        "custom_start": custom_times[0] if custom_times else None,
                        "custom_end": custom_times[1] if custom_times else None,
                        "updated_by": request.user,
                    },
                )

    messages.success(request, f"{month_start.strftime('%B %Y')} schedule saved.")
    schedule_url = reverse("technical_schedule:schedule")
    return redirect(f"{schedule_url}?month={month_start.strftime('%Y-%m')}")


@login_required
@require_POST
def add_staff_row(request):
    if not _can_edit(request.user):
        raise PermissionDenied
    require_model_permission(request, "add", StaffMember)
    require_model_permission(request, "change", StaffMember)

    month_start = _month_from_value(request.POST.get("month"))
    team = get_object_or_404(Team, pk=request.POST.get("team"))
    name = request.POST.get("name", "").strip()

    if not name:
        messages.error(request, "Enter a name for the new schedule row.")
    else:
        existing = StaffMember.objects.filter(team=team, name__iexact=name).first()
        current_max = (
            team.members.filter(is_active=True).aggregate(max_order=Max("display_order"))["max_order"]
            or 0
        )

        if existing and existing.is_active:
            messages.error(request, f"{name} already exists under {team.name}.")
        elif existing:
            existing.name = name
            existing.is_active = True
            existing.display_order = current_max + 10
            existing.save(update_fields=["name", "is_active", "display_order"])
            messages.success(request, f"Restored {name} under {team.name}.")
        else:
            StaffMember.objects.create(
                name=name,
                team=team,
                display_order=current_max + 10,
                is_active=True,
            )
            messages.success(request, f"Added {name} under {team.name}.")

    schedule_url = reverse("technical_schedule:schedule")
    return redirect(f"{schedule_url}?month={month_start.strftime('%Y-%m')}&edit=1")


@login_required
@require_POST
def remove_staff_row(request, member_id):
    if not _can_edit(request.user):
        raise PermissionDenied
    require_model_permission(request, "change", StaffMember)

    month_start = _month_from_value(request.POST.get("month"))

    member = get_object_or_404(
        StaffMember,
        pk=member_id,
        is_active=True,
    )

    member_name = member.name
    member.is_active = False
    member.save(update_fields=["is_active"])

    messages.success(
        request,
        f"Removed {member_name} from the active schedule.",
    )

    schedule_url = reverse("technical_schedule:schedule")
    return redirect(
        f"{schedule_url}?month={month_start.strftime('%Y-%m')}&edit=1"
    )


@login_required
@require_POST
def move_staff_row(request, member_id, direction):
    if not _can_edit(request.user):
        raise PermissionDenied
    require_model_permission(request, "change", StaffMember)

    month_start = _month_from_value(request.POST.get("month"))
    member = get_object_or_404(
        StaffMember.objects.select_related("team"),
        pk=member_id,
        is_active=True,
    )

    if direction not in {"up", "down"}:
        messages.error(request, "Invalid row move.")
    else:
        members = list(
            StaffMember.objects.filter(team=member.team, is_active=True)
            .order_by("display_order", "name", "pk")
        )
        current_index = next(
            (index for index, item in enumerate(members) if item.pk == member.pk),
            None,
        )

        if current_index is not None:
            target_index = current_index - 1 if direction == "up" else current_index + 1
            if 0 <= target_index < len(members):
                members[current_index], members[target_index] = (
                    members[target_index],
                    members[current_index],
                )
                changed = []
                for position, item in enumerate(members, start=1):
                    new_order = position * 10
                    if item.display_order != new_order:
                        item.display_order = new_order
                        changed.append(item)
                if changed:
                    StaffMember.objects.bulk_update(changed, ["display_order"])
                messages.success(request, f"Moved {member.name} {direction}.")

    schedule_url = reverse("technical_schedule:schedule")
    return redirect(f"{schedule_url}?month={month_start.strftime('%Y-%m')}&edit=1")


@login_required
def export_schedule(request):
    month_start = _month_from_value(request.GET.get("month"))
    days = _month_days(month_start)
    month_end = days[-1]
    staff_members = list(
        StaffMember.objects.filter(is_active=True)
        .select_related("team")
        .order_by("team__display_order", "display_order", "name")
    )
    assignments = {
        (assignment.staff_member_id, assignment.date): assignment.label
        for assignment in ShiftAssignment.objects.filter(
            staff_member__in=staff_members,
            date__range=(month_start, month_end),
        ).select_related("shift_type")
    }

    response = HttpResponse(content_type="text/csv")
    filename = f"technical-engineer-schedule-{month_start.strftime('%Y-%m')}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow([csv_safe(value) for value in ["Team", "Name", *[day.strftime("%a %d") for day in days]]])
    for member in staff_members:
        writer.writerow(
            [csv_safe(value) for value in [
                member.team.name,
                member.name,
                *[assignments.get((member.id, day), "") for day in days],
            ]]
        )
    return response
