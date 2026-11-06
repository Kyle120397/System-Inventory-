from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class NotepadTrialTests(TestCase):
    """The notepad UI trial is limited to the Records dashboard."""

    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="trial", password="test-password", first_name="Ana"
        )
        self.client.force_login(self.user)

    def test_records_dashboard_uses_notepad_ui(self):
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'data-ui="notepad"')
        self.assertContains(response, "core/css/notepad.css")
        self.assertContains(response, ", Ana!")
        self.assertContains(response, 'class="np-topbar"')

    def test_system_selector_and_other_pages_keep_classic_ui(self):
        for name in ["landing_page", "request_list", "activation_list"]:
            with self.subTest(route=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, 'data-ui="classic"')
                self.assertNotContains(response, 'class="np-topbar"')
