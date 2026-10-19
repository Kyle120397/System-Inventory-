from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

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
