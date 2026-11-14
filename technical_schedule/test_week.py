from datetime import date, datetime, time

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import ShiftAssignment, ShiftType, StaffMember, Team
from .week import build_week, shift_style


def _shift(code, label, category, start=None, end=None):
    shift, _ = ShiftType.objects.get_or_create(
        code=code,
        defaults={"label": label, "category": category, "start_time": start, "end_time": end},
    )
    return shift


class ShiftStyleTests(TestCase):
    def test_styles_follow_hours_and_category(self):
        work = ShiftType.Category.WORK
        cases = {
            ("T-08", work, time(8), time(17)): "standard",
            ("T-07", work, time(7), time(16)): "early",
            ("T-09", work, time(9), time(18)): "mid",
            ("T-10", work, time(10), time(19)): "mid",
            ("T-13", work, time(13), time(22)): "late",
            ("T-22", work, time(22), time(7)): "night",
            ("T-RDOT", work, None, None): "extra",
            ("T-REST", ShiftType.Category.REST, None, None): "rest",
            ("T-VL", ShiftType.Category.LEAVE, None, None): "leave",
            ("T-ABS", ShiftType.Category.ABSENT, None, None): "absent",
            ("T-REM", ShiftType.Category.REMOTE, None, None): "remote",
        }
        for (code, category, start, end), expected in cases.items():
            with self.subTest(code=code):
                shift = ShiftType(code=code, label=code, category=category, start_time=start, end_time=end)
                self.assertEqual(shift_style(shift), expected)


class WeekViewTests(TestCase):
    def setUp(self):
        self.viewer = get_user_model().objects.create_superuser("week-viewer", password="pw")
        self.client.force_login(self.viewer)
        team = Team.objects.create(name="Week Test Team", display_order=900)
        self.ana = StaffMember.objects.create(name="Ana Cruz", team=team, display_order=1)
        self.ben = StaffMember.objects.create(name="Ben", team=team, display_order=2)
        self.day = _shift("WK-0817", "8am-5pm", ShiftType.Category.WORK, time(8), time(17))
        self.night = _shift("WK-2207", "10pm-7am", ShiftType.Category.WORK, time(22), time(7))
        self.rest = _shift("WK-REST", "REST DAY", ShiftType.Category.REST)
        self.remote = _shift("WK-REMOTE", "REMOTE", ShiftType.Category.REMOTE)
        # Week of Mon 9 Nov 2026 to Sun 15 Nov 2026; Sunday 8 Nov is the week before.
        ShiftAssignment.objects.create(staff_member=self.ana, shift_type=self.night, date=date(2026, 11, 8))
        ShiftAssignment.objects.create(staff_member=self.ana, shift_type=self.rest, date=date(2026, 11, 9))
        ShiftAssignment.objects.create(staff_member=self.ben, shift_type=self.day, date=date(2026, 11, 9))
        ShiftAssignment.objects.create(staff_member=self.ben, shift_type=self.remote, date=date(2026, 11, 10))

    def _week(self, day):
        now = timezone.make_aware(datetime(2026, 11, 14, 9, 30))
        return build_week(day, now=now)

    def test_week_runs_monday_to_sunday(self):
        week = self._week(date(2026, 11, 12))
        self.assertEqual(week["week_days"][0]["date"], date(2026, 11, 9))
        self.assertEqual(week["week_days"][-1]["date"], date(2026, 11, 15))
        self.assertEqual(week["week_range_label"], "Nov 9 – 15, 2026")

    def test_sunday_night_shift_carries_into_monday_timeline(self):
        monday = self._week(date(2026, 11, 9))["week_days"][0]
        bars = {row["member"].name: row["bars"] for row in monday["timeline"]["rows"]}
        self.assertEqual(bars["Ana Cruz"][0]["label"], "From Nov 8 · until 7am")
        self.assertEqual((bars["Ana Cruz"][0]["start"], bars["Ana Cruz"][0]["end"]), (0, 7))
        self.assertIn("Ana Cruz", monday["timeline"]["off"])

    def test_counts_and_timeline_bars_come_from_assignments(self):
        days = self._week(date(2026, 11, 9))["week_days"]
        monday, tuesday = days[0], days[1]
        self.assertEqual((monday["scheduled"], monday["rest"], monday["leave"]), (1, 1, 0))
        bars = {row["member"].name: row["bars"] for row in monday["timeline"]["rows"]}
        self.assertEqual((bars["Ben"][0]["start"], bars["Ben"][0]["end"]), (8, 17))
        self.assertEqual(tuesday["scheduled"], 1)   # Remote counts as scheduled
        self.assertEqual(tuesday["timeline"]["no_fixed"], ["Ben (REMOTE)"])

    def test_now_marker_only_on_today(self):
        days = self._week(date(2026, 11, 14))["week_days"]
        self.assertIsNotNone(days[5]["timeline"]["now_pct"])
        self.assertIsNone(days[4]["timeline"]["now_pct"])

    def test_default_page_is_week_view_with_accessible_labels(self):
        response = self.client.get(reverse("technical_schedule:schedule"), {"day": "2026-11-09"})
        self.assertTemplateUsed(response, "technical_schedule/week.html")
        self.assertContains(response, 'data-ui="notepad"')
        self.assertContains(response, "Technical Team Schedule")
        self.assertNotContains(response, "Patayan")
        self.assertContains(response, "Rest day</span>")
        self.assertContains(response, "From Nov 8 · until 7am")
        self.assertContains(response, 'aria-pressed="true"', count=1)
        self.assertContains(response, "?week=2026-11-02")
        self.assertContains(response, "?week=2026-11-16")

    def test_month_and_edit_links_keep_the_existing_month_page(self):
        for params in ({"view": "month"}, {"month": "2026-11"}, {"month": "2026-11", "edit": "1"}):
            with self.subTest(params=params):
                response = self.client.get(reverse("technical_schedule:schedule"), params)
                self.assertTemplateUsed(response, "technical_schedule/schedule.html")

    def test_week_link_selects_monday_when_today_is_outside_it(self):
        response = self.client.get(reverse("technical_schedule:schedule"), {"week": "2020-01-08"})
        self.assertEqual(response.context["selected_day"], date(2020, 1, 6))
