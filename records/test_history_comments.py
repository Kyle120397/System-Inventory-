"""History edits read as comments while lifecycle entries remain events."""
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Client, Local, RequestActivity, RequestRecord


class RequestHistoryCommentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser("comment-author")
        local = Local.objects.create(name="COMMENT LOCAL")
        client = Client.objects.create(account_number="77001", client_name="COMMENT CLIENT", local=local)
        cls.record = RequestRecord.objects.create(
            client=client, account_number=client.account_number, client_name=client.client_name,
            local=local, request_type="activation", request_date=date(2026, 10, 24),
            remarks="Current remarks must not replace historical comments.",
        )

    def setUp(self):
        self.client.force_login(self.user)

    def activity(self, details, action="updated"):
        return RequestActivity.objects.create(
            request_record=self.record, user=self.user, action=action, details=details,
        )

    def history(self, dialog=False):
        response = self.client.get(
            reverse("request_detail", args=[self.record.pk]),
            headers={"X-Records-Dialog": "1"} if dialog else {},
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode().partition('<ol class="records-activity-list">')[2].partition("</ol>")[0]
        return response, html

    def test_comment_precedes_author_and_small_change_footer(self):
        activity = self.activity("Changed: Remarks\nBefore: Earlier issue\nAfter: Waiting for the F.E update")
        for dialog in (False, True):
            with self.subTest(dialog=dialog):
                response, html = self.history(dialog)
                self.assertContains(response, '<p class="records-comment-text">Waiting for the F.E update</p>', html=True)
                self.assertContains(response, '<small class="records-activity-change">Changed: Remarks</small>', html=True)
                self.assertLess(html.index("records-comment-text"), html.index("records-activity-user"))
                self.assertLess(html.index("records-activity-user"), html.index("records-activity-change"))
                self.assertLess(html.index("<time"), html.index("records-activity-user"))
                self.assertIn("comment-author", html)
                self.assertIn('datetime="', html)
                self.assertNotIn("Earlier issue", html)
                self.assertNotIn("Before:", html)
                self.assertNotIn("After:", html)
                self.assertNotIn("<strong>Changed:", html)
        activity.refresh_from_db()
        self.assertEqual(activity.details, "Changed: Remarks\nBefore: Earlier issue\nAfter: Waiting for the F.E update")

    def test_multiline_comment_and_literal_after_text_remain_intact(self):
        comment = "Client confirmed\nAfter: onsite visit\n" + "LONGREFERENCE" * 40
        self.activity("Changed: Remarks\nBefore: Old issue\nAfter: " + comment)
        response, _ = self.history()
        self.assertEqual(response.context["activities"][0].history_details, comment)

    def test_cleared_remarks_show_deleted_comment_with_small_clear_note(self):
        self.activity("Changed: Remarks\nBefore: ONU LOS\nEndorsed onsite\nAfter: (cleared)")
        response, html = self.history()
        self.assertContains(response, '<p class="records-comment-text">ONU LOS\nEndorsed onsite</p>', html=True)
        self.assertContains(response, '<small class="records-activity-change">Changed: Remarks · cleared</small>', html=True)
        self.assertNotIn("Before:", html)
        self.assertNotIn("After:", html)

    def test_non_remarks_edit_has_only_metadata_and_changed_field_footer(self):
        self.activity("Changed: Client / Account")
        _, html = self.history()
        self.assertIn("Changed: Client / Account", html)
        self.assertNotIn("records-comment-text", html)
        self.assertNotIn(self.record.remarks, html)
        self.assertNotIn("Request updated", html)

    def test_created_entry_keeps_event_heading(self):
        self.activity("Request created.\nRemarks: ONU LOS", action="created")
        response, html = self.history()
        self.assertContains(response, "<strong>Created</strong>", html=True)
        self.assertLess(html.index("<strong>Created"), html.index("records-activity-user"))
        self.assertNotIn('class="records-activity-comment"', html)
        self.assertIn("Request created.", html)

    def test_completed_entry_keeps_event_heading_and_remark_without_diff_labels(self):
        self.activity("Changed: Status, Remarks\nBefore: ONU LOS\nAfter: Restored; confirmed by client", action="completed")
        response, html = self.history()
        self.assertContains(response, "<strong>Completed</strong>", html=True)
        self.assertNotIn('class="records-activity-comment"', html)
        self.assertIn("Restored; confirmed by client", html)
        self.assertNotIn("Before:", html)
        self.assertNotIn("After:", html)

    def test_old_generic_entry_is_displayed_without_inventing_a_comment(self):
        activity = self.activity("Request updated. Changed: Remarks.")
        _, html = self.history()
        self.assertIn("Changed: Remarks", html)
        self.assertNotIn("records-comment-text", html)
        self.assertNotIn(self.record.remarks, html)
        activity.refresh_from_db()
        self.assertEqual(activity.details, "Request updated. Changed: Remarks.")

    def test_comment_markup_is_escaped(self):
        self.activity('Changed: Remarks\nBefore: Old\nAfter: <img src=x onerror="alert(1)"> & issue')
        _, html = self.history()
        self.assertIn("&lt;img", html)
        self.assertIn("&amp; issue", html)
        self.assertNotIn("<img", html)

    def test_deleted_author_still_has_a_readable_system_attribution(self):
        activity = self.activity("Changed: Remarks\nBefore: Old\nAfter: New comment")
        activity.user = None
        activity.save(update_fields=["user"])
        response, _ = self.history()
        self.assertContains(response, '<div class="records-activity-user">System</div>', html=True)
