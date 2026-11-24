import io
from datetime import date, datetime, time
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from .models import ChatReport, ConcernType, CSProfile, Local
from .services import accounts, normalize
from .services.importer import import_workbook

User = get_user_model()


class NormalizeTests(TestCase):
    def test_concern_typos_and_case_fold_together(self):
        self.assertEqual(normalize.normalize_concern("Job Order Follw-up"), ("Job Order Follow-up", True))
        self.assertEqual(normalize.normalize_concern("No internet- Network Outage")[0], "No Internet - Network Outage")
        self.assertEqual(normalize.normalize_concern("No Internet- Isolated")[0], "No Internet - Isolated")
        self.assertEqual(normalize.normalize_concern("UPS Request ")[0], "UPS Request")
        self.assertEqual(normalize.normalize_concern("Upgarde/Downgrade")[0], "Upgrade/Downgrade")
        self.assertEqual(normalize.normalize_concern("Something new"), ("Something new", False))

    def test_local_typos(self):
        self.assertEqual(normalize.normalize_local("NEW WOLRD")[0], "NEWWORLD")
        self.assertEqual(normalize.normalize_local("l&s")[0], "L&S")
        self.assertEqual(normalize.normalize_local(""), ("", True))

    def test_time_parsing(self):
        self.assertEqual(normalize.parse_time("Wed 8:31 PM"), time(20, 31))
        self.assertEqual(normalize.parse_time("7;14 pm"), time(19, 14))
        self.assertEqual(normalize.parse_time("9::48 pm"), time(21, 48))
        self.assertEqual(normalize.parse_time("6:23 P M"), time(18, 23))
        self.assertEqual(normalize.parse_time("12:05 AM"), time(0, 5))
        self.assertEqual(normalize.parse_time(time(7, 8, 50, 289000)), time(7, 8, 50))
        self.assertIsNone(normalize.parse_time("37 PM"))
        self.assertIsNone(normalize.parse_time(None))

    def test_agent_parsing(self):
        self.assertEqual(normalize.parse_agent("JD251"), ("JD 251", 251))
        self.assertEqual(normalize.parse_agent("Erica 218"), ("Erica 218", 218))
        self.assertEqual(normalize.parse_agent("Trainee"), ("Trainee", None))
        self.assertEqual(normalize.parse_agent(None), ("", None))

    def test_date_parsing(self):
        self.assertEqual(normalize.parse_date("January 1, 2026 12:00 AM"), date(2026, 1, 1))
        self.assertEqual(normalize.parse_date(datetime(2026, 3, 4)), date(2026, 3, 4))
        self.assertIsNone(normalize.parse_date("soon"))


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_module_roles", legacy=True, stdout=StringIO())
        cls.erica = accounts.create_agent(username="erica", password="pass-Word-123", display_name="Erica", cs_number=218)
        cls.vernize = accounts.create_agent(username="vernize", password="pass-Word-123", display_name="Vernize", cs_number=212)
        cls.manager = User.objects.create_user("boss", password="pass")
        cls.manager.groups.add(Group.objects.get(name="Chat Monitoring Manager"))
        cls.viewer = User.objects.create_user("viewer", password="pass")
        cls.viewer.groups.add(Group.objects.get(name="Chat Monitoring Viewer"))
        cls.outsider = User.objects.create_user("outsider", password="pass")
        cls.padeco = Local.objects.get(name="PADECO")
        cls.sbc = Local.objects.get(name="SBC")
        cls.outage = ConcernType.objects.get(name="No Internet - Network Outage")
        cls.slow = ConcernType.objects.get(name="Slow/Intermittent Connection")
        cls.posting = ConcernType.objects.get(name="Payment Posting")

    def setUp(self):
        override = override_settings(
            DEBUG=True,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        )
        override.enable()
        self.addCleanup(override.disable)

    def report(self, profile, local, concern, name="Juan", when=None, **extra):
        return ChatReport.objects.create(
            agent=profile.user, agent_label=profile.label, local=local, concern=concern,
            facebook_name=name, reported_at=when or timezone.now(), **extra,
        )


class AccountTests(Base):
    def test_cs_number_is_unique_and_label_includes_it(self):
        self.assertEqual(self.erica.label, "Erica 218")
        with self.assertRaises(Exception):
            accounts.create_agent(username="dup", password="pass-Word-123", display_name="Dup", cs_number=218)

    def test_manager_creates_account_through_the_page(self):
        self.manager.user_permissions.add(*__import__("django").contrib.auth.models.Permission.objects.filter(codename="add_user"))
        self.client.force_login(self.manager)
        response = self.client.post(reverse("chat_monitoring:settings_agents"), {
            "display_name": "Ghail", "cs_number": 222, "username": "ghail", "email": "", "password": "Str0ng-pass-99",
        })
        self.assertRedirects(response, reverse("chat_monitoring:settings_agents"))
        profile = CSProfile.objects.get(cs_number=222)
        self.assertTrue(profile.user.groups.filter(name=accounts.AGENT_GROUP).exists())
        taken = self.client.post(reverse("chat_monitoring:settings_agents"), {
            "display_name": "Other", "cs_number": 222, "username": "other", "password": "Str0ng-pass-99",
        })
        self.assertContains(taken, "already belongs")

    def test_agent_cannot_open_account_settings(self):
        self.client.force_login(self.erica.user)
        self.assertEqual(self.client.get(reverse("chat_monitoring:settings_agents")).status_code, 403)

    def test_module_denied_without_permission(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(reverse("chat_monitoring:dashboard")).status_code, 403)


class GridTests(Base):
    def payload(self, **over):
        data = {
            "local": self.padeco.pk, "facebook_name": "  Maria   Santos ", "concern": self.outage.pk,
            "date": "2026-11-20", "time": "08:15", "remarks": "",
        }
        data.update(over)
        return data

    def test_save_sets_agent_from_session_not_form(self):
        self.client.force_login(self.erica.user)
        response = self.client.post(reverse("chat_monitoring:row_save"), self.payload(agent=self.vernize.user.pk, agent_label="Vernize 212"))
        self.assertEqual(response.status_code, 200)
        report = ChatReport.objects.get()
        self.assertEqual(report.agent, self.erica.user)
        self.assertEqual(report.agent_label, "Erica 218")
        self.assertEqual(report.facebook_name, "Maria Santos")
        self.assertEqual(timezone.localtime(report.reported_at).strftime("%H:%M"), "08:15")

    def test_agent_cannot_edit_or_delete_anothers_row(self):
        theirs = self.report(self.vernize, self.padeco, self.slow)
        self.client.force_login(self.erica.user)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_save"), self.payload(id=theirs.pk)).status_code, 403)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_delete", args=[theirs.pk])).status_code, 403)
        self.assertTrue(ChatReport.objects.filter(pk=theirs.pk).exists())

    def test_agent_edits_and_deletes_own_row(self):
        mine = self.report(self.erica, self.padeco, self.slow)
        self.client.force_login(self.erica.user)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_save"), self.payload(id=mine.pk, concern=self.posting.pk)).status_code, 200)
        mine.refresh_from_db()
        self.assertEqual(mine.concern, self.posting)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_delete", args=[mine.pk])).status_code, 200)
        self.assertFalse(ChatReport.objects.exists())

    def test_manager_can_edit_any_row(self):
        theirs = self.report(self.vernize, self.padeco, self.slow)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_save"), self.payload(id=theirs.pk)).status_code, 200)
        theirs.refresh_from_db()
        self.assertEqual(theirs.agent, self.vernize.user)

    def test_viewer_cannot_write(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_save"), self.payload()).status_code, 403)
        self.assertEqual(self.client.get(reverse("chat_monitoring:log")).status_code, 403)

    def test_invalid_row_is_rejected(self):
        self.client.force_login(self.erica.user)
        response = self.client.post(reverse("chat_monitoring:row_save"), self.payload(concern="", time="nope"))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ChatReport.objects.exists())

    def test_paste_creates_rows_and_is_all_or_nothing(self):
        self.client.force_login(self.erica.user)
        good = "Erica 218\tPADECO\tAna\tNo internet- Network Outage\tNovember 20, 2026\t8:31 PM\nErica 218\tSBC\tBen\tPayment Posting\t2026-11-20\t"
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_paste"), {"text": good}).json()["created"], 2)
        bad = "Erica 218\tPADECO\tCy\tPayment Posting\t2026-11-20\t\nErica 218\tNOWHERE\tDi\tPayment Posting\t2026-11-20\t"
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_paste"), {"text": bad}).status_code, 400)
        self.assertEqual(ChatReport.objects.count(), 2)

    def test_paste_agent_column_rules(self):
        row = "Vernize 212\tPADECO\tEli\tPayment Posting\t2026-11-20\t9:00 AM"
        self.client.force_login(self.erica.user)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_paste"), {"text": row}).status_code, 400)
        blank = "\tPADECO\tEli\tPayment Posting\t2026-11-20\t9:00 AM"
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_paste"), {"text": blank}).json()["created"], 1)
        self.assertEqual(ChatReport.objects.get().agent, self.erica.user)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_paste"), {"text": row}).json()["created"], 1)
        mine = ChatReport.objects.get(facebook_name="Eli", agent_label="Vernize 212")
        self.assertEqual(mine.agent, self.vernize.user)
        unknown = "Nobody 999\tPADECO\tZed\tPayment Posting\t2026-11-20\t9:00 AM"
        self.assertEqual(self.client.post(reverse("chat_monitoring:row_paste"), {"text": unknown}).status_code, 400)

    def test_log_page_renders(self):
        self.client.force_login(self.erica.user)
        self.assertContains(self.client.get(reverse("chat_monitoring:log")), "cmLogForm")

    def test_log_page_shows_only_my_ten_most_recent_with_filtered_see_more(self):
        now = timezone.now()
        for i in range(12):
            self.report(self.erica, self.padeco, self.slow, name=f"Mine{i:02d}", when=now - timezone.timedelta(minutes=i))
        self.report(self.vernize, self.padeco, self.slow, name="Theirs", when=now)
        self.client.force_login(self.erica.user)
        response = self.client.get(reverse("chat_monitoring:log"))
        self.assertEqual(len(response.context["recent"]), 10)
        self.assertContains(response, "Mine00")
        self.assertNotContains(response, "Mine11")
        self.assertNotContains(response, "Theirs")
        url = response.context["see_more_url"]
        self.assertIn("agent=Erica+218", url)
        listing = self.client.get(url)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.context["page_obj"].paginator.count, 12)


class DashboardTests(Base):
    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.report(self.erica, self.padeco, self.outage, when=now)
        self.report(self.erica, self.padeco, self.outage, when=now)
        self.report(self.vernize, self.sbc, self.slow, when=now)
        self.report(self.vernize, self.sbc, self.posting, when=now)

    def data(self, **params):
        self.client.force_login(self.viewer)
        return self.client.get(reverse("chat_monitoring:dashboard"), params).context["data"]

    def test_counts_and_groups(self):
        data = self.data()
        self.assertEqual(data["total"], 4)
        self.assertEqual(data["outage_count"], 2)
        self.assertEqual(data["network_count"], 3)
        self.assertEqual(data["service_count"], 1)
        self.assertEqual(data["concerns"][0]["label"], "No Internet - Network Outage")

    def test_rows_link_to_reports_with_same_date_range(self):
        self.client.force_login(self.viewer)
        params = {"date_from": "2020-01-01", "date_to": "2099-12-31"}
        data = self.client.get(reverse("chat_monitoring:dashboard"), params).context["data"]
        for rows in (data["concerns"], data["by_local"], data["by_agent"]):
            for row in rows:
                self.assertIn("date_from=2020-01-01", row["url"])
                self.assertIn("date_to=2099-12-31", row["url"])
                listing = self.client.get(row["url"])
                self.assertEqual(listing.context["page_obj"].paginator.count, row["n"], row["label"])
        self.report(self.erica, self.padeco, self.slow, name="Maria", when=timezone.now())
        self.report(self.erica, self.padeco, self.slow, name="Maria", when=timezone.now())
        self.report(self.erica, self.padeco, self.slow, name="Maria", when=timezone.now())
        self.report(self.erica, self.padeco, self.slow, name="Maria Santos", when=timezone.now())
        data = self.client.get(reverse("chat_monitoring:dashboard"), params).context["data"]
        row = next(r for r in data["repeat_names"] if r["label"] == "Maria")
        listing = self.client.get(row["url"])
        self.assertEqual(listing.context["page_obj"].paginator.count, 3)
        self.assertContains(listing, "Customer:")

    def test_filters_are_remembered_until_reset(self):
        self.client.force_login(self.viewer)
        url = reverse("chat_monitoring:dashboard")
        self.client.get(url, {"date_from": "2020-01-01", "date_to": "2099-12-31", "agent": "Erica 218"})
        again = self.client.get(url)
        self.assertEqual(again.context["data"]["total"], 2)
        self.assertEqual(again.context["filters"]["agent"], "Erica 218")
        reports = self.client.get(reverse("chat_monitoring:report_list"))
        self.assertEqual(reports.context["page_obj"].paginator.count, 4)  # separate memory per page
        cleared = self.client.get(url, {"reset": "1"})
        self.assertEqual(cleared.context["filters"]["agent"], "")
        self.assertEqual(self.client.get(url).context["filters"]["agent"], "")

    def test_report_filters_survive_paging_and_export(self):
        self.client.force_login(self.viewer)
        url = reverse("chat_monitoring:report_list")
        self.client.get(url, {"agent": "Erica 218"})
        page = self.client.get(url, {"page": "1"})
        self.assertEqual(page.context["page_obj"].paginator.count, 2)
        self.assertContains(page, "agent=Erica+218")

    def test_local_and_group_filters(self):
        self.assertEqual(self.data(local=self.sbc.pk)["total"], 2)
        self.assertEqual(self.data(local=self.sbc.pk, group="service")["total"], 1)
        self.assertEqual(self.data(agent="Erica 218")["total"], 2)

    def test_bad_filter_values_are_ignored(self):
        self.assertEqual(self.data(local="abc", group="x", date_from="nope")["total"], 4)

    def test_report_list_and_export(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(reverse("chat_monitoring:report_list")).status_code, 200)
        response = self.client.get(reverse("chat_monitoring:report_export"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response["Content-Type"])


def make_workbook(rows, title="NOVEMBER 2026"):
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.append(["AGENT", "LOCAL", "FACEBOOK NAME", "CONCERN", "DATE", "TIME"])
    for row in rows:
        ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


class ImportTests(Base):
    rows = [
        ["Erica 218", "PADECO", "Ana", "No internet- Network Outage", datetime(2026, 11, 2), time(8, 0)],
        ["JD251", "NEW WOLRD", "Ben", "Job Order Follw-up", datetime(2026, 11, 2), "Wed 8:31 PM"],
        ["Shei 234", "No internet- LOS", "Cy", "", datetime(2026, 11, 3), None],
        [None, None, None, None, datetime(2026, 11, 3), None],
        ["Erica 218", "SBC", "Di", "Payment Posting", None, time(9, 0)],
        ["Erica 218", "SBC", "Ed", "Brand New Concern", datetime(2026, 11, 4), time(10, 0)],
        ["Erica 218", "No internet- Network Outage", "Flo", "No internet- Network Outage", datetime(2026, 11, 4), time(11, 0)],
        ["Erica 218", "SBC", "Gus", "Billing", datetime(2026, 11, 4), time(12, 0)],
        ["Erica 218", "SBC", "Gus", "Billing", datetime(2026, 11, 4), time(12, 0)],
    ]

    def test_import_cleans_and_matches(self):
        result = import_workbook(make_workbook(self.rows))
        self.assertEqual(result["created"], 7)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["new_locals"], [])
        self.assertIsNone(ChatReport.objects.get(facebook_name="Flo").local)
        self.assertEqual(result["blank"], 1)
        self.assertEqual(result["time_missing"], 1)
        ana = ChatReport.objects.get(facebook_name="Ana")
        self.assertEqual(ana.agent, self.erica.user)
        ben = ChatReport.objects.get(facebook_name="Ben")
        self.assertEqual((ben.local.name, ben.concern.name), ("NEWWORLD", "Job Order Follow-up"))
        self.assertEqual(timezone.localtime(ben.reported_at).strftime("%H:%M"), "20:31")
        cy = ChatReport.objects.get(facebook_name="Cy")
        self.assertIsNone(cy.local)
        self.assertEqual(cy.concern.name, "No Internet - LOS")
        self.assertFalse(cy.time_known)
        self.assertEqual(ChatReport.objects.get(facebook_name="Ed").concern.group, "other")

    def test_import_is_idempotent_and_dry_run_saves_nothing(self):
        self.assertEqual(import_workbook(make_workbook(self.rows), dry_run=True)["created"], 7)
        self.assertEqual(ChatReport.objects.count(), 0)
        self.assertFalse(ConcernType.objects.filter(name="Brand New Concern").exists())
        import_workbook(make_workbook(self.rows))
        again = import_workbook(make_workbook(self.rows))
        self.assertEqual(again["created"], 0)
        self.assertEqual(again["duplicates"], 7)
        self.assertEqual(ChatReport.objects.count(), 7)

    def test_import_creates_agents_without_a_usable_password(self):
        rows = [["Ally 241", "SBC", f"C{i}", "Billing", datetime(2026, 11, 2), time(8, i)] for i in range(4)]
        rows += [["Allyzia 241", "SBC", "C4", "Billing", datetime(2026, 11, 2), time(9, 0)]]
        rows += [["Typo 99", "SBC", "T", "Billing", datetime(2026, 11, 2), time(9, 5)]]
        preview = import_workbook(make_workbook(rows), dry_run=True)
        self.assertEqual(preview["new_agents"], ["Ally 241"])
        self.assertFalse(CSProfile.objects.filter(cs_number=241).exists())
        result = import_workbook(make_workbook(rows))
        profile = CSProfile.objects.get(cs_number=241)
        self.assertEqual(profile.label, "Ally 241")
        self.assertFalse(profile.user.has_usable_password())
        self.assertTrue(profile.user.groups.filter(name=accounts.AGENT_GROUP).exists())
        self.assertFalse(CSProfile.objects.filter(cs_number=99).exists())
        self.assertEqual(ChatReport.objects.filter(agent=profile.user).count(), 5)
        self.assertEqual(set(ChatReport.objects.filter(agent=profile.user).values_list("agent_label", flat=True)), {"Ally 241"})
        self.assertEqual(import_workbook(make_workbook(rows))["created"], 0)

    def test_other_sheets_are_ignored(self):
        self.assertEqual(import_workbook(make_workbook(self.rows, title="Notes"))["created"], 0)

    def test_import_page_is_manager_only(self):
        self.client.force_login(self.erica.user)
        self.assertEqual(self.client.get(reverse("chat_monitoring:import_workbook")).status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("chat_monitoring:import_workbook")).status_code, 200)


class PasteAndEditTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Permission

        self.user = get_user_model().objects.create_superuser("pasteuser", password="x")
        self.user.user_permissions.set(Permission.objects.filter(
            content_type__app_label="chat_monitoring",
            codename__in=["add_chatreport", "change_chatreport", "view_chatreport", "change_csprofile"],
        ))
        self.client.force_login(self.user)
        self.local = Local.objects.create(name="TESTLOCAL")
        self.concern = ConcernType.objects.create(name="TEST CONCERN")

    def test_paste_skips_duplicates(self):
        from .services.paste import paste_reports

        from .services import accounts

        accounts.create_agent(username="x901", password="pass-Word-123", display_name="X", cs_number=901)
        text = "X 901\tTESTLOCAL\tJuan Dela Cruz\tTEST CONCERN\tJanuary 5, 2026\t10:30 AM\nX 901\tTESTLOCAL\tjuan  dela cruz\tTEST CONCERN\t2026-01-05\t10:30\nX 901\tTESTLOCAL\tMaria\tTEST CONCERN\t2026-01-05\t10:30"
        first = paste_reports(text, self.user, "X 1")
        self.assertEqual((first["created"], first["duplicates"]), (2, 1))
        again = paste_reports(text, self.user, "X 1")
        self.assertEqual((again["created"], again["duplicates"]), (0, 3))

    def test_edit(self):
        from django.utils import timezone

        report = ChatReport.objects.create(
            agent=self.user, local=self.local, concern=self.concern, facebook_name="Old", reported_at=timezone.now()
        )
        response = self.client.post(f"/chat-monitoring/reports/{report.pk}/edit/", {
            "facebook_name": "New", "local": self.local.pk, "concern": self.concern.pk,
            "date": "2026-02-01", "time": "09:15", "remarks": "r",
        })
        self.assertEqual(response.status_code, 302)
        report.refresh_from_db()
        self.assertEqual(report.facebook_name, "New")


class HourFilterTests(TestCase):
    def test_hour_filter(self):
        from .queries import apply_filters

        at = timezone.make_aware(datetime(2026, 1, 5, 13, 30))
        ChatReport.objects.create(reported_at=at, facebook_name="A")
        ChatReport.objects.create(reported_at=at.replace(hour=9), facebook_name="B")
        params = {"date_from": "2026-01-01", "date_to": "2026-01-31", "hour": "13"}
        qs, cleaned = apply_filters(ChatReport.objects.all(), params)
        self.assertEqual([r.facebook_name for r in qs], ["A"])
        self.assertEqual(cleaned["hour"], "13")


class OutageFilterTests(TestCase):
    def test_outage_filter(self):
        from .queries import apply_filters

        at = timezone.make_aware(datetime(2026, 1, 5, 13, 30))
        out = ConcernType.objects.create(name="OUT", is_outage=True)
        other = ConcernType.objects.create(name="OTH")
        ChatReport.objects.create(reported_at=at, concern=out)
        ChatReport.objects.create(reported_at=at, concern=other)
        qs, cleaned = apply_filters(ChatReport.objects.all(), {"date_from": "2026-01-01", "date_to": "2026-01-31", "outage": "1"})
        self.assertEqual(qs.count(), 1)
        self.assertEqual(cleaned["outage"], "1")