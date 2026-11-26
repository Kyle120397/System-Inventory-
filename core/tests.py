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
            self.web.post("/records/settings/theme/", {"theme": "notepad"}).status_code,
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
                self.assertContains(response, 'data-theme-current="notepad"')
                if name == "dashboard":
                    self.assertContains(response, "records/css/requests.css")
                else:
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
        self.assertContains(self.web.get("/"), 'data-theme-current="light"')

    def test_theme_rejects_invalid_value_and_requires_post_with_csrf(self):
        self.assertEqual(self.web.get(reverse("save_theme")).status_code, 405)
        for retired in ("unknown", "standard-light", "modern-light", "cyber"):
            with self.subTest(theme=retired):
                self.assertEqual(
                    self.web.post(reverse("save_theme"), {"theme": retired}).status_code, 400
                )
        self.assertEqual(
            [value for value, _label in UserPreference.Theme.choices],
            ["notepad", "light", "dark"],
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
        self.user = get_user_model().objects.create_superuser(username="media-admin")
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

    def test_pdf_is_served_inline_without_csp_sandbox(self):
        (self.media / "note.pdf").write_bytes(b"%PDF-1.1\ntrailer\n%%EOF\n")
        response = self.web.get("/media/note.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response["Content-Disposition"].startswith("inline;"))
        self.assertNotIn("sandbox", response.get("Content-Security-Policy", ""))
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        list(response.streaming_content)

    def test_active_content_is_downloaded_and_upload_route_is_read_only(self):
        (self.media / "test.html").write_text("<script>alert(1)</script>")
        response = self.web.get("/media/test.html")
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        list(response.streaming_content)
        self.assertEqual(self.web.post("/media/test.png").status_code, 405)


class AccountSettingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(
            username="account-owner", email="owner@example.com", password="Existing-River-67!"
        )
        cls.other = User.objects.create_user(
            username="other-account", password="Other-Cloud-29!"
        )
        cls.admin = User.objects.create_superuser(
            username="account-admin", password="Admin-River-67!"
        )

    def setUp(self):
        self.web = Client()
        self.web.force_login(self.user)

    def test_settings_requires_login_and_is_available_without_records_access(self):
        response = Client().get(reverse("settings"))
        self.assertRedirects(response, "/login/?next=/settings/")
        for route in [reverse("settings"), reverse("legacy_settings"), "/settings/?section=password"]:
            with self.subTest(route=route):
                response = self.web.get(route)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "records/css/")
                self.assertNotContains(response, "Users and access")
                self.assertNotContains(response, self.other.username)
                self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(self.web.get("/settings/?section=password"), "Current password")

    def test_account_menu_is_shared_and_module_back_links_are_removed(self):
        self.web.force_login(self.admin)
        for name in ["landing_page", "dashboard", "technical_schedule:schedule", "inventory:dashboard", "circuits_profiling:mainpage"]:
            with self.subTest(name=name):
                response = self.web.get(reverse(name))
                self.assertContains(response, 'class="account-action account-settings-link"', count=1)
                self.assertContains(response, 'class="account-action account-logout-button"', count=1)
                self.assertNotContains(response, 'id="accountMenuToggle"')
                self.assertContains(response, 'href="/settings/?return_to=', count=1)
                self.assertNotContains(response, '<span class="sidebar-label">Settings</span>')
                self.assertNotContains(response, '<span class="sidebar-label">Operations Portal</span>')
                self.assertNotContains(response, 'Back to Records')
                if name != "landing_page":
                    self.assertContains(response, 'class="sidebar-brand"')
                    # A visible "All modules" button leads back to the module selector.
                    self.assertContains(response, 'class="sidebar-home" title="All modules" aria-label="All modules"')
                    self.assertContains(response, '<span class="sidebar-home-text">All modules</span>', html=False)

    def test_access_overview_checks_each_auth_permission(self):
        from django.contrib.auth.models import Permission

        self.assertEqual(self.web.get("/settings/?section=access").status_code, 403)
        self.user.user_permissions.add(Permission.objects.get(
            content_type__app_label="auth", codename="view_user"
        ))
        response = self.web.get("/settings/?section=access")
        self.assertContains(response, "Current Users")
        self.assertContains(response, self.other.username)
        self.assertNotContains(response, "Groups / Roles")
        self.user.user_permissions.add(Permission.objects.get(
            content_type__app_label="auth", codename="view_group"
        ))
        self.assertContains(self.web.get("/settings/?section=access"), "Groups / Roles")

    def test_password_change_updates_only_current_user_and_keeps_current_session(self):
        another_session = Client()
        another_session.force_login(self.user)
        response = self.web.post("/settings/?section=password", {
            "old_password": "Existing-River-67!",
            "new_password1": "Fresh-Forest-62!",
            "new_password2": "Fresh-Forest-62!",
            "user": self.other.pk,
        })
        self.assertRedirects(response, "/settings/?section=password&return_to=%2F")
        self.user.refresh_from_db()
        self.other.refresh_from_db()
        self.assertTrue(self.user.check_password("Fresh-Forest-62!"))
        self.assertFalse(self.user.check_password("Existing-River-67!"))
        self.assertTrue(self.other.check_password("Other-Cloud-29!"))
        self.assertEqual(self.web.get(reverse("settings")).status_code, 200)
        self.assertEqual(another_session.get(reverse("settings")).status_code, 302)

    def test_invalid_password_changes_keep_original_password(self):
        cases = [
            ("wrong-current", "Fresh-Forest-62!", "Fresh-Forest-62!", "old_password"),
            ("Existing-River-67!", "Fresh-Forest-62!", "Does-not-match-82!", "new_password2"),
            ("Existing-River-67!", "tiny", "tiny", "new_password2"),
            ("Existing-River-67!", "123456789", "123456789", "new_password2"),
        ]
        for current, new, confirmation, field in cases:
            with self.subTest(field=field, password_length=len(new)):
                response = self.web.post("/settings/?section=password", {
                    "old_password": current, "new_password1": new,
                    "new_password2": confirmation,
                })
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["password_form"].errors)
                self.assertNotContains(response, 'value="' + new + '"')
                self.user.refresh_from_db()
                self.assertTrue(self.user.check_password("Existing-River-67!"))

    def test_password_change_requires_csrf(self):
        web = Client(enforce_csrf_checks=True)
        web.force_login(self.user)
        response = web.post("/settings/?section=password", {
            "old_password": "Existing-River-67!",
            "new_password1": "Fresh-Forest-62!", "new_password2": "Fresh-Forest-62!",
        })
        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Existing-River-67!"))

    def test_profile_updates_first_last_and_email(self):
        response = self.web.post("/settings/?section=profile", {
            "form_name": "profile",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "email": "ada@wni.local",
        })
        self.assertRedirects(response, "/settings/?section=profile&return_to=%2F")
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Ada")
        self.assertEqual(self.user.last_name, "Lovelace")
        self.assertEqual(self.user.email, "ada@wni.local")
        page = self.web.get("/settings/?section=profile")
        self.assertContains(page, "Personal information")
        self.assertContains(page, 'value="ada@wni.local"')

    def test_staff_can_create_user_with_email(self):
        self.web.force_login(self.admin)
        response = self.web.get("/settings/?section=access")
        self.assertContains(response, "Add user")
        self.assertContains(response, "owner@example.com")
        self.assertEqual(self.web.get(reverse("user_create")).status_code, 200)
        created = self.web.post(reverse("user_create"), {
            "username": "new-desk",
            "first_name": "Pat",
            "last_name": "Lee",
            "email": "pat.lee@wni.local",
            "password1": "Desk-River-41!",
            "password2": "Desk-River-41!",
            "is_active": "on",
        })
        self.assertRedirects(created, "/settings/?section=access&return_to=%2F")
        User = get_user_model()
        person = User.objects.get(username="new-desk")
        self.assertEqual(person.email, "pat.lee@wni.local")
        self.assertEqual(person.get_full_name(), "Pat Lee")
        self.assertTrue(person.check_password("Desk-River-41!"))

    def test_regular_user_cannot_create_accounts(self):
        self.assertEqual(self.web.get(reverse("user_create")).status_code, 403)

    def test_theme_change_ignores_forged_user_id(self):
        UserPreference.objects.create(user=self.other, theme="notepad")
        response = self.web.post(reverse("save_theme"), {"theme": "dark", "user": self.other.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(UserPreference.objects.get(user=self.user).theme, "dark")
        self.assertEqual(UserPreference.objects.get(user=self.other).theme, "notepad")
