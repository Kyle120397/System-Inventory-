from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client as WebClient
from django.test import TestCase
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

    def test_dashboard_requires_records_access_but_personal_settings_does_not(self):
        self.web.force_login(self.no_permission_user)

        self.assertEqual(self.web.get(reverse("dashboard")).status_code, 403)
        self.assertEqual(self.web.get(reverse("settings")).status_code, 200)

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
                self.assertTrue(response["Content-Type"].startswith("text/csv"))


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
        RequestRecord.objects.bulk_create(
            [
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
            ]
        )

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
        self.client_record = Client.objects.create(
            account_number="10000", client_name="LIST CLIENT", local=self.local
        )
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
                client=self.client_record,
                account_number="10000",
                client_name="LIST CLIENT",
                local=self.local,
                request_date=date(2026, 10, 1),
                request_type=kind,
                status=RequestRecord.Status.COMPLETED,
                created_by=self.user,
                processed_by=self.user,
            )
        params = {
            "start_date": "2026-10-01",
            "end_date": "2026-10-01",
            "sort": "processed_by",
            "direction": "desc",
        }
        for category, kind, label in cases:
            with self.subTest(category=category, kind=kind):
                response = self.web.get(reverse(category + "_list"), params)
                self.assertTemplateUsed(response, "records/record_list.html")
                self.assertContains(response, label)
                self.assertContains(response, "list-editor")
                self.assertEqual(
                    response.context["total_entries"],
                    2 if category == "change_plan" else 1,
                )
                export = self.web.get(reverse(category + "_export"), params)
                self.assertIn(label, export.content.decode("utf-8-sig"))

    def test_rows_carry_account_and_local_for_narrow_screens(self):
        RequestRecord.objects.create(
            client=self.client_record, account_number="10000", client_name="LIST CLIENT",
            local=self.local, request_date=date(2026, 10, 1),
            request_type=RequestRecord.RequestType.DISCONNECTION, status=RequestRecord.Status.PROCESSING,
            created_by=self.user,
        )
        response = self.web.get(reverse("disconnection_list"), {"start_date": "2026-10-01"})
        # Shown under the client name when the Account and Local columns are hidden.
        self.assertContains(response, '<span class="records-row-sub" aria-hidden="true">10000 · LIST LOCAL</span>', html=True)
        self.assertContains(response, '<th scope="col" class="cell-id">Account</th>', html=True)
        self.assertContains(response, 'class="cell-notes is-empty"')

    def test_missing_processor_does_not_invent_completion_attribution(self):
        RequestRecord.objects.create(
            client=self.client_record,
            account_number="10000",
            client_name="LIST CLIENT",
            local=self.local,
            request_date=date(2026, 10, 1),
            request_type=RequestRecord.RequestType.DISCONNECTION,
            status=RequestRecord.Status.COMPLETED,
            created_by=self.user,
        )
        response = self.web.get(
            reverse("disconnection_list"), {"start_date": "2026-10-01"}
        )
        # The user appears once in the sidebar, but must not be substituted for
        # the missing processor in the table cell.
        self.assertContains(response, '<td class="cell-person" data-label="Processed by">-</td>', html=True)
        self.assertNotContains(response, '<td class="cell-person">list-editor</td>', html=True)


class RequestDialogWorkflowTests(TestCase):
    """The modal endpoints keep the same permission and attribution contracts."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Permission

        from .models import RequestActivity

        User = get_user_model()
        cls.editor = User.objects.create_superuser(
            "dialog-editor", "editor@example.com", "test-password"
        )
        cls.processor = User.objects.create_superuser(
            "dialog-processor", "processor@example.com", "test-password"
        )
        cls.viewer = User.objects.create_user("dialog-viewer", password="test-password")
        cls.viewer.user_permissions.add(
            Permission.objects.get(codename="view_requestrecord")
        )
        cls.no_permission = User.objects.create_user(
            "dialog-no-access", password="test-password"
        )
        cls.local = Local.objects.create(name="DIALOG LOCAL")
        cls.other_local = Local.objects.create(name="DIALOG OTHER LOCAL")
        cls.client_record = Client.objects.create(
            account_number="88001", client_name="CURRENT CLIENT NAME", local=cls.local
        )
        cls.record = RequestRecord.objects.create(
            client=cls.client_record,
            account_number="88001",
            client_name="HISTORICAL CLIENT NAME",
            request_type=RequestRecord.RequestType.ACTIVATION,
            request_date=date(2026, 10, 6),
            local=cls.local,
            status=RequestRecord.Status.PROCESSING,
            remarks="Original remarks",
            created_by=cls.processor,
            last_updated_by=cls.processor,
        )
        RequestActivity.objects.create(
            request_record=cls.record,
            user=cls.processor,
            action="created",
            details="Request created.",
        )

    def setUp(self):
        self.web = WebClient()
        self.web.force_login(self.editor)
        self.headers = {"X-Records-Dialog": "1"}
        self.source = (
            reverse("activation_list")
            + "?start_date=2026-10-01&end_date=2026-10-31&local="
            + str(self.local.pk)
            + "&search=HISTORICAL&sort=status&direction=desc&page=2"
        )

    def form_data(self, **changes):
        data = {
            "client_entry": "88001 - HISTORICAL CLIENT NAME",
            "request_type": "activation",
            "request_date": "2026-10-06",
            "local": self.local.pk,
            "status": "processing",
            "remarks": "Updated from dialog",
            "return_to": self.source,
        }
        data.update(changes)
        return data

    def test_viewer_can_read_details_and_history_without_edit_actions(self):
        self.web.force_login(self.viewer)
        response = self.web.get(
            reverse("request_detail", args=[self.record.pk]), headers=self.headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Records-Dialog"], "1")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(response, "HISTORICAL CLIENT NAME")
        self.assertNotContains(response, "CURRENT CLIENT NAME")
        self.assertContains(response, "Request created.")
        self.assertNotContains(response, "Edit request")
        self.assertNotContains(response, "data-records-complete")
        self.assertNotContains(response, "<!DOCTYPE")

    def test_permission_checks_apply_to_every_dialog_and_mutation(self):
        self.web.force_login(self.viewer)
        routes = [
            ("request_new", []),
            ("request_edit", [self.record.pk]),
            ("request_complete_confirm", [self.record.pk]),
        ]
        for route, args in routes:
            with self.subTest(route=route):
                self.assertEqual(
                    self.web.get(
                        reverse(route, args=args), headers=self.headers
                    ).status_code,
                    403,
                )
        for route, args in [
            ("request_new", []),
            ("request_edit", [self.record.pk]),
            ("request_complete", [self.record.pk]),
        ]:
            with self.subTest(post=route):
                self.assertEqual(
                    self.web.post(
                        reverse(route, args=args),
                        self.form_data(),
                        headers=self.headers,
                    ).status_code,
                    403,
                )
        self.web.force_login(self.no_permission)
        self.assertEqual(
            self.web.get(
                reverse("request_detail", args=[self.record.pk]), headers=self.headers
            ).status_code,
            403,
        )
        self.assertEqual(RequestRecord.objects.count(), 1)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")

    def test_sign_in_is_required_for_detail_fragments(self):
        response = WebClient().get(
            reverse("request_detail", args=[self.record.pk]), headers=self.headers
        )
        self.assertEqual(response.status_code, 302)

    def test_duplicate_validation_keeps_entered_values_without_writing(self):
        response = self.web.post(
            reverse("request_new"), self.form_data(), headers=self.headers
        )
        self.assertEqual(response.status_code, 422)
        self.assertContains(response, "already has this request type", status_code=422)
        self.assertContains(response, "Updated from dialog", status_code=422)
        self.assertEqual(RequestRecord.objects.count(), 1)
        self.client_record.refresh_from_db()
        self.assertEqual(self.client_record.client_name, "CURRENT CLIENT NAME")

    def test_new_dialog_saves_snapshot_and_returns_filtered_location(self):
        response = self.web.post(
            reverse("request_new"),
            self.form_data(request_type="downgrade", local=self.other_local.pk),
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["saved"])
        self.assertEqual(response.json()["return_to"], self.source)
        record = RequestRecord.objects.get(request_type="downgrade")
        self.assertEqual(record.client_name, "HISTORICAL CLIENT NAME")
        self.assertEqual(record.local, self.other_local)
        self.assertEqual(record.created_by, self.editor)
        self.assertTrue(
            record.activities.filter(action="created", user=self.editor).exists()
        )
        self.client_record.refresh_from_db()
        self.assertEqual(self.client_record.client_name, "CURRENT CLIENT NAME")
        self.assertEqual(self.client_record.local, self.local)

    def test_save_and_another_preserves_choices_and_clears_account_and_remarks(self):
        response = self.web.post(
            reverse("request_new"),
            self.form_data(
                request_type="downgrade",
                status="completed",
                local=self.other_local.pk,
                save_action="another",
            ),
            headers=self.headers,
        )
        html = response.json()["dialog_html"]
        self.assertIn('value="downgrade" selected', html)
        self.assertIn('value="completed" selected', html)
        self.assertIn(f'value="{self.other_local.pk}" selected', html)
        self.assertIn('value="2026-10-06"', html)
        self.assertNotIn('value="88001 - HISTORICAL CLIENT NAME"', html)
        self.assertNotIn("Updated from dialog", html)
        record = RequestRecord.objects.get(request_type="downgrade")
        self.assertEqual(record.processed_by, self.editor)
        self.assertIsNotNone(record.processed_at)
        self.assertEqual(record.activities.count(), 2)

    def test_invalid_edit_keeps_original_data_and_processor(self):
        response = self.web.post(
            reverse("request_edit", args=[self.record.pk]),
            self.form_data(client_entry="invalid", status="completed"),
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 422)
        self.assertContains(response, "Account ID - Client Name", status_code=422)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")
        self.assertEqual(self.record.remarks, "Original remarks")
        self.assertIsNone(self.record.processed_by)
        self.assertEqual(self.record.activities.count(), 1)

    def test_edit_fallback_returns_to_exact_category_filters_and_page(self):
        response = self.web.post(
            reverse("request_edit", args=[self.record.pk]), self.form_data()
        )
        self.assertRedirects(response, self.source, fetch_redirect_response=False)

    def test_return_locations_reject_external_and_non_records_destinations(self):
        unsafe = [
            "https://example.com/records/",
            "//example.com/records/",
            "/admin/",
            "/records/requests/\\example.com",
            "javascript:alert(1)",
            "///example.com/records/requests/",
            "/records/requests/\n",
        ]
        for target in unsafe:
            with self.subTest(target=target):
                response = self.web.post(
                    reverse("request_edit", args=[self.record.pk]),
                    self.form_data(return_to=target),
                    headers=self.headers,
                )
                self.assertEqual(response.json()["return_to"], reverse("request_list"))

    def test_legacy_confirmation_get_shows_details_without_completing(self):
        response = self.web.get(
            reverse("request_complete_confirm", args=[self.record.pk]),
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Original remarks")
        self.assertContains(response, "Request details")
        self.assertNotContains(response, "Review before completing")
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")
        self.assertEqual(
            self.web.get(
                reverse("request_complete", args=[self.record.pk])
            ).status_code,
            405,
        )

    def test_completion_appends_note_and_records_accountability_once(self):
        response = self.web.post(
            reverse("request_complete", args=[self.record.pk]),
            {"completion_note": "Confirmed with client", "return_to": self.source},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["return_to"], self.source)
        self.record.refresh_from_db()
        original_time = self.record.processed_at
        self.assertEqual(self.record.status, "completed")
        self.assertEqual(self.record.processed_by, self.editor)
        self.assertEqual(self.record.remarks, "Original remarks\nConfirmed with client")
        self.assertTrue(
            self.record.activities.filter(action="completed", user=self.editor).exists()
        )
        self.web.force_login(self.processor)
        repeat = self.web.post(
            reverse("request_complete", args=[self.record.pk]),
            {"completion_note": "Do not append twice"},
            headers=self.headers,
        )
        self.assertEqual(repeat.status_code, 200)
        self.record.refresh_from_db()
        self.assertEqual(self.record.processed_at, original_time)
        self.assertEqual(self.record.processed_by, self.editor)
        self.assertEqual(self.record.remarks, "Original remarks\nConfirmed with client")
        self.assertEqual(self.record.activities.filter(action="completed").count(), 1)

    def test_invalid_completion_note_does_not_complete_or_replace_remarks(self):
        response = self.web.post(
            reverse("request_complete", args=[self.record.pk]),
            {"completion_note": "x" * 2001},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 422)
        self.assertContains(response, "at most 2000 characters", status_code=422)
        self.record.refresh_from_db()
        self.assertEqual(self.record.status, "processing")
        self.assertEqual(self.record.remarks, "Original remarks")
        self.assertEqual(self.record.activities.count(), 1)

    def test_forms_and_details_have_standalone_fallback_pages(self):
        for route, args in [
            ("request_new", []),
            ("request_detail", [self.record.pk]),
            ("request_edit", [self.record.pk]),
            ("request_complete_confirm", [self.record.pk]),
        ]:
            with self.subTest(route=route):
                response = self.web.get(
                    reverse(route, args=args), {"return_to": self.source}
                )
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "<!DOCTYPE html>")
                self.assertContains(response, "Back to list")
                self.assertEqual(response.context["return_to"], self.source)

    def test_history_is_limited_and_user_content_is_escaped(self):
        from .models import RequestActivity

        for number in range(55):
            RequestActivity.objects.create(
                request_record=self.record,
                user=self.processor,
                action="updated",
                details=f"audit-event-{number:02d}",
            )
        self.record.remarks = '<script>alert("not executable")</script>'
        self.record.save()
        response = self.web.get(
            reverse("request_detail", args=[self.record.pk]), headers=self.headers
        )
        self.assertEqual(len(response.context["activities"]), 50)
        self.assertContains(response, "audit-event-54")
        self.assertNotContains(response, "audit-event-00")
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, "<script>alert(")

    def test_ajax_forms_keep_csrf_protection(self):
        web = WebClient(enforce_csrf_checks=True)
        web.force_login(self.editor)
        response = web.post(
            reverse("request_new"),
            self.form_data(request_type="downgrade"),
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 403)
        web.get(reverse("request_new"), headers=self.headers)
        token = web.cookies["csrftoken"].value
        response = web.post(
            reverse("request_new"),
            self.form_data(request_type="downgrade"),
            headers={**self.headers, "X-CSRFToken": token},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["saved"])

    def test_remarks_only_audit_lists_only_remarks(self):
        for dialog in (False, True):
            with self.subTest(dialog=dialog):
                previous_remarks = self.record.remarks
                new_remarks = f"Remarks-only edit {dialog}"
                response = self.web.post(
                    reverse("request_edit", args=[self.record.pk]),
                    self.form_data(remarks=new_remarks),
                    headers=self.headers if dialog else {},
                )
                self.assertEqual(response.status_code, 200 if dialog else 302)
                self.assertEqual(
                    self.record.activities.latest("pk").details,
                    f"Changed: Remarks\nBefore: {previous_remarks}\nAfter: {new_remarks}",
                )
                self.record.refresh_from_db()
                self.assertEqual(self.record.account_number, "88001")
                self.assertEqual(self.record.client_name, "HISTORICAL CLIENT NAME")
                self.client_record.refresh_from_db()
                self.assertEqual(self.client_record.client_name, "CURRENT CLIENT NAME")
                history = self.web.get(
                    reverse("request_detail", args=[self.record.pk]),
                    headers=self.headers,
                )
                self.assertContains(history, "Changed: Remarks")
                self.assertContains(history, new_remarks)
                self.assertNotContains(history, "Before:")
                self.assertNotContains(history, "After:")
                self.assertNotContains(history, "Request updated.")
                self.assertNotContains(history, "Changed: Client / Account")

    def test_unchanged_save_has_no_changed_field_labels(self):
        data = self.form_data(remarks="Original remarks")
        form = RequestForm(data=data, instance=self.record)
        self.assertEqual(form.changed_data, [])
        self.assertTrue(form.is_valid(), form.errors)
        activity_count = self.record.activities.count()
        response = self.web.post(
            reverse("request_edit", args=[self.record.pk]), data, headers=self.headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.record.activities.count(), activity_count)
        self.assertEqual(response.json()["message"], "No changes to save.")

    def test_account_separator_spacing_does_not_count_as_identity_change(self):
        for entry in (
            "88001-HISTORICAL CLIENT NAME",
            "88001 -HISTORICAL CLIENT NAME",
            "88001- HISTORICAL CLIENT NAME",
            "  88001   -   HISTORICAL CLIENT NAME  ",
        ):
            with self.subTest(entry=entry):
                activity_count = self.record.activities.count()
                response = self.web.post(
                    reverse("request_edit", args=[self.record.pk]),
                    self.form_data(client_entry=entry, remarks="Original remarks"),
                    headers=self.headers,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.record.activities.count(), activity_count)
                self.record.refresh_from_db()
                self.assertEqual(self.record.account_number, "88001")
                self.assertEqual(self.record.client_name, "HISTORICAL CLIENT NAME")

    def test_real_client_name_edit_is_still_audited(self):
        response = self.web.post(
            reverse("request_edit", args=[self.record.pk]),
            self.form_data(
                client_entry="88001 - RENAMED REQUEST CLIENT",
                remarks="Original remarks",
            ),
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.record.activities.latest("pk").details,
            "Changed: Client / Account",
        )
        self.record.refresh_from_db()
        self.assertEqual(self.record.client_name, "RENAMED REQUEST CLIENT")
        self.client_record.refresh_from_db()
        self.assertEqual(self.client_record.client_name, "CURRENT CLIENT NAME")

    def test_real_account_number_edit_is_still_audited(self):
        response = self.web.post(
            reverse("request_edit", args=[self.record.pk]),
            self.form_data(
                client_entry="88002 - HISTORICAL CLIENT NAME",
                remarks="Original remarks",
            ),
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.record.activities.latest("pk").details,
            "Changed: Client / Account",
        )
        self.record.refresh_from_db()
        self.assertEqual(self.record.account_number, "88002")
        self.assertEqual(self.record.client_name, "HISTORICAL CLIENT NAME")
        self.assertNotEqual(self.record.client_id, self.client_record.pk)


class InlineRequestEntryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Permission

        cls.local = Local.objects.create(name="INLINE LOCAL")
        cls.editor = get_user_model().objects.create_superuser(
            username="inline-editor", password="test-password"
        )
        cls.viewer = get_user_model().objects.create_user(username="inline-viewer")
        cls.viewer.user_permissions.add(Permission.objects.get(codename="view_requestrecord"))

    def setUp(self):
        self.web = WebClient()
        self.web.force_login(self.editor)

    def data(self, **changes):
        data = {
            "inline_entry": "1", "client_entry": "99128 - VIBER CLIENT",
            "request_type": "reconnection", "request_date": "2026-10-19",
            "local": self.local.pk, "status": "processing", "remarks": "Pasted from Viber",
        }
        data.update(changes)
        return data

    def test_requests_form_is_inline_with_distinct_field_ids(self):
        response = self.web.get(reverse("request_list"))
        self.assertContains(response, 'data-request-entry-form')
        self.assertContains(response, 'id="request_entry_client_entry"')
        self.assertNotContains(response, 'data-records-new')
        self.assertContains(response, 'data-processing-count')
        self.assertEqual(response.context["entry_form"]["status"].value(), "processing")

    def test_one_save_keeps_choices_and_prepares_empty_next_client(self):
        response = self.web.post(reverse("request_list"), self.data(), follow=True)
        self.assertEqual(response.redirect_chain, [("/records/requests/?entry=ready#request-entry", 302)])
        record = RequestRecord.objects.get()
        self.assertEqual(record.account_number, "99128")
        self.assertEqual(record.client_name, "VIBER CLIENT")
        self.assertEqual(record.created_by, self.editor)
        self.assertEqual(record.activities.get().action, "created")
        form = response.context["entry_form"]
        self.assertFalse(form.is_bound)
        self.assertFalse(form["client_entry"].value())
        self.assertFalse(form["remarks"].value())
        for name in ["request_type", "request_date", "local", "status"]:
            self.assertEqual(str(form[name].value()), str(self.data()[name]))
        self.assertContains(response, "Ready for the next client.")
        self.assertContains(response, "data-entry-ready")

    def test_invalid_submission_keeps_inline_form_and_pasted_values(self):
        response = self.web.post(reverse("request_list"), self.data(client_entry="Missing separator"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "records/request_list.html")
        self.assertIn("client_entry", response.context["entry_form"].errors)
        self.assertEqual(response.context["entry_form"]["remarks"].value(), "Pasted from Viber")
        self.assertContains(response, "data-entry-errors")
        self.assertContains(response, "data-processing-count")
        self.assertFalse(RequestRecord.objects.exists())

    def test_duplicate_is_rejected_without_creating_another_request(self):
        self.web.post(reverse("request_list"), self.data())
        response = self.web.post(reverse("request_list"), self.data())
        self.assertEqual(RequestRecord.objects.count(), 1)
        self.assertIn("client_entry", response.context["entry_form"].errors)
        self.assertContains(response, "already has this request type")

    def test_viewer_cannot_add_even_by_posting_hidden_form_fields(self):
        self.web.force_login(self.viewer)
        response = self.web.get(reverse("request_list"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "data-request-entry-form")
        response = self.web.post(reverse("request_list"), self.data())
        self.assertEqual(response.status_code, 403)
        self.assertFalse(RequestRecord.objects.exists())

    def test_inline_save_requires_csrf(self):
        web = WebClient(enforce_csrf_checks=True)
        web.force_login(self.editor)
        self.assertEqual(web.post(reverse("request_list"), self.data()).status_code, 403)
        self.assertFalse(RequestRecord.objects.exists())


class DashboardTests(TestCase):
    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        self.user = get_user_model().objects.create_superuser(
            username="dash", email="dash@example.com", password="test-password", first_name="Carl"
        )
        self.local = Local.objects.create(name="Megatower 1")
        self.today = timezone.localdate()
        client = Client.objects.create(account_number="1", client_name="One", local=self.local)

        def make(days_ago, request_type, status, name):
            return RequestRecord.objects.create(
                client=client, account_number="1", client_name=name, local=self.local,
                request_date=self.today - timedelta(days=days_ago), request_type=request_type,
                status=status, created_by=self.user,
                processed_by=self.user if status == RequestRecord.Status.COMPLETED else None,
            )

        T, S = RequestRecord.RequestType, RequestRecord.Status
        make(0, T.ACTIVATION, S.COMPLETED, "Done today")
        make(0, T.UPGRADE, S.PROCESSING, "Upgrade today")
        for days in range(1, 8):
            make(days, T.RECONNECTION, S.PROCESSING, f"Waiting {days}")
        self.web = WebClient()
        self.web.force_login(self.user)

    def test_today_counts_and_queue_preview(self):
        response = self.web.get(reverse("dashboard"))
        ctx = response.context
        self.assertEqual((ctx["total_today"], ctx["completed_today"], ctx["processing_today"]), (2, 1, 1))
        counts = {item["label"]: item["count"] for item in ctx["request_types"]}
        self.assertEqual(counts, {"Activation": 1, "Reactivation": 0, "Reconnection": 0,
                                  "Change plan": 1, "Disconnection": 0})
        # Oldest first, six shown, the rest counted.
        queue = ctx["oldest_processing"]
        self.assertEqual([item.client_name for item in queue][:2], ["Waiting 7", "Waiting 6"])
        self.assertEqual((len(queue), ctx["queue_more"], ctx["processing_total"]), (6, 2, 8))
        self.assertEqual(queue[0].days_waiting, 7)
        self.assertContains(response, "2 more in the queue")
        self.assertContains(response, "7 days")
        self.assertNotContains(response, 'data-records-complete')  # information only
        self.assertContains(response, "Activation · Megatower 1")
        self.assertContains(response, "· Carl")  # first name, not the username

    def test_empty_queue(self):
        RequestRecord.objects.update(status=RequestRecord.Status.COMPLETED)
        response = self.web.get(reverse("dashboard"))
        self.assertContains(response, "The queue is clear.")
        self.assertNotContains(response, "more in the queue")


class DashboardActivationChartTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="chart", email="chart@example.com", password="test-password"
        )
        self.local = Local.objects.create(name="Laurel 1")
        client = Client.objects.create(account_number="9", client_name="Nine", local=self.local)
        for when, kind in [(date(2026, 3, 2), "activation"), (date(2026, 3, 2), "activation"),
                           (date(2026, 3, 9), "activation"), (date(2026, 8, 1), "activation"),
                           (date(2026, 3, 2), "reconnection")]:
            RequestRecord.objects.create(
                client=client, account_number="9", client_name="Nine", local=self.local,
                request_date=when, request_type=kind, created_by=self.user,
            )
        self.web = WebClient()
        self.web.force_login(self.user)

    def test_month_view_counts_activations_per_day(self):
        chart = self.web.get(reverse("dashboard"), {"chart": "month", "month": "2026-03"}).context["activation_chart"]
        self.assertEqual((chart["mode"], chart["label"], chart["columns"], chart["total"], chart["peak"]),
                         ("month", "March 2026", 31, 3, 2))
        self.assertEqual(chart["bars"][1]["value"], 2)  # Mar 2; the reconnection is not counted
        self.assertEqual(chart["bars"][1]["url"], reverse("activation_list") + "?start_date=2026-03-02&end_date=2026-03-02")
        self.assertEqual(chart["busiest"]["name"], "Mon, Mar 2")

    def test_year_view_counts_per_month_and_bad_input_falls_back(self):
        response = self.web.get(reverse("dashboard"), {"chart": "year", "year": "2026"})
        chart = response.context["activation_chart"]
        self.assertEqual((chart["mode"], chart["columns"], chart["total"]), ("year", 12, 4))
        self.assertEqual((chart["bars"][2]["value"], chart["bars"][7]["value"]), (3, 1))
        self.assertEqual(chart["bars"][2]["url"], reverse("activation_list") + "?start_date=2026-03-01&end_date=2026-03-31")
        self.assertContains(response, "Request queue")
        fallback = self.web.get(reverse("dashboard"), {"chart": "year", "year": "abc"}).context["activation_chart"]
        self.assertEqual(fallback["mode"], "year")
        month_default = self.web.get(reverse("dashboard"), {"month": "nonsense"}).context["activation_chart"]
        self.assertEqual(month_default["mode"], "month")
