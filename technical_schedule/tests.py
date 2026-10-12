from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import ShiftAssignment, ShiftType, StaffMember, Team


class TechnicalScheduleTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="viewer",
            password="test-password",
        )
        self.editor = get_user_model().objects.create_superuser(
            username="editor",
            email="editor@example.com",
            password="test-password",
        )
        team = Team.objects.create(name="Test Team", display_order=999)
        self.member = StaffMember.objects.create(
            name="TEST ENGINEER",
            team=team,
            display_order=1,
        )
        self.shift = ShiftType.objects.create(
            code="TEST-SHIFT",
            label="Test shift",
            category=ShiftType.Category.WORK,
            display_order=1,
        )

    def test_schedule_requires_login(self):
        response = Client().get(reverse("technical_schedule:schedule"))
        self.assertEqual(response.status_code, 302)

    def test_viewer_can_open_schedule(self):
        web = Client()
        web.force_login(self.user)
        response = web.get(reverse("technical_schedule:schedule"), {"month": "2026-10"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "October 2026")

    def test_editor_can_save_assignment(self):
        web = Client()
        web.force_login(self.editor)
        response = web.post(
            reverse("technical_schedule:save_schedule"),
            {
                "month": "2026-10",
                f"assignment_{self.member.id}_2026-10-01": str(self.shift.id),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            ShiftAssignment.objects.filter(
                staff_member=self.member,
                shift_type=self.shift,
                date=date(2026, 10, 1),
            ).exists()
        )

    def test_viewer_cannot_save_assignment(self):
        web = Client()
        web.force_login(self.user)
        response = web.post(
            reverse("technical_schedule:save_schedule"),
            {
                "month": "2026-10",
                f"assignment_{self.member.id}_2026-10-01": str(self.shift.id),
            },
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            ShiftAssignment.objects.filter(
                staff_member=self.member,
                date=date(2026, 10, 1),
            ).exists()
        )

    def test_logged_in_user_can_export_month_as_csv(self):
        web = Client()
        web.force_login(self.user)
        response = web.get(
            reverse("technical_schedule:export_schedule"),
            {"month": "2026-10"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("technical-engineer-schedule-2026-10.csv", response["Content-Disposition"])

    def test_editor_can_rename_team_and_staff(self):
        web = Client()
        web.force_login(self.editor)
        response = web.post(
            reverse("technical_schedule:save_schedule"),
            {
                "month": "2026-10",
                f"team_name_{self.member.team_id}": "Renamed Team",
                f"member_name_{self.member.id}": "RENAMED ENGINEER",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.member.refresh_from_db()
        self.member.team.refresh_from_db()
        self.assertEqual(self.member.name, "RENAMED ENGINEER")
        self.assertEqual(self.member.team.name, "Renamed Team")

    def test_editor_can_add_staff_row(self):
        web = Client()
        web.force_login(self.editor)
        response = web.post(
            reverse("technical_schedule:add_staff_row"),
            {
                "month": "2026-10",
                "team": self.member.team_id,
                "name": "NEW ENGINEER",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            StaffMember.objects.filter(
                team_id=self.member.team_id,
                name="NEW ENGINEER",
                is_active=True,
            ).exists()
        )

    def test_february_leap_year_has_29_day_columns(self):
        web = Client()
        web.force_login(self.user)
        response = web.get(reverse("technical_schedule:schedule"), {"month": "2028-02"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["days"]), 29)
