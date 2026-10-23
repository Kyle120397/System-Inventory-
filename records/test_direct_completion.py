"""Direct completion must keep POST, access, CSRF and audit guarantees."""
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client as WebClient, TestCase
from django.urls import reverse

from .models import Client, Local, RequestRecord


class DirectCompletionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_superuser("direct-editor")
        cls.viewer = get_user_model().objects.create_user("direct-viewer")
        cls.viewer.user_permissions.add(Permission.objects.get(content_type__app_label="records", codename="view_requestrecord"))
        local = Local.objects.create(name="EXAMPLE LOCAL")
        client = Client.objects.create(account_number="00001", client_name="EXAMPLE CLIENT", local=local)
        cls.record = RequestRecord.objects.create(
            client=client, account_number=client.account_number, client_name=client.client_name,
            local=local, request_type="activation", request_date=date(2026, 10, 24),
            remarks="Existing issue details", created_by=cls.editor,
        )

    def setUp(self):
        self.client.force_login(self.editor)
        self.complete = reverse("request_complete", args=[self.record.pk])
        self.details = reverse("request_detail", args=[self.record.pk])
        self.headers = {"X-Records-Dialog": "1"}

    def test_queue_and_details_offer_post_forms_without_review_links(self):
        for path, headers in [(reverse("request_list"), {}), (self.details, {}), (self.details, self.headers)]:
            with self.subTest(path=path, headers=headers):
                response = self.client.get(path, headers=headers)
                self.assertContains(response, f'method="post" action="{self.complete}"')
                self.assertContains(response, 'name="csrfmiddlewaretoken"')
                self.assertContains(response, "data-records-complete")
                self.assertNotContains(response, "/complete/confirm/")
                self.assertNotContains(response, "Review before completing")
                self.assertNotContains(response, 'name="completion_note"')

    def test_direct_ajax_post_preserves_remarks_and_records_completion(self):
        response = self.client.post(self.complete, headers=self.headers)
        self.assertTrue(response.json()["saved"])
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "completed")
        self.assertEqual(self.record.remarks, "Existing issue details")
        self.assertEqual(self.record.processed_by, self.editor)
        self.assertEqual(self.record.last_updated_by, self.editor)
        self.assertIsNotNone(self.record.processed_at)
        self.assertEqual(self.record.activities.get().details, "Changed: Status")

    def test_native_post_returns_to_filtered_list(self):
        target = reverse("activation_list") + "?start_date=2026-10-01&end_date=2026-10-31&search=EXAMPLE"
        response = self.client.post(self.complete, {"return_to": target})
        self.assertRedirects(response, target, fetch_redirect_response=False)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "completed")
        self.assertEqual(self.record.remarks, "Existing issue details")

    def test_completion_requires_csrf_even_for_ajax(self):
        web = WebClient(enforce_csrf_checks=True)
        web.force_login(self.editor)
        self.assertEqual(web.post(self.complete, headers=self.headers).status_code, 403)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")
        web.get(reverse("request_list"))
        token = web.cookies["csrftoken"].value
        response = web.post(self.complete, {"csrfmiddlewaretoken": token}, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["saved"])

    def test_viewer_has_no_complete_control_and_cannot_post(self):
        self.client.force_login(self.viewer)
        for path in (reverse("request_list"), self.details):
            self.assertNotContains(self.client.get(path), "data-records-complete")
        self.assertEqual(self.client.post(self.complete, headers=self.headers).status_code, 403)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")

    def test_get_completion_is_disallowed_and_legacy_review_only_shows_details(self):
        self.assertEqual(self.client.get(self.complete).status_code, 405)
        old = self.client.get(reverse("request_complete_confirm", args=[self.record.pk]), headers=self.headers)
        self.assertContains(old, "Request details")
        self.assertNotContains(old, "Review before completing")
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")
        self.assertEqual(self.record.activities.count(), 0)

    def test_invalid_legacy_note_returns_error_without_a_review_template(self):
        response = self.client.post(self.complete, {"completion_note": "x" * 2001}, headers=self.headers)
        self.assertEqual(response.status_code, 422)
        self.assertFalse(response.json()["saved"])
        self.assertIn("at most 2000 characters", response.json()["message"])
        self.assertIn("no-store", response["Cache-Control"])
        native = self.client.post(self.complete, {"completion_note": "x" * 2001})
        self.assertRedirects(native, reverse("request_list"), fetch_redirect_response=False)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")
        self.assertEqual(self.record.remarks, "Existing issue details")
        self.assertEqual(self.record.activities.count(), 0)

    def test_completion_and_audit_write_roll_back_together(self):
        with patch("records.views.requests._record_request_activity", side_effect=RuntimeError("Audit write failed")):
            with self.assertRaisesMessage(RuntimeError, "Audit write failed"):
                self.client.post(self.complete, headers=self.headers)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")
        self.assertIsNone(self.record.processed_by)
        self.assertIsNone(self.record.processed_at)
        self.assertEqual(self.record.activities.count(), 0)
