"""Validate module context and asset routing through the real template loader."""
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.test import TestCase


class SettingsOriginNavigationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser("origin-admin")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_origin_navigation_survives_section_changes_without_duplicate_labels(self):
        destinations = {
            "/records/requests/?status=processing": "Dashboard",
            "/circuits/?type=corporate": "All Circuits",
            "/inventory/stockroom/": "Stockroom",
            "/schedule/?month=2026-10": "Monthly Schedule",
            "/templates/list/": "All Templates",
            "/ticketing/": "Dashboard",
        }
        for destination, label in destinations.items():
            for section in ("appearance", "profile", "password", "access"):
                with self.subTest(destination=destination, section=section):
                    response = self.client.get("/settings/?" + urlencode({"return_to": destination, "section": section}))
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.context["settings_return"]["url"], destination)
                    self.assertContains(response, f'<span class="sidebar-label">{label}</span>')
                    self.assertContains(response, 'class="sidebar-module"', count=1)
                    self.assertNotContains(response, 'class="sidebar-module-context"')

    def test_external_return_url_never_populates_module_navigation(self):
        response = self.client.get("/settings/?return_to=https://example.com/circuits/")
        self.assertEqual(response.context["settings_return"]["url"], "/")
        self.assertNotContains(response, 'class="settings-module-nav"')
