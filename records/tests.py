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



class RequestAccountabilityTests(TestCase):
    def setUp(self):
        self.local = Local.objects.create(name="TEST LOCAL")
        self.client_record = Client.objects.create(
            account_number="90001",
            client_name="TEST CLIENT",
            local=self.local,
        )
        User = get_user_model()
        self.processor = User.objects.create_superuser(
            username="processor",
            email="processor@example.com",
            password="test-password",
        )
        self.editor = User.objects.create_superuser(
            username="editor",
            email="editor@example.com",
            password="test-password",
        )
        self.web = WebClient()

    def make_request(self, status=RequestRecord.Status.PROCESSING, processed_by=None):
        return RequestRecord.objects.create(
            client=self.client_record,
            account_number="90001",
            client_name="TEST CLIENT",
            request_type=RequestRecord.RequestType.ACTIVATION,
            request_date=date(2026, 10, 6),
            local=self.local,
            status=status,
            created_by=self.processor,
            processed_by=processed_by,
        )

    def test_remarks_edit_does_not_replace_processor(self):
        from django.utils import timezone
        from .models import RequestActivity

        record = self.make_request(
            status=RequestRecord.Status.COMPLETED,
            processed_by=self.processor,
        )
        original_time = timezone.now()
        record.processed_at = original_time
        record.save(update_fields=["processed_at"])

        self.web.force_login(self.editor)
        response = self.web.post(
            reverse("request_edit", args=[record.pk]),
            {
                "client_entry": "90001 - TEST CLIENT",
                "request_type": RequestRecord.RequestType.ACTIVATION,
                "request_date": "2026-10-06",
                "local": self.local.pk,
                "status": RequestRecord.Status.COMPLETED,
                "remarks": "Editor only changed remarks",
            },
        )
        self.assertEqual(response.status_code, 302)

        record.refresh_from_db()
        self.assertEqual(record.processed_by, self.processor)
        self.assertEqual(record.processed_at, original_time)
        self.assertEqual(record.last_updated_by, self.editor)

        activity = record.activities.get(action=RequestActivity.Action.UPDATED)
        self.assertEqual(activity.user, self.editor)
        self.assertIn("Remarks", activity.details)

    def test_complete_is_idempotent_and_keeps_original_processor(self):
        from django.utils import timezone
        from .models import RequestActivity

        record = self.make_request(
            status=RequestRecord.Status.COMPLETED,
            processed_by=self.processor,
        )
        original_time = timezone.now()
        record.processed_at = original_time
        record.save(update_fields=["processed_at"])

        self.web.force_login(self.editor)
        response = self.web.post(reverse("request_complete", args=[record.pk]))
        self.assertEqual(response.status_code, 302)

        record.refresh_from_db()
        self.assertEqual(record.processed_by, self.processor)
        self.assertEqual(record.processed_at, original_time)
        self.assertEqual(
            record.activities.filter(action=RequestActivity.Action.COMPLETED).count(),
            0,
        )

    def test_processing_to_completed_records_processor_time_and_history(self):
        from .models import RequestActivity

        record = self.make_request()
        self.web.force_login(self.editor)

        response = self.web.post(reverse("request_complete", args=[record.pk]))
        self.assertEqual(response.status_code, 302)

        record.refresh_from_db()
        self.assertEqual(record.status, RequestRecord.Status.COMPLETED)
        self.assertEqual(record.processed_by, self.editor)
        self.assertIsNotNone(record.processed_at)
        self.assertEqual(record.last_updated_by, self.editor)

        activity = record.activities.get(action=RequestActivity.Action.COMPLETED)
        self.assertEqual(activity.user, self.editor)

    def test_reopen_then_recomplete_preserves_transition_history(self):
        from django.utils import timezone
        from .models import RequestActivity

        record = self.make_request(
            status=RequestRecord.Status.COMPLETED,
            processed_by=self.processor,
        )
        record.processed_at = timezone.now()
        record.save(update_fields=["processed_at"])

        self.web.force_login(self.editor)
        reopen = self.web.post(
            reverse("request_edit", args=[record.pk]),
            {
                "client_entry": "90001 - TEST CLIENT",
                "request_type": RequestRecord.RequestType.ACTIVATION,
                "request_date": "2026-10-06",
                "local": self.local.pk,
                "status": RequestRecord.Status.PROCESSING,
                "remarks": "Needs another check",
            },
        )
        self.assertEqual(reopen.status_code, 302)

        record.refresh_from_db()
        self.assertIsNone(record.processed_by)
        self.assertIsNone(record.processed_at)
        self.assertTrue(
            record.activities.filter(
                action=RequestActivity.Action.REOPENED,
                user=self.editor,
            ).exists()
        )

        self.web.force_login(self.processor)
        complete = self.web.post(reverse("request_complete", args=[record.pk]))
        self.assertEqual(complete.status_code, 302)

        record.refresh_from_db()
        self.assertEqual(record.processed_by, self.processor)
        self.assertEqual(
            record.activities.filter(action=RequestActivity.Action.COMPLETED).count(),
            1,
        )
        self.assertEqual(
            record.activities.filter(action=RequestActivity.Action.REOPENED).count(),
            1,
        )


class SecurityAndFilterStabilityTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.no_permission_user = User.objects.create_user(
            username="no-permission",
            password="test-password",
        )
        self.admin = User.objects.create_superuser(
            username="security-admin",
            email="security-admin@example.com",
            password="test-password",
        )
        self.local = Local.objects.create(name="SECURITY TEST LOCAL")
        self.web = WebClient()

    def test_dashboard_and_settings_require_request_view_permission(self):
        self.web.force_login(self.no_permission_user)

        self.assertEqual(self.web.get(reverse("dashboard")).status_code, 403)
        self.assertEqual(self.web.get(reverse("settings")).status_code, 403)

    def test_invalid_date_and_local_filters_do_not_raise_server_errors(self):
        self.web.force_login(self.admin)
        list_routes = [
            "activation_list",
            "reactivation_list",
            "reconnection_list",
            "change_plan_list",
            "disconnection_list",
        ]

        for route_name in list_routes:
            with self.subTest(route=route_name):
                response = self.web.get(
                    reverse(route_name),
                    {
                        "start_date": "abc",
                        "end_date": "not-a-date",
                        "local": "x",
                    },
                )
                self.assertEqual(response.status_code, 200)

    def test_invalid_export_filters_do_not_raise_server_errors(self):
        self.web.force_login(self.admin)
        export_routes = [
            "activation_export",
            "reactivation_export",
            "reconnection_export",
            "change_plan_export",
            "disconnection_export",
        ]

        for route_name in export_routes:
            with self.subTest(route=route_name):
                response = self.web.get(
                    reverse(route_name),
                    {
                        "start_date": "abc",
                        "end_date": "not-a-date",
                        "local": "x",
                    },
                )
                self.assertEqual(response.status_code, 200)
                self.assertTrue(
                    response["Content-Type"].startswith("text/csv")
                )


class ListPerformanceAndPaginationTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.local = Local.objects.create(name="PERFORMANCE LOCAL")
        self.client_record = Client.objects.create(
            account_number="PERF-001",
            client_name="PERFORMANCE CLIENT",
            local=self.local,
        )
        self.user = get_user_model().objects.create_superuser(
            username="performance-admin",
            email="performance@example.com",
            password="test-password",
        )
        self.web = WebClient()
        self.web.force_login(self.user)

    def _create_activations(self, start, stop):
        RequestRecord.objects.bulk_create([
            RequestRecord(
                client=self.client_record,
                account_number=f"PERF-{number:03d}",
                client_name=f"PERFORMANCE CLIENT {number:03d}",
                request_type=RequestRecord.RequestType.ACTIVATION,
                request_date=date(2026, 10, 6),
                local=self.local,
                status=RequestRecord.Status.COMPLETED,
                created_by=self.user,
                processed_by=self.user,
            )
            for number in range(start, stop)
        ])

    def test_activation_list_paginates_at_25_and_preserves_full_count(self):
        self._create_activations(1, 61)

        response = self.web.get(
            reverse("activation_list"),
            {"start_date": "2026-10-06", "end_date": "2026-10-06"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_entries"], 60)
        self.assertEqual(len(response.context["activations"]), 25)
        self.assertEqual(response.context["page_obj"].paginator.num_pages, 3)

        page_two = self.web.get(
            reverse("activation_list"),
            {
                "start_date": "2026-10-06",
                "end_date": "2026-10-06",
                "page": "2",
            },
        )
        self.assertEqual(page_two.status_code, 200)
        self.assertEqual(page_two.context["page_obj"].number, 2)
        self.assertEqual(len(page_two.context["activations"]), 25)

    def test_print_all_keeps_all_filtered_rows(self):
        self._create_activations(1, 41)
        response = self.web.get(
            reverse("activation_list"),
            {
                "start_date": "2026-10-06",
                "end_date": "2026-10-06",
                "all": "1",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["print_all"])
        self.assertIsNone(response.context["page_obj"])
        self.assertEqual(len(response.context["activations"]), 40)

    def test_activation_query_count_does_not_grow_per_row(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self._create_activations(1, 11)
        url = reverse("activation_list")
        params = {"start_date": "2026-10-06", "end_date": "2026-10-06"}

        with CaptureQueriesContext(connection) as small_context:
            response = self.web.get(url, params)
            self.assertEqual(response.status_code, 200)
        small_count = len(small_context)

        self._create_activations(11, 51)
        with CaptureQueriesContext(connection) as large_context:
            response = self.web.get(url, params)
            self.assertEqual(response.status_code, 200)
        large_count = len(large_context)

        # Pagination caps rendered rows at 25 and select_related() prevents
        # Local/User foreign keys from adding queries per displayed record.
        self.assertLessEqual(large_count, small_count + 2)

    def test_requests_requires_record_view_permission(self):
        user = get_user_model().objects.create_user(
            username="request-no-permission",
            password="test-password",
        )
        self.web.force_login(user)
        self.assertEqual(self.web.get(reverse("request_list")).status_code, 403)


class SharedListBehaviorTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="list-editor", email="lists@example.com", password="test-password"
        )
        self.local = Local.objects.create(name="LIST LOCAL")
        self.client_record = Client.objects.create(account_number="10000", client_name="LIST CLIENT", local=self.local)
        self.web = WebClient()
        self.web.force_login(self.user)

    def test_each_category_keeps_labels_counters_exports_and_processor(self):
        cases = [
            ("activation", RequestRecord.RequestType.ACTIVATION, "Activated"),
            ("reactivation", RequestRecord.RequestType.REACTIVATION, "Reactivated"),
            ("reconnection", RequestRecord.RequestType.RECONNECTION, "Reconnected"),
            ("change_plan", RequestRecord.RequestType.UPGRADE, "Upgraded"),
            ("change_plan", RequestRecord.RequestType.DOWNGRADE, "Downgraded"),
            ("disconnection", RequestRecord.RequestType.DISCONNECTION, "Disconnected"),
        ]
        for category, kind, label in cases:
            RequestRecord.objects.create(
                client=self.client_record, account_number="10000", client_name="LIST CLIENT",
                local=self.local, request_date=date(2026, 10, 1), request_type=kind,
                status=RequestRecord.Status.COMPLETED, created_by=self.user, processed_by=self.user,
            )
        params = {"start_date": "2026-10-01", "end_date": "2026-10-01", "sort": "processed_by", "direction": "desc"}
        for category, kind, label in cases:
            with self.subTest(category=category, kind=kind):
                response = self.web.get(reverse(category + "_list"), params)
                self.assertTemplateUsed(response, "records/record_list.html")
                self.assertContains(response, label)
                self.assertContains(response, "list-editor")
                self.assertEqual(response.context["total_entries"], 2 if category == "change_plan" else 1)
                export = self.web.get(reverse(category + "_export"), params)
                self.assertIn(label, export.content.decode("utf-8-sig"))

    def test_missing_processor_does_not_invent_completion_attribution(self):
        RequestRecord.objects.create(
            client=self.client_record, account_number="10000", client_name="LIST CLIENT",
            local=self.local, request_date=date(2026, 10, 1), request_type=RequestRecord.RequestType.DISCONNECTION,
            status=RequestRecord.Status.COMPLETED, created_by=self.user,
        )
        response = self.web.get(reverse("disconnection_list"), {"start_date": "2026-10-01"})
        # The user appears once in the sidebar, but must not be substituted for
        # the missing processor in the table cell.
        self.assertContains(response, "<td>-</td>", html=True)
        self.assertNotContains(response, "<td>list-editor</td>", html=True)
