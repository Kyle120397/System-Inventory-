"""The new module must respect the same read-only roles as the existing systems."""
from io import StringIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import OfficeTemplate


class OfficeTemplateAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_module_roles", stdout=StringIO())
        cls.viewer = get_user_model().objects.create_user("template-viewer")
        cls.viewer.groups.add(Group.objects.get(name="TSR view"))
        cls.editor = get_user_model().objects.create_user("template-editor")
        cls.editor.groups.add(Group.objects.get(name="TSR"))
        cls.admin = get_user_model().objects.create_superuser("template-admin")

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        override = override_settings(MEDIA_ROOT=directory.name, STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        })
        override.enable()
        self.addCleanup(override.disable)
        self.document = OfficeTemplate.objects.create(title="Shared form", file=SimpleUploadedFile("form.pdf", b"%PDF-test"))

    def test_viewer_reads_and_downloads_but_cannot_upload_or_delete(self):
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("office_templates:template_list"))
        self.assertContains(response, "Shared form")
        self.assertNotContains(response, 'title="Upload Template"')
        self.assertNotContains(response, 'title="Delete template"')
        response = self.client.get(reverse("office_templates:download_template", args=[self.document.pk]))
        self.assertEqual(b"".join(response.streaming_content), b"%PDF-test")
        response.close()
        for url in (reverse("office_templates:template_create"), reverse("office_templates:delete_template", args=[self.document.pk])):
            for method in (self.client.get, self.client.post):
                self.assertEqual(method(url).status_code, 403)
        self.assertTrue(OfficeTemplate.objects.filter(pk=self.document.pk).exists())

    def test_editor_uploads_but_has_no_delete_permission(self):
        self.client.force_login(self.editor)
        response = self.client.post(reverse("office_templates:template_create"), {
            "title": "New form", "file": SimpleUploadedFile("new.pdf", b"%PDF-new"),
        })
        self.assertRedirects(response, reverse("office_templates:template_list"))
        self.assertTrue(OfficeTemplate.objects.filter(title="New form").exists())
        self.assertEqual(self.client.post(reverse("office_templates:delete_template", args=[self.document.pk])).status_code, 403)

    def test_admin_deletion_requires_confirmation_post(self):
        self.client.force_login(self.admin)
        url = reverse("office_templates:delete_template", args=[self.document.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertTrue(OfficeTemplate.objects.filter(pk=self.document.pk).exists())
        self.assertRedirects(self.client.post(url), reverse("office_templates:template_list"))
        self.assertFalse(OfficeTemplate.objects.filter(pk=self.document.pk).exists())

    def test_unassigned_user_cannot_open_module_or_download_directly(self):
        user = get_user_model().objects.create_user("template-unassigned")
        self.client.force_login(user)
        for url in (reverse("office_templates:template_list"), reverse("office_templates:download_template", args=[self.document.pk])):
            self.assertEqual(self.client.get(url).status_code, 403)
