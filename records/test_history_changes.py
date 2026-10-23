"""Concise history must retain issue details after remarks are replaced or cleared."""
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .models import Client, Local, RequestActivity, RequestRecord


class RequestHistoryChangesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_superuser("history-editor")
        cls.viewer = get_user_model().objects.create_user("history-viewer")
        cls.viewer.user_permissions.add(Permission.objects.get(content_type__app_label="records", codename="view_requestrecord"))
        cls.local = Local.objects.create(name="HISTORY LOCAL")
        account = Client.objects.create(account_number="99001", client_name="ISSUE ACCOUNT", local=cls.local)
        cls.record = RequestRecord.objects.create(
            client=account, account_number="99001", client_name="ISSUE ACCOUNT",
            local=cls.local, request_type="activation", request_date=date(2026, 10, 24),
            status="processing", remarks="ONU LOS\nFor onsite checking", created_by=cls.editor,
        )

    def setUp(self):
        self.client.force_login(self.editor)

    def data(self, **changes):
        result = {"client_entry": "99001 - ISSUE ACCOUNT", "local": self.local.pk,
                  "request_type": "activation", "request_date": "2026-10-24",
                  "status": "processing", "remarks": self.record.remarks}
        result.update(changes)
        return result

    def edit(self, **changes):
        response = self.client.post(reverse("request_edit", args=[self.record.pk]), self.data(**changes), headers={"X-Records-Dialog": "1"})
        self.assertEqual(response.status_code, 200)
        self.record.refresh_from_db()
        return self.record.activities.latest("pk")

    def test_replacing_remarks_keeps_full_old_and_new_text(self):
        activity = self.edit(remarks="Signal restored\nPending client confirmation")
        self.assertEqual(activity.details, "Changed: Remarks\nBefore: ONU LOS\nFor onsite checking\nAfter: Signal restored\nPending client confirmation")
        self.assertEqual(activity.user, self.editor)
        self.assertIsNotNone(activity.created_at)

    def test_clearing_remarks_retains_the_issue_for_a_viewer(self):
        self.edit(remarks="")
        self.assertEqual(self.record.remarks, "")
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("request_detail", args=[self.record.pk]), headers={"X-Records-Dialog": "1"})
        self.assertContains(response, '<small class="records-activity-change">Changed: Remarks · cleared</small>', html=True)
        self.assertContains(response, '<p class="records-comment-text">ONU LOS\nFor onsite checking</p>', html=True)
        self.assertNotContains(response, "Before:")
        self.assertNotContains(response, "After:")
        self.assertContains(response, "No remarks recorded.")
        self.assertNotContains(response, "Request updated.")
        self.assertNotContains(response, "<strong>Updated</strong>", html=True)

    def test_adding_remarks_marks_the_previous_value_empty(self):
        self.record.remarks = ""
        self.record.save(update_fields=["remarks"])
        activity = self.edit(remarks="Authentication failed; endorsed to L3")
        self.assertEqual(activity.details, "Changed: Remarks\nBefore: (none)\nAfter: Authentication failed; endorsed to L3")

    def test_other_changes_do_not_repeat_unchanged_remarks(self):
        activity = self.edit(request_type="reactivation")
        self.assertEqual(activity.details, "Changed: Request Type")

    def test_multiple_changed_fields_still_preserve_remarks(self):
        activity = self.edit(request_type="reactivation", remarks="Waiting for verification")
        self.assertTrue(activity.details.startswith("Changed: Request Type, Remarks\n"))
        self.assertIn("Before: ONU LOS\nFor onsite checking", activity.details)

    def test_no_op_does_not_change_audit_count_editor_or_timestamp(self):
        previous_time = self.record.updated_at
        previous_editor = self.record.last_updated_by_id
        response = self.client.post(reverse("request_edit", args=[self.record.pk]), self.data(), headers={"X-Records-Dialog": "1"})
        self.assertEqual(response.json()["message"], "No changes to save.")
        self.record.refresh_from_db()
        self.assertEqual(self.record.activities.count(), 0)
        self.assertEqual(self.record.updated_at, previous_time)
        self.assertEqual(self.record.last_updated_by_id, previous_editor)

    def test_history_entries_survive_subsequent_clearing(self):
        first = self.edit(remarks="First follow-up")
        original = first.details
        self.edit(remarks="Second follow-up")
        self.edit(remarks="")
        first.refresh_from_db()
        self.assertEqual(first.details, original)
        self.assertIn("Before: Second follow-up", self.record.activities.latest("pk").details)

    def test_completion_and_reopening_include_changed_remarks(self):
        completed = self.edit(status="completed", remarks="Restored")
        self.assertEqual(completed.action, RequestActivity.Action.COMPLETED)
        self.assertTrue(completed.details.startswith("Changed: Status, Remarks\n"))
        reopened = self.edit(status="processing", remarks="")
        self.assertEqual(reopened.action, RequestActivity.Action.REOPENED)
        self.assertEqual(reopened.details, "Changed: Status, Remarks\nBefore: Restored\nAfter: (cleared)")

    def test_completion_note_records_actual_text_once(self):
        url = reverse("request_complete", args=[self.record.pk])
        self.client.post(url, {"completion_note": "Confirmed restored by client"})
        activity = self.record.activities.get(action="completed")
        self.assertIn("After: ONU LOS\nFor onsite checking\nConfirmed restored by client", activity.details)
        self.client.post(url, {"completion_note": "Do not append twice"})
        self.assertEqual(self.record.activities.count(), 1)

    def test_created_remarks_are_recorded_from_all_entry_paths(self):
        for index, (route, dialog, inline) in enumerate([
            ("request_new", True, False), ("request_new", False, False), ("request_list", False, True),
        ]):
            with self.subTest(route=route, dialog=dialog, inline=inline):
                account = str(99100 + index)
                data = self.data(client_entry=f"{account} - NEW ACCOUNT", remarks="No authentication\nEndorsed to L3")
                if inline:
                    data["inline_entry"] = "1"
                response = self.client.post(reverse(route), data, headers={"X-Records-Dialog": "1"} if dialog else {})
                self.assertEqual(response.status_code, 200 if dialog else 302)
                record = RequestRecord.objects.get(account_number=account)
                self.assertEqual(record.activities.get(action="created").details, "Request created.\nRemarks: No authentication\nEndorsed to L3")

    def test_old_history_is_simplified_without_rewriting_database_entries(self):
        old = RequestActivity.objects.create(request_record=self.record, user=self.editor, action="updated", details="Request updated. Changed: Remarks.")
        response = self.client.get(reverse("request_detail", args=[self.record.pk]))
        self.assertContains(response, "Changed: Remarks")
        self.assertNotContains(response, "Request updated.")
        old.refresh_from_db()
        self.assertEqual(old.details, "Request updated. Changed: Remarks.")

    def test_historical_markup_is_escaped_after_remarks_are_cleared(self):
        text = '<script>alert("issue")</script>\nA & B <network>'
        self.record.remarks = text
        self.record.save(update_fields=["remarks"])
        self.edit(remarks="")
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("request_detail", args=[self.record.pk]))
        self.assertContains(response, "&lt;script&gt;")
        self.assertContains(response, "A &amp; B &lt;network&gt;")
        self.assertNotContains(response, '<script>alert("issue")</script>')
        self.assertIn(text, self.record.activities.get().details)

    def test_invalid_forms_do_not_save_remarks_or_history(self):
        original = self.record.remarks
        response = self.client.post(reverse("request_edit", args=[self.record.pk]), self.data(request_date="invalid", remarks="Must not save"), headers={"X-Records-Dialog": "1"})
        self.assertEqual(response.status_code, 422)
        self.record.refresh_from_db()
        self.assertEqual(self.record.remarks, original)
        self.assertEqual(self.record.activities.count(), 0)

    def test_audit_failure_rolls_back_the_request_edit(self):
        original = self.record.remarks
        with patch("records.views.requests._record_request_activity", side_effect=RuntimeError("Audit write failed")):
            with self.assertRaisesMessage(RuntimeError, "Audit write failed"):
                self.client.post(reverse("request_edit", args=[self.record.pk]), self.data(remarks="Do not save without history"))
        self.record.refresh_from_db()
        self.assertEqual(self.record.remarks, original)
        self.assertEqual(self.record.activities.count(), 0)
