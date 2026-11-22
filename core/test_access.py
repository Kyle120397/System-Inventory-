"""Module access, CRUD boundaries, safe settings returns and protected uploads."""

from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote, urlencode

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from circuits_profiling.models import (
    CircuitAttachment, CircuitRelatedLink, CircuitTicket, CircuitTicketAttachment,
    CorporateCircuit, TransportCircuit,
)
from inventory.models import CollectionRecord, EquipmentRelease, Product
from records.models import RequestRecord
from technical_schedule.models import ShiftAssignment, ShiftType, StaffMember, Team


class ModuleAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_module_roles", legacy=True, stdout=StringIO())
        User = get_user_model()
        cls.admin = User.objects.create_superuser("access-admin", password="Existing-River-67!")
        cls.unassigned = User.objects.create_user("unassigned")
        cls.viewers = {}
        cls.editors = {}
        for module in ("Records", "Schedule", "Inventory", "Circuits"):
            for level, collection in (("Viewer", cls.viewers), ("Editor", cls.editors)):
                user = User.objects.create_user(f"{module.lower()}-{level.lower()}")
                user.groups.add(Group.objects.get(name=f"{module} {level}"))
                collection[module] = user
        cls.manager = User.objects.create_user("circuits-manager")
        cls.manager.groups.add(Group.objects.get(name="Circuits Manager"))
        cls.corporate = CorporateCircuit.objects.create(company_name="Permission Corporate", circuit_id="ACCESS-1", activation_date=date(2026, 10, 1))
        cls.other_corporate = CorporateCircuit.objects.create(company_name="Other Corporate", circuit_id="ACCESS-2", activation_date=date(2026, 10, 1))
        cls.transport = TransportCircuit.objects.create(company_name="Permission Transport", circuit_id="ACCESS-T", activation_date=date(2026, 10, 1))
        cls.ticket = CircuitTicket.objects.create(content_object=cls.corporate, ticket_number="TICK-ACCESS-1", description="Full ticket description", created_by=cls.admin)
        cls.link = CircuitRelatedLink.objects.create(source=cls.corporate, target=cls.transport)
        cls.product = Product.objects.create(name="Permission Router", serial="ACCESS-P", price="10.00", quantity=2)
        cls.release = EquipmentRelease.objects.create(equipment="Router", activity="installation", technical_in_charge="Engineer")
        cls.collection = CollectionRecord.objects.create(prepared_by="Engineer", cash_amount="10.00")
        cls.team = Team.objects.create(name="Permission Team")
        cls.member = StaffMember.objects.create(name="Engineer One", team=cls.team)
        cls.shift = ShiftType.objects.create(code="PERM", label="8 AM – 5 PM")

    def setUp(self):
        self.web = Client()
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        override = override_settings(MEDIA_ROOT=self.directory.name, STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        })
        override.enable()
        self.addCleanup(override.disable)

    def circuit_url(self, name, *extra, pk=None):
        return reverse("circuits_profiling:" + name, args=["corporate", pk or self.corporate.pk, *extra])

    def circuit_data(self, **changes):
        data = {"company_name": "Edited Corporate", "circuit_id": "ACCESS-NEW", "activation_date": "2026-10-19", "status": "active", "local": "PADECO"}
        data.update(changes)
        return data

    def test_unassigned_account_has_personal_settings_and_empty_selector(self):
        self.web.force_login(self.unassigned)
        response = self.web.get("/")
        self.assertContains(response, "No modules assigned")
        self.assertNotContains(response, 'class="selector-card"')
        self.assertEqual(self.web.get("/settings/").status_code, 200)
        for route in ("/records/", "/schedule/", "/inventory/", "/circuits/", "/ticketing/", "/chat-monitoring/"):
            with self.subTest(route=route):
                self.assertEqual(self.web.get(route).status_code, 403)

    def test_circuits_viewer_sees_only_circuits_and_read_only_badge(self):
        self.web.force_login(self.viewers["Circuits"])
        response = self.web.get("/")
        self.assertContains(response, 'class="selector-card"', count=1)
        self.assertContains(response, 'data-module="circuits"')
        self.assertContains(response, "View only")
        for key in ("records", "schedule", "inventory"):
            self.assertNotContains(response, f'class="selector-card" data-module="{key}"')
        self.assertEqual(self.web.get("/circuits/").status_code, 200)

    def test_each_viewer_can_open_own_module_but_not_other_module_urls(self):
        routes = {"Records": "/records/", "Schedule": "/schedule/", "Inventory": "/inventory/", "Circuits": "/circuits/"}
        # Ticketing is a separate module; viewers of other modules must not open it.
        self.web.force_login(self.viewers["Records"])
        self.assertEqual(self.web.get("/ticketing/").status_code, 403)
        for module, user in self.viewers.items():
            self.web.force_login(user)
            for target, route in routes.items():
                with self.subTest(user=module, target=target):
                    self.assertEqual(self.web.get(route).status_code, 200 if target == module else 403)

    def test_module_permissions_also_protect_searches_exports_and_direct_forms(self):
        self.web.force_login(self.unassigned)
        routes = [
            reverse("activation_export"), reverse("technical_schedule:export_schedule"),
            reverse("inventory:release_export_csv"), reverse("inventory:collection_export_csv"),
            reverse("circuits_profiling:related_circuit_search", args=["corporate"]),
            reverse("circuits_profiling:circuit_create", args=["corporate"]),
        ]
        for route in routes:
            with self.subTest(route=route):
                self.assertEqual(self.web.get(route).status_code, 403)

    def test_superuser_keeps_all_modules_without_new_groups(self):
        self.web.force_login(self.admin)
        self.assertContains(self.web.get("/"), 'class="selector-card"', count=7)
        for route in ("/records/", "/schedule/", "/inventory/", "/circuits/", "/templates/list/", "/ticketing/", "/chat-monitoring/"):
            self.assertEqual(self.web.get(route).status_code, 200)

    def test_groups_are_additive_and_staff_flag_does_not_grant_module_access(self):
        user = self.viewers["Circuits"]
        user.groups.add(Group.objects.get(name="Records Viewer"))
        self.web.force_login(user)
        self.assertContains(self.web.get("/"), 'class="selector-card"', count=2)
        self.unassigned.is_staff = True
        self.unassigned.save(update_fields=["is_staff"])
        self.web.force_login(self.unassigned)
        self.assertEqual(self.web.get("/circuits/").status_code, 403)

    def test_role_setup_is_idempotent_and_preserves_existing_custom_groups_and_memberships(self):
        group = Group.objects.get(name="Circuits Viewer")
        extra = Permission.objects.get(content_type__app_label="circuits_profiling", codename="change_corporatecircuit")
        group.permissions.add(extra)
        memberships = set(self.viewers["Circuits"].groups.values_list("pk", flat=True))
        call_command("setup_module_roles", legacy=True, stdout=StringIO())
        self.assertEqual(Group.objects.count(), 18)
        self.assertTrue(group.permissions.filter(pk=extra.pk).exists())
        self.assertEqual(set(self.viewers["Circuits"].groups.values_list("pk", flat=True)), memberships)

    def test_editors_have_no_delete_or_account_administration_permissions(self):
        for module, user in self.editors.items():
            with self.subTest(module=module):
                self.assertFalse(any(permission.split(".")[1].startswith("delete_") for permission in user.get_all_permissions()))
                self.assertFalse(user.has_perm("auth.change_user"))
                self.assertFalse(user.has_perm("auth.change_group"))
        self.assertFalse(self.editors["Records"].has_perm("records.change_requestactivity"))

    def test_circuits_viewer_has_no_write_controls_on_lists_or_details(self):
        self.web.force_login(self.viewers["Circuits"])
        response = self.web.get("/circuits/")
        self.assertNotContains(response, "Import CSV")
        self.assertNotContains(response, "Add Corporate</span>")
        self.assertNotContains(response, self.circuit_url("circuit_update"))
        response = self.web.get(self.circuit_url("circuit_detail"))
        self.assertContains(response, "View only")
        self.assertNotContains(response, 'data-role="edit"')
        response = self.web.get(self.circuit_url("circuit_detail") + "?tab=attachments")
        self.assertNotContains(response, 'id="attachmentUploadBtn"')
        self.assertNotContains(response, 'data-role="attachment-delete"')

    def test_viewer_cannot_mutate_circuits_tickets_or_related_links(self):
        self.web.force_login(self.viewers["Circuits"])
        routes = [
            reverse("circuits_profiling:circuit_create", args=["corporate"]),
            self.circuit_url("circuit_update"), self.circuit_url("circuit_field_update"),
            self.circuit_url("circuit_toggle_status"), self.circuit_url("circuit_delete"),
            self.circuit_url("circuit_related_link_delete", self.link.pk),
            self.circuit_url("circuit_ticket_create"), self.circuit_url("circuit_ticket_update", self.ticket.pk),
            reverse("circuits_profiling:ticket_create"), reverse("circuits_profiling:circuit_import"),
            reverse("circuits_profiling:corporate_circuit_id_generate"),
        ]
        for route in routes:
            with self.subTest(route=route):
                response = self.web.post(route, {**self.circuit_data(), "field": "company_name", "value": "Forged", "status": "inactive", "description": "Forged ticket"})
                self.assertEqual(response.status_code, 403)
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.company_name, "Permission Corporate")
        self.assertEqual(self.corporate.status, "active")
        self.assertEqual(CircuitTicket.objects.count(), 1)
        self.assertTrue(CircuitRelatedLink.objects.filter(pk=self.link.pk).exists())

    def test_viewer_can_read_ticket_details_and_cannot_post_to_read_only_route(self):
        self.web.force_login(self.viewers["Circuits"])
        route = self.circuit_url("circuit_ticket_detail", self.ticket.pk)
        response = self.web.get(route)
        self.assertContains(response, "Full ticket description")
        self.assertNotContains(response, "Edit ticket</a>")
        self.assertEqual(self.web.post(route, {"description": "forged"}).status_code, 405)
        self.assertEqual(self.web.get(self.circuit_url("circuit_ticket_detail", self.ticket.pk, pk=self.other_corporate.pk)).status_code, 404)

    def test_viewer_cannot_open_ticket_edit_form(self):
        self.web.force_login(self.viewers["Circuits"])
        self.assertEqual(self.web.get(self.circuit_url("circuit_ticket_update", self.ticket.pk)).status_code, 403)
        response = self.web.get("/circuits/tickets/")
        self.assertContains(response, self.circuit_url("circuit_ticket_detail", self.ticket.pk))
        self.assertNotContains(response, "Add Ticket")

    def test_circuit_editor_can_edit_status_fields_and_create_numbered_tickets(self):
        self.web.force_login(self.editors["Circuits"])
        response = self.web.post(self.circuit_url("circuit_field_update"), {"field": "remarks", "value": "Checked by editor"})
        self.assertEqual(response.status_code, 200)
        self.web.post(self.circuit_url("circuit_toggle_status"), {"status": "inactive"})
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.status, "inactive")
        self.assertEqual(self.corporate.remarks, "Checked by editor")
        for text in ("First ticket", "Second ticket"):
            self.assertEqual(self.web.post(self.circuit_url("circuit_ticket_create"), {"description": text}).status_code, 302)
        tickets = list(CircuitTicket.objects.exclude(pk=self.ticket.pk))
        self.assertEqual(len(tickets), 2)
        for ticket in tickets:
            self.assertEqual(ticket.ticket_number, f"TICK-{ticket.pk:06d}")

    def test_circuit_editor_cannot_delete_via_edit_form_and_nothing_is_partially_saved(self):
        attachment = CircuitAttachment.objects.create(content_object=self.corporate, file=SimpleUploadedFile("diagram.txt", b"diagram"))
        self.web.force_login(self.editors["Circuits"])
        response = self.web.post(self.circuit_url("circuit_update"), {**self.circuit_data(), "delete_attachments": attachment.pk})
        self.assertEqual(response.status_code, 403)
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.company_name, "Permission Corporate")
        self.assertTrue(CircuitAttachment.objects.filter(pk=attachment.pk).exists())

    def test_edit_repairs_a_legacy_blank_ticket_number_and_preserves_existing_numbers(self):
        legacy = CircuitTicket.objects.create(content_object=self.corporate, ticket_number="", description="Legacy ticket")
        self.web.force_login(self.editors["Circuits"])
        for ticket in (legacy, self.ticket):
            response = self.web.post(self.circuit_url("circuit_ticket_update", ticket.pk), {"description": "Updated ticket"})
            self.assertEqual(response.status_code, 302)
        legacy.refresh_from_db()
        self.ticket.refresh_from_db()
        self.assertEqual(legacy.ticket_number, f"TICK-{legacy.pk:06d}")
        self.assertEqual(self.ticket.ticket_number, "TICK-ACCESS-1")

    def test_upload_permission_is_checked_before_circuit_and_ticket_creation(self):
        user = self.viewers["Circuits"]
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="circuits_profiling", codename__in=["add_corporatecircuit", "add_circuitticket"]))
        self.web.force_login(user)
        response = self.web.post(reverse("circuits_profiling:circuit_create", args=["corporate"]), {**self.circuit_data(), "attachments": SimpleUploadedFile("forged.txt", b"forged")})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(CorporateCircuit.objects.count(), 2)
        response = self.web.post(self.circuit_url("circuit_ticket_create"), {"description": "forged", "ticket_attachments": SimpleUploadedFile("forged.txt", b"forged")})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(CircuitTicket.objects.count(), 1)
        response = self.web.post(self.circuit_url("circuit_ticket_create"), {"description": "forged", "ticket_action": " CLOSE "})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(CircuitTicket.objects.count(), 1)

    def test_manager_attachment_deletion_checks_parent_ownership(self):
        attachment = CircuitAttachment.objects.create(content_object=self.other_corporate, file=SimpleUploadedFile("other.txt", b"other"))
        self.web.force_login(self.manager)
        self.assertEqual(self.web.post(self.circuit_url("circuit_attachment_delete", attachment.pk)).status_code, 404)
        self.assertTrue(CircuitAttachment.objects.filter(pk=attachment.pk).exists())
        self.assertEqual(self.web.post(self.circuit_url("circuit_attachment_delete", attachment.pk, pk=self.other_corporate.pk)).status_code, 200)
        self.assertFalse(CircuitAttachment.objects.filter(pk=attachment.pk).exists())

    def test_direct_media_urls_require_the_owning_module_and_unassigned_files_are_restricted(self):
        attachment = CircuitAttachment.objects.create(content_object=self.corporate, file=SimpleUploadedFile("diagram.txt", b"circuit-data"))
        ticket_attachment = CircuitTicketAttachment.objects.create(ticket=self.ticket, file=SimpleUploadedFile("ticket.txt", b"ticket-data"))
        self.product.attachment.save("stock.txt", SimpleUploadedFile("stock.txt", b"inventory-data"))
        (Path(self.directory.name) / "unassigned.txt").write_bytes(b"old-unassigned")
        for role, allowed in (("Circuits", {attachment.file.url, ticket_attachment.file.url}), ("Inventory", {self.product.attachment.url})):
            self.web.force_login(self.viewers[role])
            for route in [attachment.file.url, ticket_attachment.file.url, self.product.attachment.url]:
                with self.subTest(role=role, route=route):
                    response = self.web.get(route)
                    self.assertEqual(response.status_code, 200 if route in allowed else 403)
                    response.close()
            self.assertEqual(self.web.get("/media/unassigned.txt").status_code, 403)
        self.web.force_login(self.admin)
        self.assertEqual(self.web.get("/media/unassigned.txt").status_code, 200)
        self.web.logout()
        self.assertEqual(self.web.get(attachment.file.url).status_code, 302)

    def test_inventory_viewer_reads_lists_reports_and_exports_but_cannot_write(self):
        self.web.force_login(self.viewers["Inventory"])
        for name in ["dashboard", "product_list", "release_list", "collection_list", "reports", "release_export_csv", "collection_export_csv"]:
            response = self.web.get(reverse("inventory:" + name))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, "Record Collection</a>")
            self.assertNotContains(response, "Record Release</a>")
        for name, args in [("product_create", []), ("product_update", [self.product.pk]), ("product_delete", [self.product.pk]), ("release_create", []), ("release_update", [self.release.pk]), ("collection_create", []), ("collection_update", [self.collection.pk])]:
            with self.subTest(name=name):
                self.assertEqual(self.web.post(reverse("inventory:" + name, args=args), {}).status_code, 403)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_schedule_viewer_reads_and_exports_but_cannot_save_or_manage_rows(self):
        self.web.force_login(self.viewers["Schedule"])
        self.assertEqual(self.web.get("/schedule/").status_code, 200)
        self.assertEqual(self.web.get("/schedule/export/").status_code, 200)
        for name, args in [("save_schedule", []), ("add_staff_row", []), ("remove_staff_row", [self.member.pk]), ("move_staff_row", [self.member.pk, "up"])]:
            with self.subTest(name=name):
                response = self.web.post(reverse("technical_schedule:" + name, args=args), {"month": "2026-10", "team": self.team.pk, "name": "FORGED", f"assignment_{self.member.pk}_2026-10-01": self.shift.pk})
                self.assertEqual(response.status_code, 403)
        self.assertFalse(ShiftAssignment.objects.exists())

    def test_shift_only_editor_cannot_rename_staff_or_teams(self):
        user = self.viewers["Schedule"]
        user.user_permissions.add(Permission.objects.get(content_type__app_label="technical_schedule", codename="change_shiftassignment"))
        self.web.force_login(user)
        response = self.web.get("/schedule/?month=2026-10&edit=1")
        self.assertContains(response, "schedule-fill-trigger")
        self.assertNotContains(response, 'class="schedule-options-trigger"')
        self.assertNotContains(response, 'data-bs-target="#scheduleAddMemberModal"')
        for field in [f"member_name_{self.member.pk}", f"team_name_{self.team.pk}"]:
            self.assertEqual(self.web.post("/schedule/save/", {"month": "2026-10", field: "FORGED"}).status_code, 403)

    def test_circuit_forms_reject_malformed_selections_without_writing(self):
        self.web.force_login(self.manager)
        for value in ["not-an-id", "9" * 5000, "-1"]:
            with self.subTest(length=len(value)):
                response = self.web.post(self.circuit_url("circuit_update"), {**self.circuit_data(), "delete_attachments": value})
                self.assertEqual(response.status_code, 400)
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.company_name, "Permission Corporate")

    def test_ticket_form_rejects_invalid_circuit_ids_and_downtime_without_server_errors(self):
        self.web.force_login(self.editors["Circuits"])
        for value in ["not-an-id", "9" * 5000]:
            response = self.web.post("/circuits/tickets/add/", {"circuit_type": "corporate", "circuit_id": value, "description": "Invalid ticket"})
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Please select a circuit.")
        response = self.web.post(self.circuit_url("circuit_ticket_create"), {"description": "Invalid downtime", "downtime_start_date": "not-a-date", "downtime_start_time": "08:00"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CircuitTicket.objects.count(), 1)

    def test_attachment_limit_is_validated_before_saving_circuit_changes(self):
        from unittest.mock import patch

        self.web.force_login(self.editors["Circuits"])
        with patch("circuits_profiling.views.circuits.MAX_ATTACHMENTS", 1):
            response = self.web.post(self.circuit_url("circuit_update"), {**self.circuit_data(), "attachments": [SimpleUploadedFile("one.txt", b"1"), SimpleUploadedFile("two.txt", b"2")]})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Maximum 1 attachments allowed")
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.company_name, "Permission Corporate")
        self.assertFalse(CircuitAttachment.objects.exists())

    def test_csrf_still_protects_authorized_circuit_writes(self):
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.editors["Circuits"])
        self.assertEqual(web.post(self.circuit_url("circuit_field_update"), {"field": "remarks", "value": "forged"}).status_code, 403)


class SettingsReturnTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser("return-admin", password="Existing-River-67!")

    def setUp(self):
        self.web = Client()
        self.web.force_login(self.user)

    def test_settings_carries_exact_return_url_through_sections(self):
        targets = ["/records/requests/?entry=ready", "/circuits/?type=transport&search=Sample&status=active&page=2", "/schedule/?month=2026-11&day=2026-11-05", "/inventory/releases/?search=Router&status=pending&page=2"]
        for target in targets:
            for section in ("appearance", "profile", "password", "access"):
                with self.subTest(target=target, section=section):
                    response = self.web.get("/settings/", {"return_to": target, "section": section})
                    self.assertEqual(response.context["settings_return"]["url"], target)
                    self.assertContains(response, 'settings-return-button')
                    self.assertContains(response, "return_to=" + quote(target, safe="/"))

    def test_password_save_keeps_return_destination(self):
        source = "/circuits/?type=corporate&search=Office&page=2"
        response = self.web.post("/settings/?section=password", {"return_to": source, "old_password": "Existing-River-67!", "new_password1": "Fresh-Forest-62!", "new_password2": "Fresh-Forest-62!"}, follow=True)
        self.assertEqual(response.context["settings_return"]["url"], source)
        self.assertContains(response, "Your password has been updated.")

    def test_external_admin_auth_and_mutation_returns_fall_back_to_portal(self):
        for target in ["https://example.com/", "//example.com/circuits/", "/admin/", "/records/login/", "/circuits/\\example.com", "/circuits/#fragment"]:
            with self.subTest(target=target):
                response = self.web.get("/settings/", {"return_to": target})
                self.assertEqual(response.context["settings_return"]["url"], "/")

    def test_form_and_mutation_sources_return_to_their_safe_module_home(self):
        for source, destination in [("/circuits/add/corporate/", "/circuits/"), ("/schedule/save/", "/schedule/"), ("/inventory/stockroom/add/", "/inventory/")]:
            response = self.web.get("/settings/", {"return_to": source})
            self.assertEqual(response.context["settings_return"]["url"], destination)

    def test_multiple_tabs_do_not_overwrite_each_others_return_destination(self):
        records = "/records/activation/?search=Example&page=2"
        circuits = "/circuits/?type=transport&page=3"
        first = self.web.get("/settings/", {"return_to": records})
        second = self.web.get("/settings/", {"return_to": circuits})
        self.assertEqual(first.context["settings_return"]["url"], records)
        self.assertEqual(second.context["settings_return"]["url"], circuits)
        again = self.web.get("/settings/", {"return_to": records, "section": "password"})
        self.assertEqual(again.context["settings_return"]["url"], records)

    def test_return_to_unassigned_module_falls_back_to_portal(self):
        user = get_user_model().objects.create_user("return-unassigned")
        self.web.force_login(user)
        response = self.web.get("/settings/", {"return_to": "/circuits/"})
        self.assertEqual(response.context["settings_return"]["url"], "/")

    def test_logo_has_visible_portal_caption_and_collapsed_home_icon(self):
        response = self.web.get("/records/")
        self.assertContains(response, 'class="sidebar-portal-label"')
        self.assertContains(response, 'title="Return to Operations Portal"')
        self.assertContains(response, 'bi-grid-1x2 sidebar-brand-symbol')
