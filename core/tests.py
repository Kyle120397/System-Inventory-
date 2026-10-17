import os
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from records.models import UserPreference
from .utils import csv_safe


class PlatformConfigurationTests(SimpleTestCase):
    def test_debug_defaults_false_and_media_root_accepts_environment_path(self):
        # Execute the single settings file without reading any real host .env.
        with patch("dotenv.load_dotenv"), patch.dict(os.environ):
            os.environ.pop("DJANGO_DEBUG", None)
            os.environ["DJANGO_SECRET_KEY"] = "test-only-secret"
            os.environ["MEDIA_ROOT"] = "runtime-uploads"
            values = runpy.run_path(str(settings.BASE_DIR / "config/settings.py"))
        self.assertIs(values["DEBUG"], False)
        self.assertEqual(values["MEDIA_ROOT"], settings.BASE_DIR / "runtime-uploads")

    def test_csv_safety_escapes_text_and_retains_numbers(self):
        for value in ["=1+1", " +SUM(1,2)", "-1+2", "@SUM(1,2)", "\ttext", "\ntext"]:
            with self.subTest(value=value):
                self.assertEqual(csv_safe(value), "'" + value)
        self.assertEqual(csv_safe("normal"), "normal")
        self.assertEqual(csv_safe(None), "")
        self.assertEqual(csv_safe(-125), -125)


class SharedPlatformTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="platform-admin",
            password="test-password",
            email="test@example.com",
        )
        self.web = Client()
        self.web.force_login(self.user)

    def test_old_auth_urls_work_and_logout_stays_post_only(self):
        web = Client()
        self.assertContains(web.get("/records/login/"), "User Login")
        self.assertEqual(self.web.get("/records/logout/").status_code, 405)
        self.assertEqual(self.web.post("/records/logout/").status_code, 302)
        self.assertRedirects(self.web.get("/"), "/login/?next=/")

    def test_theme_stays_attached_to_user_across_all_module_shells(self):
        self.assertEqual(
            self.web.post("/records/settings/theme/", {"theme": "cyber"}).status_code,
            200,
        )
        preference = UserPreference.objects.get(user=self.user)
        original_pk = preference.pk
        for name in [
            "landing_page",
            "dashboard",
            "inventory:dashboard",
            "circuits_profiling:mainpage",
            "technical_schedule:schedule",
        ]:
            with self.subTest(route=name):
                response = self.web.get(reverse(name))
                self.assertContains(response, 'data-theme-current="cyber"')
                self.assertNotContains(response, "records/css/")
                self.assertNotContains(response, "cdn.jsdelivr.net")
                self.assertContains(response, "core/vendor/bootstrap/bootstrap.min.css")
        preference.refresh_from_db()
        self.assertEqual(preference.pk, original_pk)
        self.assertEqual(UserPreference._meta.db_table, "records_userpreference")
        other = get_user_model().objects.create_user(
            username="other", password="test-password"
        )
        self.web.force_login(other)
        self.assertContains(self.web.get("/"), 'data-theme-current="standard-light"')

    def test_theme_rejects_invalid_value_and_requires_post_with_csrf(self):
        self.assertEqual(self.web.get(reverse("save_theme")).status_code, 405)
        self.assertEqual(
            self.web.post(reverse("save_theme"), {"theme": "unknown"}).status_code, 400
        )
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.user)
        self.assertEqual(
            web.post(reverse("save_theme"), {"theme": "dark"}).status_code, 403
        )

    @override_settings(PORTAL_NAME="Future Operations Name")
    def test_brand_name_is_configurable(self):
        self.assertContains(Client().get(reverse("login")), "Future Operations Name")


class ProtectedMediaTests(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.media = self.root / "uploads"
        self.media.mkdir()
        (self.media / "test.png").write_bytes(b"image-content")
        (self.root / "private.txt").write_text("outside-media")
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.user = get_user_model().objects.create_user(username="media-viewer")
        self.web = Client()
        self.web.force_login(self.user)

    def test_upload_is_private_in_both_debug_modes(self):
        for debug in [False, True]:
            with self.subTest(debug=debug), override_settings(DEBUG=debug):
                anonymous = Client().get("/media/test.png")
                self.assertEqual(anonymous.status_code, 302)
                self.assertIn("/login/", anonymous.url)
                response = self.web.get("/media/test.png")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(b"".join(response.streaming_content), b"image-content")
                self.assertEqual(response["Content-Type"], "image/png")
                self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_traversal_directories_and_missing_files_are_not_served(self):
        for path in ["../private.txt", "%2e%2e/private.txt", "missing.png", "folder/"]:
            with self.subTest(path=path):
                self.assertEqual(self.web.get("/media/" + path).status_code, 404)

    def test_symlink_cannot_escape_media_root(self):
        try:
            (self.media / "outside.txt").symlink_to(self.root / "private.txt")
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks are unavailable on this machine")
        self.assertEqual(self.web.get("/media/outside.txt").status_code, 404)

    def test_active_content_is_downloaded_and_upload_route_is_read_only(self):
        (self.media / "test.html").write_text("<script>alert(1)</script>")
        response = self.web.get("/media/test.html")
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        list(response.streaming_content)
        self.assertEqual(self.web.post("/media/test.png").status_code, 405)
