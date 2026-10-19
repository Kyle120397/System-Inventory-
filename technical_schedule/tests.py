from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse

from .models import ShiftAssignment, ShiftType, StaffMember, Team


class TechnicalScheduleTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="viewer",
            password="test-password",
        )
        self.user.user_permissions.add(*Permission.objects.filter(content_type__app_label="technical_schedule", codename__startswith="view_"))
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
        self.assertIn(
            "technical-engineer-schedule-2026-10.csv", response["Content-Disposition"]
        )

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

    def test_editor_can_remove_and_restore_staff_row(self):
        web = Client()
        web.force_login(self.editor)

        response = web.post(
            reverse("technical_schedule:remove_staff_row", args=[self.member.id]),
            {"month": "2026-10"},
        )
        self.assertEqual(response.status_code, 302)
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_active)

        response = web.post(
            reverse("technical_schedule:add_staff_row"),
            {
                "month": "2026-10",
                "team": self.member.team_id,
                "name": self.member.name,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.member.refresh_from_db()
        self.assertTrue(self.member.is_active)
        self.assertEqual(
            StaffMember.objects.filter(
                team=self.member.team, name=self.member.name
            ).count(),
            1,
        )

    def test_editor_can_move_staff_row_down(self):
        second = StaffMember.objects.create(
            name="SECOND ENGINEER",
            team=self.member.team,
            display_order=20,
        )
        self.member.display_order = 10
        self.member.save(update_fields=["display_order"])

        web = Client()
        web.force_login(self.editor)
        response = web.post(
            reverse(
                "technical_schedule:move_staff_row",
                args=[self.member.id, "down"],
            ),
            {"month": "2026-10"},
        )
        self.assertEqual(response.status_code, 302)
        self.member.refresh_from_db()
        second.refresh_from_db()
        self.assertGreater(self.member.display_order, second.display_order)

    def test_schedule_marks_separator_before_second_team(self):
        Team.objects.create(name="Another Team", display_order=1000)
        another_team = Team.objects.get(name="Another Team")
        StaffMember.objects.create(
            name="ANOTHER ENGINEER",
            team=another_team,
            display_order=1,
        )

        web = Client()
        web.force_login(self.editor)
        response = web.get(
            reverse("technical_schedule:schedule"),
            {"month": "2026-10", "edit": "1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "schedule-team-gap")

    def test_february_leap_year_has_29_day_columns(self):
        web = Client()
        web.force_login(self.user)
        response = web.get(reverse("technical_schedule:schedule"), {"month": "2028-02"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["days"]), 29)

    def test_viewer_cannot_open_edit_dialogs(self):
        web = Client()
        web.force_login(self.user)
        response = web.get(
            reverse("technical_schedule:schedule"), {"month": "2026-10", "edit": "1"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["edit_mode"])
        self.assertNotContains(response, 'id="scheduleFillModal"')
        self.assertNotContains(response, 'id="scheduleMemberModal"')
        self.assertNotContains(response, 'id="scheduleAddMemberModal"')

    def test_editor_gets_month_bounded_fill_and_rest_day_controls(self):
        web = Client()
        web.force_login(self.editor)
        response = web.get(
            reverse("technical_schedule:schedule"), {"month": "2028-02", "edit": "1"}
        )
        self.assertTemplateUsed(response, "technical_schedule/_schedule_modals.html")
        self.assertContains(response, 'data-month-start="2028-02-01"')
        self.assertContains(response, 'data-month-end="2028-02-29"')
        self.assertContains(response, "data-rest-weekday", count=7)

    def test_inactive_assignment_is_preserved_in_the_editor(self):
        inactive = ShiftType.objects.create(
            code="OLD-TEST", label="Historical test shift", is_active=False
        )
        ShiftAssignment.objects.create(
            staff_member=self.member, shift_type=inactive, date=date(2026, 10, 1)
        )
        web = Client()
        web.force_login(self.editor)
        response = web.get(
            reverse("technical_schedule:schedule"), {"month": "2026-10", "edit": "1"}
        )
        self.assertContains(response, "Historical test shift (inactive)")
        # The save endpoint intentionally ignores an inactive shift ID, retaining
        # the historical assignment until an active replacement is chosen.
        web.post(
            reverse("technical_schedule:save_schedule"),
            {
                "month": "2026-10",
                f"assignment_{self.member.id}_2026-10-01": str(inactive.pk),
            },
        )
        self.assertEqual(
            ShiftAssignment.objects.get(
                staff_member=self.member, date=date(2026, 10, 1)
            ).shift_type_id,
            inactive.pk,
        )
