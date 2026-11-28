from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from django.core.files.uploadedfile import SimpleUploadedFile

from .models import Category, Department, Ticket, TicketAttachment, TicketComment

User = get_user_model()


class TicketingBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_module_roles", legacy=True, stdout=StringIO())
        cls.viewer = User.objects.create_user(
            "ticket-viewer", password="pass", email="viewer@local.test", first_name="Vie"
        )
        cls.editor = User.objects.create_user(
            "ticket-editor", password="pass", email="editor@local.test", first_name="Ed"
        )
        cls.manager = User.objects.create_user(
            "ticket-manager", password="pass", email="manager@local.test", first_name="Meg"
        )
        cls.other = User.objects.create_user(
            "ticket-other", password="pass", email="other@local.test"
        )
        cls.viewer.groups.add(Group.objects.get(name="Ticketing Viewer"))
        cls.editor.groups.add(Group.objects.get(name="Ticketing Editor"))
        cls.manager.groups.add(Group.objects.get(name="Ticketing Manager"))
        cls.department = Department.objects.create(
            name="IT Support", email="it@local.test"
        )
        cls.category = Category.objects.create(
            name="Hardware", department=cls.department
        )

    def setUp(self):
        override = override_settings(
            DEBUG=True,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
            },
        )
        override.enable()
        self.addCleanup(override.disable)


class TicketNumberAndMailTests(TicketingBase):
    def test_ticket_numbers_increment_for_the_year(self):
        year = timezone.localdate().year
        first = Ticket.objects.create(
            subject="First",
            description="Need help",
            requester=self.viewer,
            created_by=self.viewer,
        )
        second = Ticket.objects.create(
            subject="Second",
            description="Need help",
            requester=self.viewer,
            created_by=self.viewer,
        )
        self.assertEqual(first.ticket_number, f"TCK-{year}-00001")
        self.assertEqual(second.ticket_number, f"TCK-{year}-00002")

    def test_create_sends_mail_when_notify_is_on(self):
        self.client.force_login(self.editor)
        response = self.client.post(
            reverse("it_ticketing:ticket_create"),
            {
                "subject": "Printer down",
                "description": "Second floor",
                "requester": self.viewer.pk,
                "assignee": self.editor.pk,
                "department": self.department.pk,
                "category": self.category.pk,
                "priority": Ticket.Priority.HIGH,
                "notify_email": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        created = Ticket.objects.get(subject="Printer down")
        self.assertEqual(created.requester, self.editor)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("it@local.test", mail.outbox[0].to)
        self.assertIn("editor@local.test", mail.outbox[0].to)

    def test_create_skips_mail_when_notify_is_off(self):
        self.client.force_login(self.editor)
        self.client.post(
            reverse("it_ticketing:ticket_create"),
            {
                "subject": "Quiet ticket",
                "description": "No mail",
                "requester": self.viewer.pk,
                "priority": Ticket.Priority.LOW,
            },
        )
        self.assertEqual(Ticket.objects.filter(subject="Quiet ticket").count(), 1)
        self.assertEqual(len(mail.outbox), 0)


class TicketVisibilityTests(TicketingBase):
    def setUp(self):
        self.own = Ticket.objects.create(
            subject="Mine",
            description="Own request",
            requester=self.viewer,
            created_by=self.viewer,
        )
        self.foreign = Ticket.objects.create(
            subject="Someone else",
            description="Hidden",
            requester=self.other,
            created_by=self.other,
        )

    def test_viewer_dashboard_and_list_are_personal(self):
        self.client.force_login(self.viewer)
        dashboard = self.client.get(reverse("it_ticketing:dashboard"))
        self.assertContains(dashboard, 'data-ui="notepad"')
        self.assertContains(dashboard, "Mine")
        self.assertNotContains(dashboard, "Someone else")
        self.assertNotContains(dashboard, "it-form-panel")
        listing = self.client.get(reverse("it_ticketing:ticket_list"))
        self.assertContains(listing, "Mine")
        self.assertNotContains(listing, "it-form-panel")
        self.assertNotContains(listing, "Someone else")
        self.assertEqual(
            self.client.get(reverse("it_ticketing:ticket_detail", args=[self.foreign.pk])).status_code,
            404,
        )

    def test_editor_sees_all_tickets(self):
        self.client.force_login(self.editor)
        listing = self.client.get(reverse("it_ticketing:ticket_list"))
        self.assertContains(listing, "Mine")
        self.assertContains(listing, "Someone else")

    def test_viewer_cannot_open_settings(self):
        self.client.force_login(self.viewer)
        self.assertEqual(
            self.client.get(reverse("it_ticketing:settings_departments")).status_code, 403
        )

    def test_manager_can_add_department_and_category(self):
        self.client.force_login(self.manager)
        create = self.client.post(
            reverse("it_ticketing:department_create"),
            {"name": "HR", "email": "hr@local.test", "is_active": "on"},
        )
        self.assertEqual(create.status_code, 302)
        self.assertTrue(Department.objects.filter(name="HR").exists())
        category = self.client.post(
            reverse("it_ticketing:category_create"),
            {"name": "Access", "is_active": "on"},
        )
        self.assertEqual(category.status_code, 302)
        self.assertTrue(Category.objects.filter(name="Access").exists())

    def test_comment_email_respects_notify_flag(self):
        self.client.force_login(self.editor)
        self.client.post(
            reverse("it_ticketing:ticket_comment", args=[self.own.pk]),
            {"body": "Working on it", "is_public": "on", "notify_email": "on"},
        )
        self.assertEqual(TicketComment.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        mail.outbox.clear()
        self.client.post(
            reverse("it_ticketing:ticket_comment", args=[self.own.pk]),
            {"body": "Silent note"},
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_unassigned_user_cannot_open_module(self):
        outsider = User.objects.create_user("no-ticket")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(reverse("it_ticketing:dashboard")).status_code, 403)

    def test_create_form_has_screenshot_paste_target(self):
        self.client.force_login(self.editor)
        response = self.client.get(reverse("it_ticketing:ticket_create"))
        self.assertContains(response, "data-file-dropzone")
        self.assertContains(response, "data-paste-screenshot")
        self.assertContains(response, 'multiple')
        self.assertContains(response, "Add files")
        self.assertContains(response, "it-form-panel")
        self.assertNotContains(response, "it-stub-chip")
        self.assertNotContains(response, 'for="id_requester"')
        self.assertNotContains(response, "Select an option")
        self.assertNotContains(response, "---------")
        self.assertContains(response, "Select department")
        self.assertContains(response, "Select category")
        self.assertContains(response, "core/js/liquid_select.js")
        self.assertNotContains(response, "Mailpit")
        self.assertNotContains(response, "Mailchimp")

    def test_ticket_attachments_render_as_preview_boxes(self):
        TicketAttachment.objects.create(
            ticket=self.own,
            file=SimpleUploadedFile("shot.jpg", b"fake-jpeg", content_type="image/jpeg"),
        )
        self.client.force_login(self.editor)
        detail = self.client.get(reverse("it_ticketing:ticket_detail", args=[self.own.pk]))
        self.assertContains(detail, "attachment-thumb")
        self.assertContains(detail, "data-attachment-preview")
        self.assertContains(detail, "shot.jpg")
        self.client.force_login(self.manager)
        departments = self.client.get(reverse("it_ticketing:settings_departments"))
        self.assertNotContains(departments, "Mailpit")
        self.assertNotContains(departments, "Mailchimp")


class DashboardTests(TicketingBase):
    def setUp(self):
        super().setUp()
        def make(subject, requester, status=Ticket.Status.OPEN, priority=Ticket.Priority.NORMAL, assignee=None):
            return Ticket.objects.create(
                subject=subject, description="x", requester=requester, created_by=requester,
                assignee=assignee, department=self.department, category=self.category,
                status=status, priority=priority, notify_email=False,
            )
        make("Printer", self.viewer, priority=Ticket.Priority.URGENT, assignee=self.editor)
        make("Laptop", self.other, status=Ticket.Status.PENDING)
        solved = make("Mouse", self.viewer, status=Ticket.Status.SOLVED, assignee=self.editor)
        Ticket.objects.filter(pk=solved.pk).update(solved_at=timezone.now())
        old = make("Old monitor", self.other, assignee=self.editor)
        Ticket.objects.filter(pk=old.pk).update(created_at=timezone.now() - timezone.timedelta(days=5))

    def test_agent_sees_desk_numbers_status_split_and_chart(self):
        self.client.force_login(self.editor)
        response = self.client.get(reverse("it_ticketing:dashboard"))
        ctx = response.context
        self.assertEqual({item["label"]: item["count"] for item in ctx["summary"]},
                         {"Open": 3, "Assigned to you": 2, "Urgent": 1, "Unassigned": 1})
        self.assertEqual({item["label"]: item["count"] for item in ctx["statuses"]},
                         {"New": 0, "Open": 2, "Pending": 1, "On-hold": 0})
        self.assertEqual(ctx["oldest"][0].subject, "Old monitor")
        self.assertEqual(ctx["oldest"][0].days_waiting, 5)
        chart = ctx["tickets_chart"]
        self.assertEqual((chart["mode"], chart["solved"]), ("month", 1))
        self.assertEqual(chart["categories"], [{"label": "Hardware", "count": chart["total"]}])
        self.assertContains(response, "Tickets opened")
        self.assertContains(response, "1 solved")
        self.assertNotContains(response, "Where do you need to go?")
        year = self.client.get(reverse("it_ticketing:dashboard"), {"chart": "year"}).context["tickets_chart"]
        self.assertEqual((year["mode"], year["columns"], year["total"]), ("year", 12, 4))

    def test_requester_only_sees_their_own_tickets(self):
        self.client.force_login(self.viewer)
        ctx = self.client.get(reverse("it_ticketing:dashboard")).context
        self.assertEqual({item["label"]: item["count"] for item in ctx["summary"]},
                         {"Your open tickets": 1, "Urgent": 1, "Solved today": 1})
        self.assertEqual([item.subject for item in ctx["oldest"]], ["Printer"])
        self.assertEqual(ctx["tickets_chart"]["total"], 2)
