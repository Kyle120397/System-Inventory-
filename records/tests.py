from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client as WebClient, TestCase
from django.urls import reverse

from .forms import RequestForm
from .models import Client, Local, RequestRecord


class RequestDataIntegrityTests(TestCase):
    def setUp(self):
        self.local_a = Local.objects.create(name="PADECO")
        self.local_b = Local.objects.create(name="SBC")
        self.client_record = Client.objects.create(
            account_number="10234",
            client_name="MARIA SANTOS",
            local=self.local_a,
        )
        self.user = get_user_model().objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="test-password",
        )
        self.web = WebClient()
        self.web.force_login(self.user)

    def test_new_request_does_not_rename_existing_client(self):
        response = self.web.post(
            reverse("request_list"),
            {
                "client_entry": "10234 - JUAN DELA CRUZ",
                "request_type": RequestRecord.RequestType.ACTIVATION,
                "request_date": "2026-10-06",
                "local": self.local_b.pk,
                "status": RequestRecord.Status.PROCESSING,
                "remarks": "Copied from Viber",
            },
        )

        self.assertEqual(response.status_code, 302)

        self.client_record.refresh_from_db()
        self.assertEqual(self.client_record.client_name, "MARIA SANTOS")
        self.assertEqual(self.client_record.local, self.local_a)

        request_record = RequestRecord.objects.get()
        self.assertEqual(request_record.account_number, "10234")
        self.assertEqual(request_record.client_name, "JUAN DELA CRUZ")
        self.assertEqual(request_record.local, self.local_b)

    def test_existing_request_keeps_identity_if_client_changes_later(self):
        request_record = RequestRecord.objects.create(
            client=self.client_record,
            account_number="10234",
            client_name="MARIA SANTOS",
            request_type=RequestRecord.RequestType.ACTIVATION,
            request_date=date(2026, 10, 1),
            local=self.local_a,
        )

        self.client_record.client_name = "JUAN DELA CRUZ"
        self.client_record.local = self.local_b
        self.client_record.save()

        request_record.refresh_from_db()
        self.assertEqual(request_record.account_number, "10234")
        self.assertEqual(request_record.client_name, "MARIA SANTOS")
        self.assertEqual(request_record.local, self.local_a)

    def test_edit_cannot_create_duplicate_request(self):
        first = RequestRecord.objects.create(
            client=self.client_record,
            account_number="10234",
            client_name="MARIA SANTOS",
            request_type=RequestRecord.RequestType.ACTIVATION,
            request_date=date(2026, 10, 6),
            local=self.local_a,
        )
        second = RequestRecord.objects.create(
            client=self.client_record,
            account_number="10234",
            client_name="MARIA SANTOS",
            request_type=RequestRecord.RequestType.RECONNECTION,
            request_date=date(2026, 10, 6),
            local=self.local_a,
        )

        form = RequestForm(
            data={
                "client_entry": "10234 - MARIA SANTOS",
                "request_type": RequestRecord.RequestType.ACTIVATION,
                "request_date": "2026-10-06",
                "local": self.local_a.pk,
                "status": RequestRecord.Status.PROCESSING,
                "remarks": "",
            },
            instance=second,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("client_entry", form.errors)
        self.assertEqual(RequestRecord.objects.count(), 2)
        self.assertNotEqual(first.pk, second.pk)
    def test_export_preserves_each_request_name_snapshot(self):
        RequestRecord.objects.create(
            client=self.client_record,
            account_number="10234",
            client_name="MARIA SANTOS",
            request_type=RequestRecord.RequestType.ACTIVATION,
            request_date=date(2026, 10, 1),
            local=self.local_a,
            status=RequestRecord.Status.COMPLETED,
            processed_by=self.user,
        )

        response = self.web.post(
            reverse("request_list"),
            {
                "client_entry": "10234 - JUAN DELA CRUZ",
                "request_type": RequestRecord.RequestType.ACTIVATION,
                "request_date": "2026-10-06",
                "local": self.local_b.pk,
                "status": RequestRecord.Status.COMPLETED,
                "remarks": "",
            },
        )
        self.assertEqual(response.status_code, 302)

        export = self.web.get(
            reverse("activation_export"),
            {"start_date": "2026-10-01", "end_date": "2026-10-06"},
        )
        body = export.content.decode("utf-8-sig")

        self.assertIn("10234 - MARIA SANTOS", body)
        self.assertIn("10234 - JUAN DELA CRUZ", body)

        self.client_record.refresh_from_db()
        self.assertEqual(self.client_record.client_name, "MARIA SANTOS")

