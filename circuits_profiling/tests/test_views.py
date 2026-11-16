from datetime import date
from io import StringIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import (
    CircuitAttachment,
    CircuitTicket,
    CorporateCircuit,
    TransportCircuit,
)


class CircuitViewPackageTests(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.override = override_settings(MEDIA_ROOT=self.directory.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.user = get_user_model().objects.create_user(username="circuit-engineer")
        self.user.user_permissions.add(*Permission.objects.filter(content_type__app_label="circuits_profiling").exclude(codename__startswith="delete_"))
        self.web = Client()
        self.web.force_login(self.user)
        self.corporate = CorporateCircuit.objects.create(
            company_name="Test Corporate",
            circuit_id="CORP-1",
            activation_date=date(2026, 10, 1),
        )
        self.transport = TransportCircuit.objects.create(
            company_name="Test Transport",
            circuit_id="TRANS-1",
            activation_date=date(2026, 10, 1),
        )
        # Create a closed ticket
        self.closed_ticket = CircuitTicket.objects.create(
            content_object=self.corporate,
            description="Closed ticket",
            ticket_number="TICK-000001",
            status="closed",
            closed_at=timezone.now(),
            closed_by=self.user,
        )
        # Create an open ticket
        self.open_ticket = CircuitTicket.objects.create(
            content_object=self.corporate,
            description="Open ticket",
            ticket_number="TICK-000002",
            status="open",
        )
        from datetime import datetime as dt_module
        import datetime as dt_module2

    def url(self, name, kind="corporate", *extra):
        return reverse(
            "circuits_profiling:" + name, args=[kind, self.corporate.pk, *extra]
        )

    def test_corporate_and_transport_forms_use_the_one_shared_template(self):
        for kind in ["corporate", "transport"]:
            with self.subTest(kind=kind):
                response = self.web.get(
                    reverse("circuits_profiling:circuit_create", args=[kind])
                )
                self.assertTemplateUsed(
                    response, "circuits_profiling/circuit_form.html"
                )
                self.assertTemplateUsed(response, "core/base_app.html")
                self.assertContains(response, "leaflet")
                self.assertContains(
                    response,
                    "Generate" if kind == "corporate" else "Save Transport Circuit",
                )

    def test_details_inline_edit_and_related_search_still_work(self):
        self.assertEqual(self.web.get(self.url("circuit_detail")).status_code, 200)
        response = self.web.post(
            self.url("circuit_field_update"),
            {"field": "company_name", "value": "Edited Corporate"},
        )
        self.assertEqual(response.status_code, 200)
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.company_name, "Edited Corporate")
        search = self.web.get(
            reverse("circuits_profiling:related_circuit_search", args=["corporate"]),
            {"q": "TRANS"},
        )
        self.assertEqual(search.json()["results"][0]["id"], self.transport.pk)

    def test_remarks_inline_edit_updates_circuit(self):
        response = self.web.post(
            self.url("circuit_field_update"),
            {"field": "remarks", "value": "Line one\nLine two"},
        )
        self.assertEqual(response.status_code, 200)
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.remarks, "Line one\nLine two")
        self.assertIn("Line one", response.json()["display"])

    def test_attachment_upload_download_and_delete_survive_view_split(self):
        response = self.web.post(
            self.url("circuit_attachment_upload"),
            {"attachments": SimpleUploadedFile("test.txt", b"attachment-test")},
        )
        self.assertEqual(response.status_code, 200)
        attachment = CircuitAttachment.objects.get()
        download = self.web.get(attachment.file.url)
        self.assertEqual(b"".join(download.streaming_content), b"attachment-test")
        self.user.user_permissions.add(Permission.objects.get(codename="delete_circuitattachment"))
        response = self.web.post(
            self.url("circuit_attachment_delete", "corporate", attachment.pk)
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CircuitAttachment.objects.exists())

    def test_tickets_and_csv_import_survive_view_split(self):
        response = self.web.post(
            self.url("circuit_ticket_create"),
            {"description": "Connection down", "remarks": "Testing"},
        )
        self.assertEqual(response.status_code, 302)
        ticket = CircuitTicket.objects.get()
        self.assertEqual(ticket.created_by, self.user)
        self.assertEqual(
            self.web.get(reverse("circuits_profiling:ticket_list")).status_code, 200
        )
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="circuits_profiling",
                codename="add_corporatecircuit",
            )
        )
        csv = SimpleUploadedFile(
            "circuits.csv",
            b"Company Name,Circuit ID,Activation Date\nImported Corp,IMP-1,2026-10-10\n",
            content_type="text/csv",
        )
        response = self.web.post(
            reverse("circuits_profiling:circuit_import"),
            {"csv_file": csv, "circuit_type": "corporate"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CorporateCircuit.objects.filter(circuit_id="IMP-1").exists())

    def test_ticket_list_has_add_ticket_link(self):
        response = self.web.get(reverse("circuits_profiling:ticket_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("circuits_profiling:ticket_create"))

    def test_ticket_create_from_list_creates_ticket(self):
        response = self.web.post(
            reverse("circuits_profiling:ticket_create"),
            {
                "circuit_type": "corporate",
                "circuit_id": str(self.corporate.pk),
                "description": "List-created ticket",
                "remarks": "From ticket list",
            },
        )
        self.assertEqual(response.status_code, 302)
        ticket = CircuitTicket.objects.get()
        self.assertEqual(ticket.content_object, self.corporate)
        self.assertEqual(ticket.created_by, self.user)

    def test_circuit_detail_has_tabbed_navigation(self):
        CircuitTicket.objects.create(
            content_object=self.corporate,
            description="Outage",
            ticket_number="TICK-000001",
        )
        CircuitAttachment.objects.create(
            content_object=self.corporate,
            file=SimpleUploadedFile("test.txt", b"attachment-test"),
        )
        response = self.web.get(self.url("circuit_detail"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Tickets (1)")
        self.assertContains(response, "Attachments (1)")
        self.assertNotContains(response, "ticketsModal")
        self.assertNotContains(response, "See all tickets")

    def test_circuit_tickets_tab_lists_tickets(self):
        ticket = CircuitTicket.objects.create(
            content_object=self.corporate,
            description="Outage",
            ticket_number="TICK-000001",
        )
        response = self.web.get(self.url("circuit_detail") + "?tab=tickets")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, ticket.ticket_number)
        self.assertContains(
            response,
            reverse(
                "circuits_profiling:circuit_ticket_update",
                args=["corporate", self.corporate.pk, ticket.pk],
            ),
        )

    def test_circuit_attachments_tab_lists_attachments(self):
        attachment = CircuitAttachment.objects.create(
            content_object=self.corporate,
            file=SimpleUploadedFile("test.txt", b"attachment-test"),
        )
        response = self.web.get(self.url("circuit_detail") + "?tab=attachments")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, attachment.filename)

    def test_delete_keeps_the_existing_model_permission_check(self):
        self.assertEqual(self.web.post(self.url("circuit_delete")).status_code, 403)
        self.assertTrue(CorporateCircuit.objects.filter(pk=self.corporate.pk).exists())

    def test_closed_ticket_edit_page_is_readonly(self):
        """GET /tickets/<id>/ should render read-only form with banner for closed tickets."""
        response = self.web.get(
            reverse(
                "circuits_profiling:circuit_ticket_update",
                args=["corporate", self.corporate.pk, self.closed_ticket.pk],
            )
        )
        self.assertEqual(response.status_code, 200)
        # Banner should be present
        self.assertContains(
            response,
            "This ticket is closed. Re-open it to make changes.",
            html=True,
        )
        # Fields should be disabled
        self.assertContains(
            response,
            'disabled="disabled"',
            html=True,
        )
        # Save button should not be present (or be replaced)
        self.assertNotContains(response, 'Save Changes', html=True)
        # Re-open button should be present
        self.assertContains(response, "Re-open", html=True)

    def test_open_ticket_edit_page_is_fully_editable(self):
        """GET /tickets/<id>/ should render fully editable form for open tickets."""
        response = self.web.get(
            reverse(
                "circuits_profiling:circuit_ticket_update",
                args=["corporate", self.corporate.pk, self.open_ticket.pk],
            )
        )
        self.assertEqual(response.status_code, 200)
        # No readonly banner
        self.assertNotContains(
            response,
            "This ticket is closed",
            html=True,
        )
        # Fields should not be disabled
        self.assertNotContains(
            response,
            'disabled="disabled"',
            html=True,
        )
        # Save button should be present
        self.assertContains(response, "Save Changes", html=True)

    def test_closed_ticket_post_is_rejected(self):
        """POST to edit view for closed ticket should redirect with error."""
        response = self.web.post(
            reverse(
                "circuits_profiling:circuit_ticket_update",
                args=["corporate", self.corporate.pk, self.closed_ticket.pk],
            ),
            {"description": "hacked"},
        )
        self.assertEqual(response.status_code, 302)
        # Should redirect to detail page
        self.assertIn("?tab=tickets", response.url)

    def test_open_ticket_post_still_works(self):
        """POST to edit view for open ticket should update successfully."""
        response = self.web.post(
            reverse(
                "circuits_profiling:circuit_ticket_update",
                args=["corporate", self.corporate.pk, self.open_ticket.pk],
            ),
            {"description": "Updated description"},
        )
        self.assertEqual(response.status_code, 302)
        self.open_ticket.refresh_from_db()
        self.assertEqual(self.open_ticket.description, "Updated description")

    def test_reopen_closed_ticket_removes_banner_and_prefills_form(self):
        """Reopening a closed ticket should succeed and show editable form with data."""
        # First verify the ticket is closed
        self.assertEqual(self.closed_ticket.status, "closed")
        self.assertEqual(self.closed_ticket.description, "Closed ticket")

        # POST the reopen action
        response = self.web.post(
            reverse(
                "circuits_profiling:circuit_ticket_update",
                args=["corporate", self.corporate.pk, self.closed_ticket.pk],
            ),
            {"ticket_action": "reopen"},
        )
        self.assertEqual(response.status_code, 302)

        # Verify ticket is now open
        self.closed_ticket.refresh_from_db()
        self.assertEqual(self.closed_ticket.status, "open")
        self.assertIsNone(self.closed_ticket.closed_at)
        self.assertIsNone(self.closed_ticket.closed_by)

        # Follow redirect to the edit page
        response = self.web.get(response.url)
        self.assertEqual(response.status_code, 200)

        # Banner should NOT be present (ticket is now open)
        self.assertNotContains(
            response,
            "This ticket is closed. Re-open it to make changes.",
            html=True,
        )

        # Form fields should be prefilled with existing data
        self.assertContains(response, "Closed ticket", html=True)

        # Fields should be editable (not disabled)
        self.assertNotContains(
            response,
            'disabled="disabled"',
            html=True,
        )

        # Save button should be present
        self.assertContains(response, "Save Changes", html=True)

    def test_create_can_file_the_same_description_on_two_extra_links(self):
        response = self.web.post(
            reverse("circuits_profiling:ticket_create"),
            {
                "circuit_type": "corporate",
                "circuit_id": str(self.corporate.pk),
                "extra_circuit_type_1": "transport",
                "extra_circuit_id_1": str(self.transport.pk),
                "description": "Shared outage",
                "remarks": "Same incident",
            },
        )
        self.assertEqual(response.status_code, 302)
        tickets = list(CircuitTicket.objects.filter(description="Shared outage").order_by("pk"))
        self.assertEqual(len(tickets), 2)
        self.assertNotEqual(tickets[0].ticket_number, tickets[1].ticket_number)
        self.assertEqual(tickets[0].batch_id, tickets[1].batch_id)
        self.assertEqual({tickets[0].content_object, tickets[1].content_object}, {self.corporate, self.transport})

    def test_ticket_export_csv_respects_selected_columns_and_link(self):
        response = self.web.post(
            reverse("circuits_profiling:ticket_export"),
            {
                "format": "csv",
                "link": f"corporate:{self.corporate.pk}",
                "fields": ["ticket_number", "circuit_id", "description"],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        body = response.content.decode()
        self.assertIn("Ticket number", body)
        self.assertIn("Circuit ID", body)
        self.assertNotIn("Created by", body)
        self.assertIn("CORP-1", body)
        self.assertNotIn("TRANS-1", body)

    def test_ticket_export_pdf_downloads(self):
        response = self.web.post(
            reverse("circuits_profiling:ticket_export"),
            {"format": "pdf", "fields": ["ticket_number", "description"]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))


class CircuitFormLookTests(TestCase):
    """Circuit Profiling forms share the IT Ticketing panel, dropdown hints and drop zones."""

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser(
            username="circuit-designer", password="test-password"
        )
        cls.corporate = CorporateCircuit.objects.create(
            company_name="Form Look", circuit_id="LOOK-1", activation_date="2026-01-01"
        )

    def setUp(self):
        self.web = Client()
        self.web.force_login(self.user)

    def test_circuit_form_uses_shared_panel_and_select_hints(self):
        response = self.web.get(reverse("circuits_profiling:circuit_create", args=["corporate"]))
        self.assertContains(response, 'data-ui="notepad"')
        self.assertContains(response, "it-form-panel")
        self.assertContains(response, "core/css/form_panel.css")
        self.assertContains(response, "core/js/liquid_select.js")
        self.assertContains(response, "core/js/dropzone.js")
        self.assertContains(response, "Select local")
        self.assertContains(response, 'name="attachments"')
        self.assertContains(response, "data-file-dropzone")
        self.assertContains(response, 'id="map"')
        self.assertContains(response, 'id="relatedSearchInput"')
        self.assertContains(response, 'id="generateCircuitIdBtn"')

    def test_ticket_form_keeps_names_and_shows_circuit_hint(self):
        response = self.web.get(reverse("circuits_profiling:ticket_create"))
        self.assertContains(response, "it-form-panel")
        self.assertContains(response, "Select a circuit")
        self.assertContains(response, 'name="circuit_id"')
        self.assertContains(response, 'name="extra_circuit_id_1"')
        self.assertContains(response, 'name="extra_circuit_type_1"')
        self.assertContains(response, 'id="ticket_attachments"')
        self.assertContains(response, "data-paste-screenshot")
        self.assertContains(response, 'name="downtime_start_date"')
        self.assertNotContains(response, "— Select a circuit —")
