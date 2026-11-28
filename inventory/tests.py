import importlib
from datetime import date, timedelta
from decimal import Decimal

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import CollectionRecordForm, EquipmentReleaseForm, ProductForm
from .models import CollectionRecord, EquipmentRelease, Product, StockDelivery, StockUnit
from .releases import UnitUnavailable, save_release
from .units import normalize_mac, parse_unit_lines


def _png_bytes():
    """A tiny real PNG, for picture uploads."""
    from io import BytesIO

    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (4, 4), (40, 120, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def _inventory_user(username, codenames=None, **fields):
    """A user with every inventory permission, or only the listed codenames."""
    user = get_user_model().objects.create_user(username=username, password="test-pass-123", **fields)
    perms = Permission.objects.filter(content_type__app_label="inventory")
    if codenames is not None:
        perms = perms.filter(codename__in=codenames)
    user.user_permissions.add(*perms)
    return user


def _release(**kwargs):
    values = {
        "release_date": timezone.localdate(),
        "activity": EquipmentRelease.Activity.INSTALLATION,
        "equipment": "Test Modem",
        "technical_in_charge": "Field Engineer",
    }
    values.update(kwargs)
    return EquipmentRelease.objects.create(**values)


class InventoryWorkflowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="inventorytester",
            password="test-pass-123",
        )
        self.user.user_permissions.add(*Permission.objects.filter(content_type__app_label="inventory"))
        self.client.force_login(self.user)
        self.product = Product.objects.create(
            name="MERCUSYS MR30G",
            serial="MR30G-STOCK",
            category="modem",
            local="WeaveTech",
            quantity=2,
            price=Decimal("1000.00"),
        )

    def test_dashboard_loads(self):
        response = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_count_pending_product_uses_typed_serial_and_can_start_without_status(self):
        # Products waiting for their physical count keep the typed flow and typed quantity.
        Product.objects.filter(pk=self.product.pk).update(tracks_units=False)
        response = self.client.post(
            reverse("inventory:release_create"),
            {
                "release_date": timezone.localdate().isoformat(),
                "activity": EquipmentRelease.Activity.INSTALLATION,
                "product": self.product.pk,
                "serial_number": "08-8a-f1-ba-87-88",
                "remarks": "2F-17 Wharton",
                "status": "",
                "technical_in_charge": "Field Engineer",
                "endorsed_to": "",
            },
        )
        self.assertRedirects(response, reverse("inventory:release_list"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 2)

        release = EquipmentRelease.objects.get()
        self.assertEqual(release.equipment, "MERCUSYS MR30G")
        self.assertEqual(release.status, "")
        self.assertIsNone(release.legacy_product)
        self.assertIsNone(release.unit)
        self.assertEqual(release.mac_address, "08:8A:F1:BA:87:88")

    def test_release_can_be_updated_after_viber_confirmation(self):
        release = EquipmentRelease.objects.create(
            release_date=timezone.localdate(),
            activity=EquipmentRelease.Activity.INSTALLATION,
            equipment="MERCUSYS MR30G",
            remarks="2F-17 Wharton",
            technical_in_charge="Field Engineer",
            created_by=self.user,
            updated_by=self.user,
        )
        response = self.client.post(
            reverse("inventory:release_update", args=[release.pk]),
            {
                "release_date": release.release_date.isoformat(),
                "activity": release.activity,
                "equipment": release.equipment,
                "gpon": "",
                "serial_number": "",
                "mac_address": "",
                "remarks": release.remarks,
                "status": EquipmentRelease.Status.INSTALLED,
                "technical_in_charge": release.technical_in_charge,
                "endorsed_to": "Mark",
            },
        )
        self.assertRedirects(response, reverse("inventory:release_list"))
        release.refresh_from_db()
        self.assertEqual(release.status, EquipmentRelease.Status.INSTALLED)
        self.assertEqual(release.endorsed_to, "Mark")

    def test_equipment_choices_come_from_products(self):
        response = self.client.get(reverse("inventory:release_create"))
        self.assertContains(response, "MERCUSYS MR30G")

    def test_collection_total(self):
        record = CollectionRecord.objects.create(
            collection_date=timezone.localdate(),
            cash_amount=Decimal("7000.00"),
            online_payment=Decimal("3000.00"),
            prepared_by="Andrew",
            approved_by="Josef",
        )
        self.assertEqual(record.total_amount, Decimal("10000.00"))


class ReadGateTests(TestCase):
    """Inventory pages need all three view permissions (core ModuleAccessMiddleware)."""

    VIEW_PERMS = ["view_product", "view_stockunit", "view_equipmentrelease", "view_collectionrecord"]
    READ_ROUTES = [
        "dashboard", "product_list", "release_list", "collection_list",
        "reports", "release_export_csv", "collection_export_csv",
    ]

    def test_all_view_permissions_open_every_read_page(self):
        self.client.force_login(_inventory_user("reader", self.VIEW_PERMS))
        for name in self.READ_ROUTES:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse("inventory:" + name)).status_code, 200)

    def test_missing_one_view_permission_blocks_every_read_page(self):
        self.client.force_login(_inventory_user("partial", self.VIEW_PERMS[:2]))
        for name in self.READ_ROUTES:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse("inventory:" + name)).status_code, 403)

    def test_write_permission_without_read_access_is_still_blocked(self):
        self.client.force_login(_inventory_user("writer-only", ["add_equipmentrelease"]))
        self.assertEqual(self.client.get(reverse("inventory:release_create")).status_code, 403)

    def test_anonymous_users_are_sent_to_login(self):
        response = self.client.get(reverse("inventory:release_export_csv"))
        self.assertEqual(response.status_code, 302)


class ReleaseFilterTests(TestCase):
    def setUp(self):
        self.client.force_login(_inventory_user("filters"))
        self.current = _release(equipment="Current Modem", serial_number="CUR-001")
        self.old = _release(
            release_date=date(2025, 1, 5), equipment="Old Router",
            serial_number="OLD-001", mac_address="AA:BB:CC:00:11:22",
        )
        self.url = reverse("inventory:release_list")

    def rows(self, response):
        return list(response.context["page_obj"].object_list)

    def test_default_view_is_the_current_month(self):
        response = self.client.get(self.url)
        self.assertEqual(self.rows(response), [self.current])
        self.assertEqual(response.context["date_scope"], "month")
        self.assertContains(response, "Show all dates")

    def test_search_covers_all_dates(self):
        response = self.client.get(self.url, {"search": "OLD-001"})
        self.assertEqual(self.rows(response), [self.old])
        self.assertEqual(response.context["date_scope"], "all")

    def test_search_by_mac_finds_an_old_unit(self):
        response = self.client.get(self.url, {"search": "aa:bb:cc:00"})
        self.assertEqual(self.rows(response), [self.old])

    def test_range_all_lists_every_month(self):
        response = self.client.get(self.url, {"range": "all"})
        self.assertEqual(set(self.rows(response)), {self.current, self.old})

    def test_explicit_date_range(self):
        response = self.client.get(self.url, {"start_date": "2025-01-01", "end_date": "2025-01-31"})
        self.assertEqual(self.rows(response), [self.old])
        self.assertEqual(response.context["start_date"], date(2025, 1, 1))

    def test_default_month_is_not_written_into_the_date_inputs(self):
        response = self.client.get(self.url)
        self.assertIsNone(response.context["start_date"])
        self.assertIsNone(response.context["end_date"])

    def test_invalid_calendar_date_is_ignored_with_a_notice(self):
        response = self.client.get(self.url, {"start_date": "2026-02-30"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An invalid date was ignored")
        self.assertEqual(self.rows(response), [self.current])

    def test_malformed_date_is_ignored(self):
        response = self.client.get(self.url, {"end_date": "not-a-date"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An invalid date was ignored")

    def test_activity_and_blank_status_filters(self):
        _release(activity=EquipmentRelease.Activity.PULL_OUT, status=EquipmentRelease.Status.RETURNED)
        response = self.client.get(self.url, {"activity": "pull_out"})
        self.assertEqual(len(self.rows(response)), 1)
        response = self.client.get(self.url, {"status": "blank"})
        self.assertEqual(self.rows(response), [self.current])
        response = self.client.get(self.url, {"status": "not-a-status"})
        self.assertEqual(response.context["selected_status"], "")

    def test_pagination_links_keep_url_encoded_filters(self):
        for number in range(30):
            _release(equipment=f"A&B unit {number}")
        response = self.client.get(self.url, {"search": "A&B"})
        self.assertEqual(response.context["page_obj"].paginator.num_pages, 2)
        self.assertContains(response, "?search=A%26B&page=2")
        page_two = self.client.get(self.url, {"search": "A&B", "page": 2})
        self.assertEqual(len(self.rows(page_two)), 5)


class ProductTests(TestCase):
    def setUp(self):
        self.client.force_login(_inventory_user("stock"))
        self.url = reverse("inventory:product_list")

    def product(self, serial, **kwargs):
        values = {"name": "Modem", "serial": serial, "quantity": 1, "price": Decimal("100.00")}
        values.update(kwargs)
        return Product.objects.create(**values)

    def form_data(self, **overrides):
        data = {"name": "Router", "serial": "R-1", "category": "other", "quantity": 1,
                "price": "10.00", "date": "2026-11-01"}
        data.update(overrides)
        return data

    def test_new_world_filter_matches(self):
        self.product("NW-1", local="New World")
        response = self.client.get(self.url, {"local": "New World"})
        self.assertEqual(len(response.context["page_obj"].object_list), 1)

    def test_migration_strips_old_new_world_value(self):
        product = self.product("NW-OLD")
        Product.objects.filter(pk=product.pk).update(local="New World ")
        migration = importlib.import_module("inventory.migrations.0007_new_world_local_value")
        migration.strip_new_world(django_apps, None)
        product.refresh_from_db()
        self.assertEqual(product.local, "New World")

    def test_pagination_keeps_the_l_and_s_filter(self):
        for number in range(12):
            self.product(f"LS-{number}", local="L & S")
        self.product("OTHER-1", local="SBC")
        response = self.client.get(self.url, {"local": "L & S"})
        self.assertContains(response, "local=L+%26+S")
        page_two = self.client.get(self.url, {"local": "L & S", "page": 2})
        self.assertEqual(len(page_two.context["page_obj"].object_list), 2)

    def test_negative_quantity_and_price_are_rejected(self):
        # Quantity is only typed on products still waiting for their physical count.
        legacy = Product(tracks_units=False)
        form = ProductForm(data=self.form_data(quantity=-5, price="-10"), instance=legacy)
        self.assertFalse(form.is_valid())
        self.assertIn("quantity", form.errors)
        self.assertIn("price", form.errors)

    def test_price_is_optional(self):
        form = ProductForm(data=self.form_data(price=""))
        self.assertTrue(form.is_valid(), form.errors)
        product = form.save()
        self.assertIsNone(product.price)
        self.assertIsNone(product.total_value)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Router")

    def test_total_value_ignores_products_without_price(self):
        self.product("P-1", quantity=2, price=Decimal("50.00"))
        self.product("P-2", quantity=3, price=None)
        response = self.client.get(self.url)
        self.assertEqual(response.context["total_value"], Decimal("100.00"))

    def test_create_edit_delete_with_visible_messages(self):
        response = self.client.post(reverse("inventory:product_create"), self.form_data(), follow=True)
        self.assertContains(response, "Router added to Products.")
        product = Product.objects.get(name="Router")
        self.assertTrue(product.tracks_units)
        self.assertIsNone(product.serial)
        response = self.client.post(
            reverse("inventory:product_update", args=[product.pk]),
            self.form_data(name="Router v2", quantity=4), follow=True,
        )
        self.assertContains(response, "Router v2 updated.")
        product.refresh_from_db()
        self.assertEqual(product.name, "Router v2")
        self.assertEqual(product.quantity, 0, "quantity comes from units, not the form")
        response = self.client.post(reverse("inventory:product_delete", args=[product.pk]), follow=True)
        self.assertContains(response, "Product deleted successfully.")
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())

    def test_item_code_is_not_asked_and_old_codes_are_kept(self):
        self.assertNotIn("serial", ProductForm().fields)
        old = self.product("OLD-CODE")
        form = ProductForm(data=self.form_data(name="Modem v2"), instance=old)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().serial, "OLD-CODE")
        for name in ("Keyboard", "Mouse"):
            form = ProductForm(data=self.form_data(name=name))
            self.assertTrue(form.is_valid(), form.errors)
            self.assertIsNone(form.save().serial)

    def test_quantity_field_only_for_products_awaiting_count(self):
        self.assertNotIn("quantity", ProductForm().fields)
        legacy = self.product("OLD-1", tracks_units=False, quantity=20)
        form = ProductForm(instance=legacy)
        self.assertIn("quantity", form.fields)


class StockUnitModelTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name="MERCUSYS MR30G", category="modem")

    def unit(self, **kwargs):
        return StockUnit.objects.create(product=self.product, **kwargs)

    def test_quantity_counts_only_in_stock_units(self):
        self.unit(serial_number="S1")
        self.unit(serial_number="S2")
        self.unit(serial_number="S3", status=StockUnit.Status.RELEASED)
        self.unit(serial_number="S4", status=StockUnit.Status.DEFECTIVE)
        self.product.refresh_quantity()
        self.assertEqual(self.product.quantity, 2)

    def test_products_awaiting_count_keep_their_typed_quantity(self):
        legacy = Product.objects.create(name="Old stock", quantity=20, tracks_units=False)
        StockUnit.objects.create(product=legacy, serial_number="L1")
        legacy.refresh_quantity()
        legacy.refresh_from_db()
        self.assertEqual(legacy.quantity, 20)

    def test_serial_and_mac_are_unique_but_may_be_empty(self):
        self.unit(serial_number=None, mac_address=None)
        self.unit(serial_number=None, mac_address=None)
        self.unit(serial_number="UNIQ", mac_address="AA:BB:CC:DD:EE:FF")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.unit(serial_number="UNIQ")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.unit(mac_address="AA:BB:CC:DD:EE:FF")

    def test_requires_serial_for_modems_and_switches_only(self):
        self.assertTrue(self.product.requires_serial)
        self.assertTrue(Product(category="switch").requires_serial)
        self.assertFalse(Product(category="keyboard").requires_serial)

    def test_product_with_units_cannot_be_deleted_by_cascade(self):
        self.unit(serial_number="KEEP")
        with self.assertRaises(ProtectedError):
            self.product.delete()

    def test_delete_view_refuses_products_with_units(self):
        self.unit(serial_number="KEEP")
        self.client.force_login(_inventory_user("deleter"))
        response = self.client.post(reverse("inventory:product_delete", args=[self.product.pk]), follow=True)
        self.assertContains(response, "cannot be deleted")
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())


class NormalizeMacTests(TestCase):
    def test_workbook_formats(self):
        for raw in ("08:8A:F1:40:90:DA", "08-8a-f1-40-90-da", "088AF14090DA", "088a.f140.90da", " 08 8A F1 40 90 DA "):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_mac(raw), "08:8A:F1:40:90:DA")

    def test_empty_and_invalid(self):
        self.assertIsNone(normalize_mac(""))
        self.assertIsNone(normalize_mac(None))
        for raw in ("08:8A:F1:40:90", "ZZ:8A:F1:40:90:DA", "08:8A:F1:40:90:DA:11"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                normalize_mac(raw)


class ProductDetailTests(TestCase):
    def setUp(self):
        self.user = _inventory_user("units")
        self.client.force_login(self.user)
        self.modem = Product.objects.create(name="MERCUSYS MR30G", category="modem")
        self.in_stock = StockUnit.objects.create(product=self.modem, serial_number="MR-001", mac_address="AA:BB:CC:00:00:01")
        self.released = StockUnit.objects.create(
            product=self.modem, serial_number="MR-002", mac_address="AA:BB:CC:00:00:02",
            status=StockUnit.Status.RELEASED, remarks="Weak Wi-Fi on 5 GHz",
        )
        self.modem.refresh_quantity()
        self.url = reverse("inventory:product_detail", args=[self.modem.pk])

    def rows(self, response):
        return list(response.context["page_obj"].object_list)

    def test_lists_units_with_status_counts_and_remarks(self):
        response = self.client.get(self.url)
        self.assertContains(response, "MR-001")
        self.assertContains(response, "Weak Wi-Fi on 5 GHz")
        counts = {item["value"]: item["count"] for item in response.context["status_counts"]}
        self.assertEqual(counts["in_stock"], 1)
        self.assertEqual(counts["released"], 1)
        self.assertEqual(response.context["total_units"], 2)

    def test_filter_by_status_and_search(self):
        self.assertEqual(self.rows(self.client.get(self.url, {"status": "released"})), [self.released])
        self.assertEqual(self.rows(self.client.get(self.url, {"search": "00:00:01"})), [self.in_stock])
        self.assertEqual(self.rows(self.client.get(self.url, {"search": "5 GHz"})), [self.released])

    def test_stockroom_row_links_to_product_page(self):
        response = self.client.get(reverse("inventory:product_list"))
        self.assertContains(response, self.url)

    def test_viewer_can_read_but_not_edit_units(self):
        viewer = _inventory_user("unit-viewer", ReadGateTests.VIEW_PERMS)
        self.client.force_login(viewer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, reverse("inventory:unit_update", args=[self.in_stock.pk]))
        self.assertEqual(self.client.post(reverse("inventory:unit_update", args=[self.in_stock.pk]), {}).status_code, 403)

    def unit_data(self, **overrides):
        data = {"serial_number": "MR-001", "mac_address": "aa-bb-cc-00-00-01", "gpon": "",
                "status": "in_stock", "date_received": "2026-11-20", "remarks": ""}
        data.update(overrides)
        return data

    def test_edit_unit_status_and_remarks_updates_quantity(self):
        url = reverse("inventory:unit_update", args=[self.in_stock.pk])
        response = self.client.post(url, self.unit_data(status="defective", remarks="No power"), follow=True)
        self.assertContains(response, "Unit updated successfully.")
        self.in_stock.refresh_from_db()
        self.assertEqual(self.in_stock.status, "defective")
        self.assertEqual(self.in_stock.remarks, "No power")
        self.assertEqual(self.in_stock.mac_address, "AA:BB:CC:00:00:01")
        self.assertEqual(self.in_stock.updated_by, self.user)
        self.modem.refresh_from_db()
        self.assertEqual(self.modem.quantity, 0)

    def test_modem_unit_requires_an_identifier_but_not_a_mac(self):
        url = reverse("inventory:unit_update", args=[self.in_stock.pk])
        response = self.client.post(url, self.unit_data(serial_number="", mac_address=""))
        form = response.context["form"]
        self.assertIn("serial_number", form.errors)
        self.assertNotIn("mac_address", form.errors)
        response = self.client.post(url, self.unit_data(serial_number="22:0A:36:01:48:29:1", mac_address=""))
        self.assertEqual(response.status_code, 302)

    def test_mac_and_gpon_fields_only_for_units_that_have_them(self):
        bare = StockUnit.objects.create(product=self.modem, serial_number="22:0B:36:00:84:51:2")
        form = self.client.get(reverse("inventory:unit_update", args=[bare.pk])).context["form"]
        self.assertNotIn("mac_address", form.fields)
        self.assertNotIn("gpon", form.fields)
        self.assertEqual(form.fields["serial_number"].label, "S/N")

    def test_serial_and_mac_duplicates_are_rejected(self):
        url = reverse("inventory:unit_update", args=[self.in_stock.pk])
        response = self.client.post(url, self.unit_data(serial_number="mr-002"))
        self.assertIn("already recorded", str(response.context["form"].errors["serial_number"]))
        response = self.client.post(url, self.unit_data(mac_address="AABBCC000002"))
        self.assertIn("already recorded", str(response.context["form"].errors["mac_address"]))

    def test_invalid_mac_is_rejected(self):
        url = reverse("inventory:unit_update", args=[self.in_stock.pk])
        response = self.client.post(url, self.unit_data(mac_address="not-a-mac"))
        self.assertIn("mac_address", response.context["form"].errors)

    def test_other_categories_do_not_need_serial(self):
        keyboard = Product.objects.create(name="USB keyboard", category="keyboard")
        unit = StockUnit.objects.create(product=keyboard)
        response = self.client.post(
            reverse("inventory:unit_update", args=[unit.pk]),
            self.unit_data(serial_number="", mac_address="", remarks="Missing key"),
        )
        self.assertRedirects(response, reverse("inventory:product_detail", args=[keyboard.pk]))

    def test_finish_count_switches_quantity_to_units(self):
        legacy = Product.objects.create(name="Old stock", quantity=20, tracks_units=False)
        StockUnit.objects.create(product=legacy, serial_number="OLD-1")
        StockUnit.objects.create(product=legacy, serial_number="OLD-2")
        page = self.client.get(reverse("inventory:product_detail", args=[legacy.pk]))
        self.assertContains(page, "Physical count pending")
        response = self.client.post(reverse("inventory:product_finish_count", args=[legacy.pk]), follow=True)
        self.assertContains(response, "Quantity is now 2 In Stock units (was 20)")
        legacy.refresh_from_db()
        self.assertTrue(legacy.tracks_units)
        self.assertEqual(legacy.quantity, 2)

    def test_finish_count_needs_post_and_change_permission(self):
        legacy = Product.objects.create(name="Old stock", quantity=20, tracks_units=False)
        url = reverse("inventory:product_finish_count", args=[legacy.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.force_login(_inventory_user("count-viewer", ReadGateTests.VIEW_PERMS))
        self.assertEqual(self.client.post(url).status_code, 403)
        legacy.refresh_from_db()
        self.assertFalse(legacy.tracks_units)


class ParseUnitLinesTests(TestCase):
    def setUp(self):
        self.modem = Product.objects.create(name="Mercusys 50G", category="modem")
        self.keyboard = Product.objects.create(name="USB keyboard", category="keyboard")

    def test_one_identifier_per_line_kept_as_typed(self):
        text = (
            "Serial\n"
            "22:0A:36:01:48:29:1\n"
            "  22:0A:36:03:91:74:5  \n"
            "\n"
            "ZTEGC8F21A07\n"
            "aa-bb-cc-dd-ee-01\n"
        )
        rows, errors = parse_unit_lines(text, self.modem)
        self.assertEqual(errors, [])
        self.assertEqual(
            [r["serial_number"] for r in rows],
            ["22:0A:36:01:48:29:1", "22:0A:36:03:91:74:5", "ZTEGC8F21A07", "aa-bb-cc-dd-ee-01"],
        )
        self.assertTrue(all(r["mac_address"] is None and r["gpon"] == "" for r in rows))

    def test_every_problem_is_listed_with_its_line(self):
        StockUnit.objects.create(product=self.keyboard, serial_number="TAKEN-1", mac_address="AA:BB:CC:DD:EE:99")
        text = "\n".join([
            "SN-1",                       # 1: fine
            "sn-1",                       # 2: repeats line 1 (case-insensitive)
            "SN-3, AA:BB:CC:DD:EE:03",    # 3: two values on one line
            "taken-1",                    # 4: already recorded as a serial
            "aabbccddee99",               # 5: already recorded as a MAC
            "SN-6",                       # 6: fine
        ])
        rows, errors = parse_unit_lines(text, self.modem)
        joined = "\n".join(errors)
        for expected in (
            "Line 2: sn-1 repeats line 1",
            "Line 3: enter one S/N per line",
            "Line 4: TAKEN-1 is already recorded on USB keyboard",
            "Line 5: AA:BB:CC:DD:EE:99 is already recorded on USB keyboard",
        ):
            self.assertIn(expected, joined)
        self.assertNotIn("Line 1:", joined)
        self.assertNotIn("Line 6", joined)


class IdentifierKindTests(TestCase):
    """Mercusys units are known by MAC, VSOL by PON S/N, other products by S/N."""

    def setUp(self):
        self.mercusys = Product.objects.create(name="Mercusys MR30G", category="modem", identifier_kind="mac")
        self.vsol = Product.objects.create(name="VSOL V2802GWT", category="modem", identifier_kind="pon")

    def test_mac_products_store_and_check_macs(self):
        rows, errors = parse_unit_lines("08-8a-f1-ba-96-13\n088af1ba9614\nNOT-A-MAC", self.mercusys)
        self.assertEqual([(r["serial_number"], r["mac_address"]) for r in rows],
                         [(None, "08:8A:F1:BA:96:13"), (None, "08:8A:F1:BA:96:14")])
        self.assertEqual(len(errors), 1)
        self.assertIn("Line 3: NOT-A-MAC is not a MAC address", errors[0])

    def test_pon_products_store_pon_serials_in_capitals(self):
        rows, errors = parse_unit_lines("gpon003afadd\nGPON003AFADE", self.vsol)
        self.assertEqual(errors, [])
        self.assertEqual([r["serial_number"] for r in rows], ["GPON003AFADD", "GPON003AFADE"])

    def test_unit_identifier_and_pages_follow_the_product(self):
        user = _inventory_user("kinds")
        self.client.force_login(user)
        mac_unit = StockUnit.objects.create(product=self.mercusys, serial_number="OLD-SN-1", mac_address="08:8A:F1:BA:96:13")
        pon_unit = StockUnit.objects.create(product=self.vsol, serial_number="GPON003AFADD")
        self.assertEqual(mac_unit.identifier, "08:8A:F1:BA:96:13")
        self.assertEqual(pon_unit.identifier, "GPON003AFADD")
        page = self.client.get(reverse("inventory:product_detail", args=[self.mercusys.pk]))
        self.assertContains(page, "<th scope=\"col\">MAC address</th>", html=False)
        self.assertContains(page, "08:8A:F1:BA:96:13")
        form = self.client.get(reverse("inventory:unit_update", args=[mac_unit.pk])).context["form"]
        self.assertEqual(form.main_field, "mac_address")
        self.assertEqual(form.fields["mac_address"].label, "MAC address")
        self.assertIn("serial_number", form.fields)  # older record keeps its S/N visible
        bulk = self.client.get(reverse("inventory:stock_add"), {"product": self.vsol.pk})
        self.assertContains(bulk, "PON S/N, one per line")

    def test_migration_sets_known_brands(self):
        migration = importlib.import_module("inventory.migrations.0014_product_identifier_kind")
        Product.objects.filter(pk__in=[self.mercusys.pk, self.vsol.pk]).update(identifier_kind="serial")
        other = Product.objects.create(name="TP-Link switch", category="switch")
        migration.set_known_brands(django_apps, None)
        kinds = dict(Product.objects.values_list("name", "identifier_kind"))
        self.assertEqual(kinds["Mercusys MR30G"], "mac")
        self.assertEqual(kinds["VSOL V2802GWT"], "pon")
        self.assertEqual(kinds[other.name], "serial")


class AddStockTests(TestCase):
    """Add stock: choose a product from Products, paste its units; recorded as one delivery."""

    def setUp(self):
        self.user = _inventory_user("bulk", first_name="Carl")
        self.client.force_login(self.user)
        self.modem = Product.objects.create(name="GPON Vsol WiFi 6", category="modem")
        self.url = reverse("inventory:stock_add")

    def box(self, size=10, start=1):
        return "\n".join(f"22:0A:36:01:48:{n:02d}:1" for n in range(start, start + size))

    def data(self, product=None, **units):
        values = {"product": (product or self.modem).pk, "units-lines": "", "units-count": "",
                  "units-date_received": "2026-11-24", "units-remarks": ""}
        values.update({f"units-{key}": value for key, value in units.items()})
        return values

    def test_box_of_ten_in_one_click_is_one_delivery_stocked_by_the_user(self):
        response = self.client.post(self.url, self.data(lines=self.box(), remarks="Box 1"), follow=True)
        self.assertContains(response, "10 units of GPON Vsol WiFi 6 stocked.")
        units = StockUnit.objects.filter(product=self.modem)
        self.assertEqual(units.count(), 10)
        self.assertTrue(all(u.status == "in_stock" and u.remarks == "Box 1" and u.created_by == self.user for u in units))
        self.assertEqual(units.first().date_received, date(2026, 11, 24))
        self.modem.refresh_from_db()
        self.assertEqual(self.modem.quantity, 10)
        delivery = StockDelivery.objects.get()
        self.assertEqual((delivery.product, delivery.unit_count, delivery.created_by), (self.modem, 10, self.user))
        self.assertEqual(set(units.values_list("delivery", flat=True)), {delivery.pk})
        self.assertContains(response, "Stock deliveries")
        self.assertContains(response, "Carl")

    def test_attachment_and_picture_are_saved(self):
        receipt = SimpleUploadedFile("dr-1001.pdf", b"%PDF-1.4 receipt", content_type="application/pdf")
        picture = SimpleUploadedFile("modem.png", _png_bytes(), content_type="image/png")
        data = self.data(lines=self.box(2))
        data.update({"attachment": receipt, "thumbnail": picture})
        self.client.post(self.url, data)
        delivery = StockDelivery.objects.get()
        self.assertTrue(delivery.attachment.name.endswith(".pdf"))
        self.modem.refresh_from_db()
        self.assertTrue(self.modem.thumbnail.name)

    def test_product_comes_from_the_products_list(self):
        page = self.client.get(self.url, {"product": self.modem.pk})
        self.assertContains(page, f'<option value="{self.modem.pk}" data-kind="serial"', html=False)
        self.assertContains(page, "selected>GPON Vsol WiFi 6</option>", html=False)
        response = self.client.post(self.url, {"units-lines": self.box(1), "units-date_received": "2026-11-24"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("product", response.context["stock_form"].errors)
        self.assertFalse(StockUnit.objects.exists())

    def test_nothing_is_saved_when_one_line_is_wrong(self):
        text = self.box(9) + "\nVS-BAD, AA:BB:CC:DD:EE:FF"
        response = self.client.post(self.url, self.data(lines=text))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Line 10: enter one S/N per line")
        self.assertFalse(StockUnit.objects.exists())
        self.assertFalse(StockDelivery.objects.exists())

    def test_empty_date_received_means_today(self):
        self.client.post(self.url, self.data(lines=self.box(1), date_received=""))
        self.assertEqual(StockUnit.objects.get().date_received, timezone.localdate())

    def test_empty_submission_asks_for_units(self):
        response = self.client.post(self.url, self.data())
        self.assertContains(response, "Enter at least one unit.")

    def test_modems_reject_a_typed_count(self):
        response = self.client.post(self.url, self.data(count="3"))
        self.assertContains(response, "needs its S/N")
        self.assertFalse(StockUnit.objects.exists())

    def test_count_creates_units_without_serials_for_other_items(self):
        keyboard = Product.objects.create(name="USB keyboard", category="keyboard")
        self.client.post(self.url, self.data(product=keyboard, count="5"))
        self.assertEqual(keyboard.units.count(), 5)
        keyboard.refresh_from_db()
        self.assertEqual(keyboard.quantity, 5)

    def test_products_awaiting_count_keep_typed_quantity(self):
        legacy = Product.objects.create(name="Old stock", category="modem", quantity=20, tracks_units=False)
        self.client.post(self.url, self.data(product=legacy, lines=self.box(3)))
        legacy.refresh_from_db()
        self.assertEqual(legacy.units.count(), 3)
        self.assertEqual(legacy.quantity, 20)

    def test_old_add_units_link_opens_add_stock_for_that_product(self):
        response = self.client.get(reverse("inventory:unit_bulk_add", args=[self.modem.pk]))
        self.assertRedirects(response, f"{self.url}?product={self.modem.pk}", fetch_redirect_response=False)

    def test_viewer_cannot_add_stock(self):
        self.client.force_login(_inventory_user("bulk-viewer", ReadGateTests.VIEW_PERMS))
        self.assertEqual(self.client.post(self.url, self.data(lines=self.box(1))).status_code, 403)
        self.assertFalse(StockUnit.objects.exists())


class ProductCatalogTests(TestCase):
    """Products: the list of items; who added each; no duplicate names."""

    def setUp(self):
        self.user = _inventory_user("catalog", first_name="Carl")
        self.client.force_login(self.user)
        self.url = reverse("inventory:product_create")

    def data(self, **overrides):
        values = {"name": "VSOL Wifi 6", "category": "modem", "identifier_kind": "pon", "local": "WeaveTech",
                  "price": "", "description": ""}
        values.update(overrides)
        return values

    def test_add_product_records_who_added_it(self):
        response = self.client.post(self.url, self.data(), follow=True)
        self.assertRedirects(response, reverse("inventory:product_catalog"))
        self.assertContains(response, "VSOL Wifi 6 added to Products.")
        product = Product.objects.get()
        self.assertEqual((product.created_by, product.identifier_kind, product.quantity), (self.user, "pon", 0))
        self.assertContains(response, "Carl")

    def test_save_and_add_stock_opens_add_stock_for_the_new_product(self):
        response = self.client.post(self.url, self.data(add_stock="1"))
        product = Product.objects.get()
        self.assertRedirects(response, f"{reverse('inventory:stock_add')}?product={product.pk}", fetch_redirect_response=False)

    def test_same_name_is_refused(self):
        Product.objects.create(name="VSOL Wifi 6", category="modem")
        response = self.client.post(self.url, self.data(name="  vsol   wifi 6 "))
        self.assertContains(response, "VSOL Wifi 6 is already in the Products list")
        self.assertEqual(Product.objects.count(), 1)

    def test_picture_must_be_an_image(self):
        bad = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
        response = self.client.post(self.url, {**self.data(), "thumbnail": bad})
        self.assertIn("thumbnail", response.context["form"].errors)
        good = SimpleUploadedFile("modem.png", _png_bytes(), content_type="image/png")
        self.client.post(self.url, {**self.data(), "thumbnail": good})
        self.assertTrue(Product.objects.get().thumbnail.name)

    def test_products_page_lists_and_links(self):
        Product.objects.create(name="Mercusys MR30G", category="modem", identifier_kind="mac", created_by=self.user)
        page = self.client.get(reverse("inventory:product_catalog"))
        self.assertContains(page, "Mercusys MR30G")
        self.assertContains(page, "MAC address")
        self.assertContains(page, "Add stock")
        self.assertContains(page, 'href="/inventory/products/"', html=False)


class DuplicateProductMergeTests(TestCase):
    def test_migration_merges_same_name_products_and_keeps_each_delivery(self):
        migration = importlib.import_module("inventory.migrations.0016_merge_duplicate_products")
        first = Product.objects.create(name="Mercusys 30G AC 1200", category="modem", date=date(2026, 11, 3))
        second = Product.objects.create(name="mercusys 30g  ac 1200 ", category="modem", date=date(2026, 11, 10),
                                        price=Decimal("1850.00"))
        other = Product.objects.create(name="Mercusys 50G", category="modem")
        for product, count in ((first, 2), (second, 3), (other, 1)):
            for n in range(count):
                StockUnit.objects.create(product=product, mac_address=f"08:8A:F1:{product.pk:02X}:00:{n:02X}")
        release = _release(legacy_product=second)
        migration.forwards(django_apps, None)
        self.assertEqual(Product.objects.count(), 2)
        merged = Product.objects.get(pk=first.pk)
        self.assertEqual((merged.units.count(), merged.quantity, merged.price), (5, 5, Decimal("1850.00")))
        self.assertEqual(sorted(merged.deliveries.values_list("unit_count", flat=True)), [2, 3])
        self.assertEqual(sorted(str(d) for d in merged.deliveries.values_list("date_received", flat=True)),
                         ["2026-11-03", "2026-11-10"])
        release.refresh_from_db()
        self.assertEqual(release.legacy_product_id, first.pk)


class ReleaseUnitTests(TestCase):
    """Releasing, returning and taking back units through the release form."""

    def setUp(self):
        self.user = _inventory_user("releaser")
        self.client.force_login(self.user)
        self.vsol = Product.objects.create(name="GPON Vsol WiFi 6", category="modem")
        self.u1 = StockUnit.objects.create(product=self.vsol, serial_number="VS-001", mac_address="4C:D7:C8:00:00:01", gpon="GPON0001",
                                           date_received=date(2026, 11, 20))
        self.u2 = StockUnit.objects.create(product=self.vsol, serial_number="VS-002", mac_address="4C:D7:C8:00:00:02")
        self.vsol.refresh_quantity()
        self.url = reverse("inventory:release_create")

    def data(self, **overrides):
        values = {
            "release_date": "2026-11-25", "activity": "installation", "product": self.vsol.pk,
            "unit_lookup": "VS-001", "remarks": "Unit 3B, Tower A", "status": "",
            "technical_in_charge": "Tech A", "endorsed_to": "",
            "pulled_serial": "", "pulled_mac": "", "pulled_product": "", "pulled_new_product": "",
            "pulled_new_category": "modem",
        }
        values.update(overrides)
        return values

    def refresh(self, *objects):
        for obj in objects:
            obj.refresh_from_db()

    def test_release_marks_unit_released_and_copies_its_details(self):
        response = self.client.post(self.url, self.data(), follow=True)
        self.assertContains(response, "Unit VS-001 is now RELEASED")
        release = EquipmentRelease.objects.get()
        self.refresh(self.u1, self.vsol)
        self.assertEqual(release.unit, self.u1)
        self.assertEqual((release.equipment, release.serial_number, release.mac_address, release.gpon),
                         ("GPON Vsol WiFi 6", "VS-001", "4C:D7:C8:00:00:01", "GPON0001"))
        self.assertEqual(self.u1.status, StockUnit.Status.RELEASED)
        self.assertEqual(self.vsol.quantity, 1)

    def test_unit_can_be_found_by_mac_in_any_format(self):
        self.client.post(self.url, self.data(unit_lookup="4cd7c8000002"))
        self.assertEqual(EquipmentRelease.objects.get().unit, self.u2)

    def test_unit_must_be_in_stock_and_of_the_chosen_product(self):
        self.u1.status = StockUnit.Status.RELEASED
        self.u1.save()
        response = self.client.post(self.url, self.data())
        self.assertIn("is RELEASED, not in stock", str(response.context["form"].errors["unit_lookup"]))
        other = Product.objects.create(name="MERCUSYS MR30G", category="modem")
        StockUnit.objects.create(product=other, serial_number="MR-9", mac_address="AA:BB:CC:00:00:99")
        response = self.client.post(self.url, self.data(unit_lookup="MR-9"))
        self.assertIn("No GPON Vsol WiFi 6 unit", str(response.context["form"].errors["unit_lookup"]))
        response = self.client.post(self.url, self.data(unit_lookup=""))
        self.assertIn("Pick the unit that goes out", str(response.context["form"].errors["unit_lookup"]))
        self.assertFalse(EquipmentRelease.objects.exists())

    def test_items_without_serials_take_the_oldest_unit_in_stock(self):
        cable = Product.objects.create(name="LAN cable 5m", category="other")
        first = StockUnit.objects.create(product=cable, date_received=date(2026, 11, 1))
        StockUnit.objects.create(product=cable, date_received=date(2026, 11, 20))
        self.client.post(self.url, self.data(product=cable.pk, unit_lookup="", activity="extra_router"))
        self.assertEqual(EquipmentRelease.objects.get().unit, first)
        empty = Product.objects.create(name="USB keyboard", category="keyboard")
        response = self.client.post(self.url, self.data(product=empty.pk, unit_lookup=""))
        self.assertIn("No USB keyboard units are in stock", str(response.context["form"].errors["product"]))

    def test_changing_the_unit_puts_the_previous_one_back(self):
        self.client.post(self.url, self.data())
        release = EquipmentRelease.objects.get()
        self.client.post(reverse("inventory:release_update", args=[release.pk]), self.data(unit_lookup="VS-002"))
        self.refresh(self.u1, self.u2, release, self.vsol)
        self.assertEqual(release.unit, self.u2)
        self.assertEqual(self.u1.status, StockUnit.Status.IN_STOCK)
        self.assertEqual(self.u2.status, StockUnit.Status.RELEASED)
        self.assertEqual(self.vsol.quantity, 1)

    def test_editing_status_keeps_the_same_unit(self):
        self.client.post(self.url, self.data())
        release = EquipmentRelease.objects.get()
        edit = self.client.get(reverse("inventory:release_update", args=[release.pk]))
        self.assertEqual(edit.context["form"].initial["unit_lookup"], "VS-001")
        self.client.post(reverse("inventory:release_update", args=[release.pk]), self.data(status="installed"))
        self.refresh(self.u1, release)
        self.assertEqual(release.status, "installed")
        self.assertEqual(self.u1.status, StockUnit.Status.RELEASED)

    def test_status_returned_brings_the_unit_back_in_stock(self):
        self.client.post(self.url, self.data())
        release = EquipmentRelease.objects.get()
        self.client.post(reverse("inventory:release_update", args=[release.pk]), self.data(status="returned"))
        self.refresh(self.u1, release, self.vsol)
        self.assertEqual(self.u1.status, StockUnit.Status.IN_STOCK)
        self.assertEqual(release.returned_on, timezone.localdate())
        self.assertEqual(self.vsol.quantity, 2)

    def test_record_return_for_checking_with_note(self):
        self.client.post(self.url, self.data())
        release = EquipmentRelease.objects.get()
        url = reverse("inventory:release_return", args=[release.pk])
        self.assertContains(self.client.get(url), "Record return")
        response = self.client.post(url, {"return_to": "for_checking", "returned_on": "2026-11-26", "note": "Box opened"}, follow=True)
        self.assertContains(response, "Unit VS-001 is now FOR CHECKING")
        self.refresh(self.u1, release, self.vsol)
        self.assertEqual(release.status, "returned")
        self.assertEqual(release.returned_on, date(2026, 11, 26))
        self.assertEqual(self.u1.status, StockUnit.Status.FOR_CHECKING)
        self.assertIn("Returned: Box opened", self.u1.remarks)
        self.assertEqual(self.vsol.quantity, 1)

    def test_record_return_without_unit_only_changes_the_release(self):
        release = _release(serial_number="TYPED-1")
        self.client.post(reverse("inventory:release_return", args=[release.pk]),
                         {"return_to": "in_stock", "returned_on": "2026-11-26", "note": ""})
        release.refresh_from_db()
        self.assertEqual(release.status, "returned")

    def test_record_return_needs_change_permissions(self):
        self.client.post(self.url, self.data())
        release = EquipmentRelease.objects.get()
        self.client.force_login(_inventory_user("return-viewer", ReadGateTests.VIEW_PERMS))
        url = reverse("inventory:release_return", args=[release.pk])
        self.assertEqual(self.client.post(url, {"return_to": "in_stock", "returned_on": "2026-11-26"}).status_code, 403)
        self.client.force_login(_inventory_user(
            "release-only", ReadGateTests.VIEW_PERMS + ["change_equipmentrelease"]))
        self.assertEqual(self.client.post(url, {"return_to": "in_stock", "returned_on": "2026-11-26"}).status_code, 403)

    def test_pull_out_marks_a_known_unit_pulled_out(self):
        self.client.post(self.url, self.data())
        response = self.client.post(self.url, self.data(
            activity="pull_out", product="", unit_lookup="", pulled_serial="vs-001", remarks="Disconnection"), follow=True)
        self.assertContains(response, "Customer unit VS-001 recorded as Pulled Out")
        pull_out = EquipmentRelease.objects.get(activity="pull_out")
        self.refresh(self.u1)
        self.assertEqual(pull_out.pulled_unit, self.u1)
        self.assertEqual(pull_out.equipment, "GPON Vsol WiFi 6")
        self.assertEqual(self.u1.status, StockUnit.Status.PULLED_OUT)
        self.assertIn("Pulled out", self.u1.remarks)

    def test_change_modem_releases_new_unit_and_registers_unknown_old_unit(self):
        self.client.post(self.url, self.data(
            activity="troubleshoot_change_modem", pulled_serial="OLD-123",
            pulled_new_product="Old modems (pulled out)"))
        release = EquipmentRelease.objects.get()
        old_product = Product.objects.get(name="Old modems (pulled out)")
        old_unit = release.pulled_unit
        self.assertEqual(old_unit.product, old_product)
        self.assertEqual((old_unit.serial_number, old_unit.mac_address, old_unit.status),
                         ("OLD-123", None, StockUnit.Status.PULLED_OUT))
        self.assertEqual(release.unit, self.u1)
        self.assertTrue(old_product.tracks_units)
        self.assertEqual(old_product.quantity, 0)

    def test_unknown_customer_unit_needs_a_product(self):
        response = self.client.post(self.url, self.data(activity="replacement", pulled_serial="OLD-9"))
        self.assertIn("choose its product", str(response.context["form"].errors["pulled_product"]))
        response = self.client.post(self.url, self.data(activity="replacement", pulled_product=self.vsol.pk))
        self.assertIn("Enter the S/N, PON S/N or MAC", str(response.context["form"].errors["pulled_serial"]))
        response = self.client.post(self.url, self.data(activity="pull_out", product="", unit_lookup=""))
        self.assertIn("Enter the pull out modem", str(response.context["form"].errors["pulled_serial"]))
        response = self.client.post(self.url, self.data(pulled_serial="VS-001"))
        self.assertIn("cannot be the unit that goes out", str(response.context["form"].errors["pulled_serial"]))
        self.assertFalse(EquipmentRelease.objects.exists())

    def test_unit_released_by_someone_else_meanwhile_is_refused(self):
        form = EquipmentReleaseForm(data=self.data())
        self.assertTrue(form.is_valid(), form.errors)
        StockUnit.objects.filter(pk=self.u1.pk).update(status=StockUnit.Status.RELEASED)
        with self.assertRaises(UnitUnavailable):
            save_release(form, self.user)
        self.assertFalse(EquipmentRelease.objects.exists())

    def test_count_pending_product_links_a_typed_serial_that_matches_a_unit(self):
        legacy = Product.objects.create(name="Old stock", category="modem", quantity=20, tracks_units=False)
        unit = StockUnit.objects.create(product=legacy, serial_number="OLD-1", mac_address="AA:AA:AA:00:00:01")
        self.client.post(self.url, self.data(product=legacy.pk, unit_lookup="", serial_number="old-1", mac_address=""))
        release = EquipmentRelease.objects.get()
        unit.refresh_from_db()
        legacy.refresh_from_db()
        self.assertEqual(release.unit, unit)
        self.assertEqual(unit.status, StockUnit.Status.RELEASED)
        self.assertEqual(legacy.quantity, 20)

    def test_unit_search_returns_in_stock_units_of_the_product(self):
        self.u2.status = StockUnit.Status.RELEASED
        self.u2.save()
        url = reverse("inventory:unit_search")
        data = self.client.get(url, {"product": self.vsol.pk, "q": "VS"}).json()
        self.assertEqual([r["value"] for r in data["results"]], ["VS-001"])
        self.assertEqual(self.client.get(url, {"product": self.vsol.pk, "q": "c8:00:00:01"}).json()["results"][0]["value"], "VS-001")
        self.assertEqual(self.client.get(url, {"product": "x"}).json()["results"], [])

    def test_unit_history_and_release_list(self):
        self.client.post(self.url, self.data())
        release = EquipmentRelease.objects.get()
        self.client.post(reverse("inventory:release_return", args=[release.pk]),
                         {"return_to": "in_stock", "returned_on": "2026-11-26"})
        history = self.client.get(reverse("inventory:unit_detail", args=[self.u1.pk]))
        titles = [event["title"] for event in history.context["events"]]
        self.assertEqual(titles, ["Returned to the stockroom", "Released · INSTALLATION", "Received into stock"])
        self.client.post(self.url, self.data(unit_lookup="VS-002", activity="troubleshoot_change_modem",
                                             pulled_serial="OLD-7", pulled_product=self.vsol.pk))
        listing = self.client.get(reverse("inventory:release_list"))
        self.assertContains(listing, "Pulled out")
        self.assertContains(listing, reverse("inventory:release_return", args=[EquipmentRelease.objects.latest("pk").pk]))


class ReleaseListQuickStatusTests(TestCase):
    def setUp(self):
        self.client.force_login(_inventory_user("quick"))
        self.release = _release(status="")
        self.url = reverse("inventory:release_set_status", args=[self.release.pk])

    def test_status_is_set_from_the_list_and_returns_to_the_same_page(self):
        back = reverse("inventory:release_list") + "?status=blank"
        response = self.client.post(self.url, {"status": "installed", "next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.release.refresh_from_db()
        self.assertEqual(self.release.status, "installed")

    def test_returned_and_unknown_statuses_are_refused(self):
        self.client.post(self.url, {"status": "returned"})
        self.release.refresh_from_db()
        self.assertEqual(self.release.status, "")
        self.release.status = "returned"
        self.release.save()
        self.client.post(self.url, {"status": "installed"})
        self.release.refresh_from_db()
        self.assertEqual(self.release.status, "returned")

    def test_outside_links_are_not_followed_and_get_is_ignored(self):
        response = self.client.post(self.url, {"status": "pending", "next": "https://example.com/"})
        self.assertRedirects(response, reverse("inventory:release_list"), fetch_redirect_response=False)
        self.assertRedirects(self.client.get(self.url), reverse("inventory:release_list"), fetch_redirect_response=False)

    def test_view_only_users_cannot_set_status_and_see_no_dropdown(self):
        self.client.force_login(_inventory_user("viewer", ["view_product", "view_stockunit", "view_equipmentrelease", "view_collectionrecord"]))
        self.assertEqual(self.client.post(self.url, {"status": "installed"}).status_code, 403)
        listing = self.client.get(reverse("inventory:release_list"), {"range": "all"})
        self.assertNotContains(listing, "data-quick-status")

    def test_release_form_suggests_names_used_before(self):
        _release(technical_in_charge="Kian", endorsed_to="Denver")
        form = self.client.get(reverse("inventory:release_create")).content.decode()
        self.assertIn('<datalist id="release-people">', form)
        self.assertIn('<option value="Denver">', form)

    def test_new_release_is_released_by_the_logged_in_user(self):
        user = _inventory_user("carl-rel", first_name="Carl", last_name="Admin")
        self.client.force_login(user)
        page = self.client.get(reverse("inventory:release_create"))
        self.assertNotIn("technical_in_charge", page.context["form"].fields)
        self.assertContains(page, "Released by Carl Admin")
        product = Product.objects.create(name="Keyboard", category="keyboard", tracks_units=False, quantity=3)
        self.client.post(reverse("inventory:release_create"), {
            "release_date": "2026-11-26", "activity": "installation", "product": product.pk,
            "serial_number": "", "remarks": "Office 2F", "endorsed_to": "Denver", "status": "",
            "technical_in_charge": "Someone else",
        })
        release = EquipmentRelease.objects.latest("pk")
        self.assertEqual((release.technical_in_charge, release.created_by), ("Carl Admin", user))
        listing = self.client.get(reverse("inventory:release_list"), {"range": "all"})
        self.assertContains(listing, "Thursday, Nov 26, 2026")
        self.assertContains(listing, "Released by")


def _workbook(path, rows_by_sheet):
    """A small workbook shaped like the team's monthly sheets (header on row 6)."""
    from openpyxl import Workbook

    book = Workbook()
    book.remove(book.active)
    header = ["DATE", "ACTIVITY", None, "EQUIPMENT", None, "GPON", "SERIAL #", "MAC ADDRESS", None, "REMARKS",
              None, "STATUS", None, "TECHNICAL IN CHARGE", None, "ENDORSED TO:", None, None,
              "DATE", "CASH AMOUNT", None, "ONLINE PAYMENT", None, "PREP BY F.E ", "APPROVER",
              "DATE RECEIVED", "DATE REMITTED", "STATUS"]
    for sheet, rows in rows_by_sheet.items():
        ws = book.create_sheet(sheet)
        for _ in range(5):
            ws.append(["MONTH DAILY REQUEST INVENTORY REPORT"])
        ws.append(header)
        for row in rows:
            ws.append(row)
    book.save(path)


class WorkbookImportTests(TestCase):
    def setUp(self):
        import tempfile
        from datetime import datetime as dt

        self.user = _inventory_user("importer", first_name="Carl")
        self.vsol = Product.objects.create(name="VSOL Wifi 6", category="modem", identifier_kind="pon")
        self.tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        blank = [None] * 18
        rows = [
            [dt(2026, 11, 4), "INSTALLATION", None, "4GE + 2WIFI + USB + CATV (WIFI 6)", None, "GPON003CA66F", "-", None,
             None, "7F-08 Megatower 4 ", None, "INSTALLED", None, "JONES", None, "REYNIEL", None, None,
             dt(2026, 11, 1), "-", None, "-", None, "Prepared by . . .", "Approver . . .", "-", "-", "NO COLLECTION"],
            [None, "TROUBLESHOOT (CHANGE MODEM)", None, "MERCUSYS MR30G", None, "-", "-", "088AF1BA9613",
             None, "E203 LAUREL 1", None, "What's the Status...", None, "Who's In charge", None, "Endorsed to . . .", None, None,
             dt(2026, 11, 2), 11500, None, "-", None, "ANDREW", "HEROD", dt(2026, 11, 2), None, None],
            [dt(2026, 11, 5), "SPARE EQUIPMENT", None, "SWITCH RUIJIE", None, "-", "G1QH123", None,
             None, "Office", None, "NOT USED / FOR RETURN", None, "CARL", None, "TECHNICAL TEAM", None, None,
             dt(2026, 11, 3), 300, None, 200, None, "BALDWIN", "HEROD", dt(2026, 11, 3), dt(2026, 11, 4), None],
            ["Choose activity...", "Choose activity...", None, "What equipment ..."] + blank[4:]
            + [dt(2026, 11, 30), None, None, None, None, "Prepared by . . .", "Approver . . .", None, None, "Status . . ."],
        ]
        _workbook(self.tmp.name, {"NOV": rows})

    def tearDown(self):
        import os

        os.unlink(self.tmp.name)

    def test_import_maps_rows_and_is_history_only(self):
        from .workbook_import import import_workbook

        report = import_workbook(self.tmp.name, user=self.user, name_map={"MERCUSYS MR30G": "Mercusys MR30G"})
        self.assertEqual((report.releases["NOV"], report.collections["NOV"]), (3, 3))
        vsol, mercusys, switch = EquipmentRelease.objects.order_by("import_ref")
        self.assertEqual((vsol.equipment, vsol.serial_number, vsol.status, vsol.technical_in_charge, vsol.endorsed_to),
                         ("VSOL Wifi 6", "GPON003CA66F", "installed", "JONES", "REYNIEL"))
        self.assertEqual(vsol.remarks, "7F-08 Megatower 4")
        # The date carries down from the row above; placeholders become empty.
        self.assertEqual((mercusys.release_date, mercusys.mac_address, mercusys.status, mercusys.technical_in_charge),
                         (date(2026, 11, 4), "08:8A:F1:BA:96:13", "", ""))
        self.assertEqual((switch.activity, switch.status), ("spare_equipment", "not_used"))
        self.assertIn("SWITCH RUIJIE", report.products_created)
        self.assertEqual(Product.objects.get(name="SWITCH RUIJIE").category, "switch")
        self.assertFalse(StockUnit.objects.exists())

        no_collection, waiting, remitted = CollectionRecord.objects.order_by("collection_date")
        self.assertEqual((no_collection.status, no_collection.cash_amount, no_collection.prepared_by),
                         ("no_collection", Decimal("0.00"), ""))
        self.assertEqual((waiting.status, waiting.cash_amount), ("not_yet_remitted", Decimal("11500.00")))
        self.assertEqual((remitted.status, remitted.online_payment), ("remitted", Decimal("200.00")))

    def test_second_run_and_dry_run_save_nothing_new(self):
        from .workbook_import import import_workbook

        dry = import_workbook(self.tmp.name, user=self.user, dry_run=True)
        self.assertEqual(dry.releases["NOV"], 3)
        self.assertFalse(EquipmentRelease.objects.exists())
        self.assertFalse(Product.objects.filter(name="SWITCH RUIJIE").exists())
        import_workbook(self.tmp.name, user=self.user)
        again = import_workbook(self.tmp.name, user=self.user)
        self.assertEqual((again.releases["NOV"], again.collections["NOV"], again.skipped_existing), (0, 0, 6))
        self.assertEqual(EquipmentRelease.objects.count(), 3)

    def test_early_month_layout_and_merged_status(self):
        """Jan-Jun sheets: collections start higher, STATUS sits further left, merged cells span days."""
        from datetime import datetime as dt

        from openpyxl import Workbook

        from .workbook_import import import_workbook

        book = Workbook()
        ws = book.active
        ws.title = "JAN"
        ws.append(["JANUARY REPORT"])
        row2 = [None] * 18 + ["DATE", "CASH AMOUNT", None, "ONLINE PAYMENT", None, "PREP BY F.E", "APPROVER",
                              "DATE REMITTED", "STATUS"]
        ws.append(row2)
        days = [
            (dt(2026, 1, 1), "-", "-", "-", "JOHN", "-", "NO COLLECTION"),
            (dt(2026, 1, 2), 3000, "-", "REN", "TIRSO", dt(2026, 1, 3), "REMITTED"),
            (dt(2026, 1, 3), 300, "-", "KIAN", "TIRSO", None, None),  # merged with the row above
            (dt(2026, 1, 4), 500, 200, "MARK", "KYLE", "FRONTDESK", "Status . . ."),
        ]
        for day in days:
            ws.append([None] * 18 + [day[0], day[1], None, day[2], None, day[3], day[4], day[5], day[6]])
        ws.merge_cells("Z4:Z5")
        ws.merge_cells("AA4:AA5")
        for _ in range(2):
            ws.append([])
        ws.append(["DATE", "ACTIVITY", None, "EQUIPMENT"])  # release header lower down (row 9)
        book.save(self.tmp.name)

        import_workbook(self.tmp.name, user=self.user)
        records = {r.collection_date.day: r for r in CollectionRecord.objects.all()}
        self.assertEqual(sorted(records), [1, 2, 3, 4])
        self.assertEqual(records[1].status, "no_collection")
        self.assertEqual((records[2].status, records[2].date_remitted), ("remitted", date(2026, 1, 3)))
        self.assertEqual((records[3].status, records[3].date_remitted), ("remitted", date(2026, 1, 3)))
        # No status: money without a remitted date is Not yet remitted; text in the date column goes to remarks.
        self.assertEqual((records[4].status, records[4].remarks), ("not_yet_remitted", "Remitted: FRONTDESK"))

    def test_update_collections_corrects_days_imported_before(self):
        from .workbook_import import import_workbook

        import_workbook(self.tmp.name, user=self.user)
        CollectionRecord.objects.filter(collection_date=date(2026, 11, 3)).update(status="not_yet_remitted")
        skipped = import_workbook(self.tmp.name, user=self.user)
        self.assertEqual(skipped.collections_updated["NOV"], 0)
        self.assertEqual(CollectionRecord.objects.get(collection_date=date(2026, 11, 3)).status, "not_yet_remitted")
        fixed = import_workbook(self.tmp.name, user=self.user, update_collections=True)
        self.assertEqual((fixed.collections_updated["NOV"], fixed.collections["NOV"]), (1, 0))
        self.assertEqual(CollectionRecord.objects.get(collection_date=date(2026, 11, 3)).status, "remitted")
        self.assertEqual(CollectionRecord.objects.count(), 3)

    def test_command_prints_a_summary(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("import_inventory_workbook", self.tmp.name, "--user", "importer", "--dry-run", stdout=out)
        text = out.getvalue()
        self.assertIn("DRY RUN, nothing saved", text)
        self.assertIn("4GE + 2WIFI + USB + CATV (WIFI 6)  ->  VSOL Wifi 6", text)
        self.assertIn("SWITCH RUIJIE  ->  SWITCH RUIJIE  (new product)", text)


class CollectionChartTests(TestCase):
    def test_daily_totals_and_remitted_split(self):
        self.client.force_login(_inventory_user("charts"))
        CollectionRecord.objects.create(collection_date=date(2026, 11, 2), cash_amount=Decimal("1000"),
                                        online_payment=Decimal("500"), prepared_by="Andrew", status="remitted")
        CollectionRecord.objects.create(collection_date=date(2026, 11, 3), cash_amount=Decimal("300"),
                                        prepared_by="Baldwin", status="not_yet_remitted")
        CollectionRecord.objects.create(collection_date=date(2026, 11, 4), prepared_by="", status="no_collection")
        page = self.client.get(reverse("inventory:collection_list"), {"month": "2026-11"})
        daily, remit = page.context["daily_chart"], page.context["remit_chart"]
        self.assertEqual(len(daily["days"]), 30)
        self.assertEqual((daily["peak"], daily["best"]["date"], daily["active_days"]), (Decimal("1500"), date(2026, 11, 2), 2))
        self.assertEqual((remit["remitted"], remit["waiting"], remit["waiting_count"]), (Decimal("1500"), Decimal("300"), 1))
        self.assertContains(page, "Nov 2: cash ₱1,000.00, online ₱500.00")
        self.assertContains(page, "Nov 4: cash ₱0.00, online ₱0.00, no collection")
        self.assertContains(page, "Remitted vs not yet")


class InventoryUploadAccessTests(TestCase):
    """Pictures and stock attachments open for every inventory user, not only superusers."""

    def setUp(self):
        self.product = Product.objects.create(name="Router", category="modem")
        self.product.thumbnail.save("router.png", SimpleUploadedFile("router.png", _png_bytes(), content_type="image/png"))
        self.delivery = StockDelivery.objects.create(product=self.product, unit_count=1)
        self.delivery.attachment.save("receipt.txt", SimpleUploadedFile("receipt.txt", b"receipt"))

    def test_viewer_opens_picture_and_delivery_attachment(self):
        self.client.force_login(_inventory_user("viewer", ["view_product", "view_stockunit", "view_equipmentrelease", "view_collectionrecord"]))
        self.assertEqual(self.client.get(self.product.thumbnail.url).status_code, 200)
        self.assertEqual(self.client.get(self.delivery.attachment.url).status_code, 200)

    def test_user_without_inventory_access_is_refused(self):
        self.client.force_login(get_user_model().objects.create_user("outsider", password="test-pass-123"))
        self.assertEqual(self.client.get(self.product.thumbnail.url).status_code, 403)


class CollectionEditTests(TestCase):
    def setUp(self):
        self.client.force_login(_inventory_user("editor"))
        self.jan = CollectionRecord.objects.create(
            collection_date=date(2026, 1, 18), cash_amount=Decimal("12500"), prepared_by="KIAN",
            status="remitted",  # imported history: Remitted without a date remitted
        )
        CollectionRecord.objects.create(collection_date=date(2026, 1, 15), cash_amount=Decimal("17800"),
                                        prepared_by="MARK", status="remitted", date_remitted=date(2026, 1, 15))
        CollectionRecord.objects.create(collection_date=date(2026, 1, 1), status="no_collection", prepared_by="")

    def _post(self, record, **changes):
        data = {
            "collection_date": record.collection_date, "cash_amount": record.cash_amount,
            "online_payment": record.online_payment, "prepared_by": record.prepared_by,
            "approved_by": record.approved_by, "status": record.status,
            "date_received": record.date_received or "", "date_remitted": record.date_remitted or "",
            "remarks": record.remarks, **changes,
        }
        return self.client.post(reverse("inventory:collection_update", args=[record.pk]), data)

    def test_save_returns_to_the_month_and_sort_it_was_opened_from(self):
        back = reverse("inventory:collection_list") + "?month=2026-01&sort=-cash"
        response = self._post(self.jan, remarks="Checked", return_to=back)
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.jan.refresh_from_db()
        self.assertEqual(self.jan.remarks, "Checked")

    def test_without_return_to_goes_to_the_records_month_and_ignores_other_sites(self):
        response = self._post(self.jan, return_to="https://example.com/")
        self.assertRedirects(response, reverse("inventory:collection_list") + "?month=2026-01",
                             fetch_redirect_response=False)

    def test_popup_form_and_json_on_save(self):
        url = reverse("inventory:collection_update", args=[self.jan.pk])
        page = self.client.get(url, {"dialog": "1", "return_to": "/inventory/collections/?month=2026-01"})
        self.assertTemplateUsed(page, "inventory/_collection_dialog.html")
        self.assertContains(page, "Sunday, January 18, 2026")
        saved = self._post(self.jan, dialog="1", return_to="/inventory/collections/?month=2026-01")
        self.assertEqual(saved.json(), {"ok": True, "redirect": "/inventory/collections/?month=2026-01"})
        invalid = self._post(self.jan, dialog="1", status="no_collection")
        self.assertTemplateUsed(invalid, "inventory/_collection_dialog.html")
        self.assertContains(invalid, "No Collection records must have zero cash")

    def test_rules_for_imported_history(self):
        # Editing a no-collection day without a Prep by F.E. is fine.
        no_collection = CollectionRecord.objects.get(collection_date=date(2026, 1, 1))
        self.assertEqual(self._post(no_collection, remarks="Holiday").status_code, 302)
        # Newly setting Remitted still asks for the date; money days still need Prep by F.E.
        waiting = CollectionRecord.objects.create(collection_date=date(2026, 1, 20), cash_amount=Decimal("100"),
                                                  prepared_by="REN", status="not_yet_remitted")
        self.assertContains(self._post(waiting, status="remitted"), "Date remitted is required")
        self.assertContains(self._post(waiting, prepared_by=""), "Enter who prepared it")

    def test_sort_by_column_headers(self):
        url = reverse("inventory:collection_list")
        by_cash = self.client.get(url, {"month": "2026-01", "sort": "-cash"})
        self.assertEqual([r.collection_date.day for r in by_cash.context["page_obj"]], [15, 18, 1])
        cash = next(c for c in by_cash.context["columns"] if c["key"] == "cash")
        self.assertEqual((cash["aria_sort"], cash["query"]), ("descending", "month=2026-01&sort=cash"))
        self.assertContains(by_cash, 'aria-sort="descending"')
        by_name = self.client.get(url, {"month": "2026-01", "sort": "prepared"})
        self.assertEqual([r.prepared_by for r in by_name.context["page_obj"]], ["", "KIAN", "MARK"])
        default = self.client.get(url, {"month": "2026-01", "sort": "nonsense"})
        self.assertEqual([r.collection_date.day for r in default.context["page_obj"]], [18, 15, 1])


class DashboardYearTests(TestCase):
    def setUp(self):
        self.client.force_login(_inventory_user("year"))
        _release(release_date=date(2026, 1, 5))
        _release(release_date=date(2026, 3, 9), activity=EquipmentRelease.Activity.PULL_OUT)
        _release(release_date=date(2025, 12, 30))
        CollectionRecord.objects.create(collection_date=date(2026, 3, 2), cash_amount=Decimal("1000"),
                                        prepared_by="Ren", status="remitted", date_remitted=date(2026, 3, 2))
        CollectionRecord.objects.create(collection_date=date(2026, 3, 3), cash_amount=Decimal("1000"),
                                        prepared_by="Ren", status="not_yet_remitted")

    def test_year_view_totals_and_month_bars(self):
        page = self.client.get(reverse("inventory:dashboard"), {"period": "year", "year": "2026"})
        self.assertTrue(page.context["period"]["is_year"])
        self.assertEqual((page.context["tally"]["total"], page.context["previous_total"]), (2, 1))
        self.assertEqual(page.context["collection_total"], Decimal("2000"))
        releases, collections = page.context["releases_chart"], page.context["collections_chart"]
        self.assertEqual((releases["columns"], collections["columns"]), (12, 12))
        self.assertEqual([bar["value"] for bar in releases["bars"][:3]], [1, 0, 1])
        self.assertEqual(collections["bars"][2]["value"], Decimal("2000"))
        self.assertEqual(releases["bars"][0]["url"],
                         reverse("inventory:release_list") + "?start_date=2026-01-01&end_date=2026-01-31")
        self.assertEqual(collections["bars"][2]["url"], reverse("inventory:collection_list") + "?month=2026-03")
        self.assertContains(page, "?status=blank&amp;start_date=2026-01-01&amp;end_date=2026-12-31")
        self.assertContains(page, "2 in 2026")
        self.assertIn(2025, page.context["years"])

    def test_month_view_bars_per_day(self):
        page = self.client.get(reverse("inventory:dashboard"), {"month": "2026-03"})
        chart = page.context["releases_chart"]
        self.assertEqual((chart["columns"], chart["peak"], chart["busiest"]["name"]), (31, 1, "Mon, Mar 9"))
        self.assertEqual(page.context["collections_chart"]["bars"][1]["value"], Decimal("1000"))

    def test_month_view_is_the_default_and_bad_years_fall_back(self):
        page = self.client.get(reverse("inventory:dashboard"), {"month": "2026-03"})
        self.assertFalse(page.context["period"]["is_year"])
        self.assertEqual(page.context["releases_chart"]["columns"], 31)
        fallback = self.client.get(reverse("inventory:dashboard"), {"period": "year", "year": "abc", "month": "2026-03"})
        self.assertEqual(fallback.context["period"]["year"], 2026)


class DashboardAndTraceTests(TestCase):
    def setUp(self):
        self.client.force_login(_inventory_user("dash"))
        self.today = timezone.localdate()
        self.modem = Product.objects.create(name="GPON Vsol WiFi 6", category="modem")
        self.unit = StockUnit.objects.create(product=self.modem, serial_number="VS-100", mac_address="4C:D7:C8:00:01:00",
                                             gpon="GPON0100", status=StockUnit.Status.RELEASED)
        StockUnit.objects.create(product=self.modem, serial_number="VS-101", mac_address="4C:D7:C8:00:01:01")
        self.modem.refresh_quantity()
        Product.objects.create(name="Old stock", quantity=40, tracks_units=False)
        _release(equipment="GPON Vsol WiFi 6", serial_number="VS-100", unit=self.unit)               # awaiting
        _release(activity=EquipmentRelease.Activity.TROUBLESHOOT_CHANGE_MODEM, status="reschedule")
        _release(activity=EquipmentRelease.Activity.PROJECT, status="installed")
        _release(release_date=date(2025, 1, 5), status="pending")                                     # open, old month
        CollectionRecord.objects.create(collection_date=self.today, cash_amount=Decimal("600.00"), prepared_by="F.E.",
                                        status=CollectionRecord.Status.REMITTED, date_remitted=self.today)
        CollectionRecord.objects.create(collection_date=self.today, online_payment=Decimal("400.00"), prepared_by="F.E.",
                                        status=CollectionRecord.Status.NOT_YET_REMITTED)
        CollectionRecord.objects.create(collection_date=date(2025, 1, 5), cash_amount=Decimal("100.00"), prepared_by="F.E.",
                                        status=CollectionRecord.Status.RECEIVED, date_received=date(2025, 1, 5))

    def test_needs_attention_counts(self):
        attention = self.client.get(reverse("inventory:dashboard")).context["attention"]
        self.assertEqual(attention["awaiting_status"], 1)
        self.assertEqual(attention["open_releases"], 2)
        self.assertEqual(attention["unremitted_count"], 2)
        self.assertEqual(attention["unremitted_total"], Decimal("500.00"))
        self.assertEqual(attention["low_products"], 1)  # the modem has 1 on hand; Old stock has 40

    def test_activity_bars_collections_and_stock(self):
        response = self.client.get(reverse("inventory:dashboard"))
        counts = {row["label"]: row["count"] for row in response.context["activity_rows"]}
        self.assertEqual(counts, {"Installation": 1, "Changed modem": 1, "Activation": 0, "Pull-out": 0, "Other": 1})
        self.assertEqual(response.context["tally"]["total"], 3)
        self.assertEqual(response.context["collection_total"], Decimal("1000.00"))
        self.assertEqual(response.context["remitted_pct"], 60)
        # Low stock lists only products at or below the threshold; the modem has 1 left.
        self.assertIn(self.modem, list(response.context["low_stock"]))
        self.assertContains(response, "1 left")
        # Information only: no action buttons on the dashboard.
        self.assertNotContains(response, reverse("inventory:release_create"))
        self.assertNotContains(response, "Set status")

    def test_open_filter_lists_pending_and_rescheduled_releases(self):
        response = self.client.get(reverse("inventory:release_list"), {"range": "all", "status": "open"})
        self.assertEqual(response.context["total"], 2)

    def test_trace_by_serial_mac_and_gpon(self):
        url = reverse("inventory:trace")
        for query in ("vs-100", "4cd7c8000100", "GPON0100"):
            with self.subTest(query=query):
                response = self.client.get(url, {"q": query})
                self.assertIn(self.unit, response.context["units"])
                self.assertEqual(len(response.context["releases"]), 1)
        self.assertEqual(self.client.get(url).context["units"], [])

    def test_trace_finds_units_taken_back(self):
        taken = StockUnit.objects.create(product=self.modem, serial_number="OLD-55", status=StockUnit.Status.PULLED_OUT)
        _release(activity=EquipmentRelease.Activity.PULL_OUT, pulled_unit=taken)
        response = self.client.get(reverse("inventory:trace"), {"q": "OLD-55"})
        self.assertEqual(len(response.context["releases"]), 1)
        self.assertContains(response, "Took back:")


class LinkOldReleasesMigrationTests(TestCase):
    def test_links_by_serial_or_mac_without_changing_unit_status(self):
        product = Product.objects.create(name="MERCUSYS MR30G", category="modem")
        by_serial = StockUnit.objects.create(product=product, serial_number="MR-77", mac_address="AA:BB:CC:00:00:77")
        by_mac = StockUnit.objects.create(product=product, serial_number="MR-78", mac_address="AA:BB:CC:00:00:78")
        r1 = _release(serial_number="mr-77")
        r2 = _release(mac_address="aa-bb-cc-00-00-78")
        r3 = _release(serial_number="UNKNOWN")
        migration = importlib.import_module("inventory.migrations.0013_link_old_releases_to_units")
        migration.link_releases(django_apps, None)
        for release in (r1, r2, r3):
            release.refresh_from_db()
        self.assertEqual(r1.unit, by_serial)
        self.assertEqual(r2.unit, by_mac)
        self.assertIsNone(r3.unit)
        by_serial.refresh_from_db()
        self.assertEqual(by_serial.status, StockUnit.Status.IN_STOCK)


class StockUnitPermissionMigrationTests(TestCase):
    def test_product_permissions_are_copied_to_stock_units(self):
        group = Group.objects.create(name="Old Inventory Editor")
        user = get_user_model().objects.create_user("direct-grant")
        for codename in ("view_product", "change_product"):
            perm = Permission.objects.get(content_type__app_label="inventory", codename=codename)
            group.permissions.add(perm)
            user.user_permissions.add(perm)
        migration = importlib.import_module("inventory.migrations.0011_grant_stock_unit_permissions")
        migration.grant_stock_unit_permissions(django_apps, None)
        granted = set(group.permissions.values_list("codename", flat=True))
        self.assertTrue({"view_stockunit", "change_stockunit"} <= granted)
        self.assertNotIn("delete_stockunit", granted)
        user = get_user_model().objects.get(pk=user.pk)
        self.assertTrue(user.has_perm("inventory.view_stockunit"))


class CollectionFormTests(TestCase):
    def data(self, **overrides):
        values = {"collection_date": "2026-11-10", "cash_amount": "0", "online_payment": "0",
                  "prepared_by": "F.E.", "status": CollectionRecord.Status.PENDING}
        values.update(overrides)
        return values

    def test_no_collection_requires_zero_amounts(self):
        form = CollectionRecordForm(data=self.data(status="no_collection", cash_amount="500"))
        self.assertFalse(form.is_valid())
        self.assertIn("status", form.errors)
        self.assertTrue(CollectionRecordForm(data=self.data(status="no_collection")).is_valid())

    def test_not_yet_remitted_is_a_valid_status(self):
        form = CollectionRecordForm(data=self.data(status="not_yet_remitted", cash_amount="100"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_received_before_collection_date_is_rejected(self):
        form = CollectionRecordForm(data=self.data(status="received", date_received="2026-11-09"))
        self.assertIn("date_received", form.errors)

    def test_remitted_before_received_is_rejected(self):
        form = CollectionRecordForm(data=self.data(
            status="remitted", date_received="2026-11-12", date_remitted="2026-11-11"))
        self.assertIn("date_remitted", form.errors)

    def test_remitted_before_collection_date_is_rejected(self):
        form = CollectionRecordForm(data=self.data(status="remitted", date_remitted="2026-11-01"))
        self.assertIn("date_remitted", form.errors)

    def test_dates_in_order_are_accepted(self):
        form = CollectionRecordForm(data=self.data(
            status="remitted", cash_amount="100", date_received="2026-11-10", date_remitted="2026-11-11"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_existing_status_rules_still_apply(self):
        self.assertIn("date_received", CollectionRecordForm(data=self.data(status="received")).errors)
        self.assertIn("date_remitted", CollectionRecordForm(data=self.data(status="remitted")).errors)
        self.assertFalse(CollectionRecordForm(data=self.data(cash_amount="-1")).is_valid())

    def test_create_page_does_not_prefill_the_field_engineer(self):
        user = _inventory_user("office-user")
        user.first_name, user.last_name = "Office", "Staff"
        user.save()
        self.client.force_login(user)
        response = self.client.get(reverse("inventory:collection_create"))
        self.assertIsNone(response.context["form"].initial.get("prepared_by"))

    def test_new_statuses_show_in_the_list(self):
        self.client.force_login(_inventory_user("lister"))
        CollectionRecord.objects.create(collection_date=timezone.localdate(), prepared_by="F.E.",
                                        status=CollectionRecord.Status.NO_COLLECTION)
        response = self.client.get(reverse("inventory:collection_list"))
        self.assertContains(response, "collection-no_collection")
        self.assertContains(response, "NO COLLECTION")


class ExportAndReportTests(TestCase):
    def setUp(self):
        self.client.force_login(_inventory_user("exports"))
        self.month = "2026-10"
        _release(release_date=date(2026, 10, 3), remarks='=HYPERLINK("x")', mac_address="AA:BB")
        _release(release_date=date(2026, 10, 4), activity=EquipmentRelease.Activity.PULL_OUT)
        _release(release_date=date(2026, 11, 1), equipment="Next month")
        CollectionRecord.objects.create(collection_date=date(2026, 10, 3), cash_amount=Decimal("700.00"),
                                        online_payment=Decimal("300.00"), prepared_by="+cmd",
                                        status=CollectionRecord.Status.PENDING)
        CollectionRecord.objects.create(collection_date=date(2026, 11, 2), cash_amount=Decimal("999.00"),
                                        prepared_by="F.E.")

    def csv_lines(self, name):
        response = self.client.get(reverse("inventory:" + name), {"month": self.month})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"), "CSV must start with a UTF-8 BOM")
        return response.content.decode("utf-8-sig").splitlines()

    def test_release_csv_has_month_rows_and_escapes_formulas(self):
        lines = self.csv_lines("release_export_csv")
        self.assertTrue(lines[0].startswith("DATE,ACTIVITY,EQUIPMENT"))
        self.assertEqual(len(lines), 3)  # header + two October rows
        self.assertIn("'=HYPERLINK", "\n".join(lines))
        self.assertNotIn("Next month", "\n".join(lines))

    def test_collection_csv_keeps_numbers_and_escapes_text(self):
        lines = self.csv_lines("collection_export_csv")
        self.assertEqual(len(lines), 2)
        self.assertIn("700.00,300.00,1000.00", lines[1])
        self.assertIn("'+cmd", lines[1])

    def test_report_counts_and_totals_for_the_month(self):
        response = self.client.get(reverse("inventory:reports"), {"month": self.month})
        summary = response.context["summary"]
        self.assertEqual(summary["installation"], 1)
        self.assertEqual(summary["pull_out"], 1)
        self.assertEqual(summary["total"], 2)
        self.assertEqual(response.context["grand_total"], Decimal("1000.00"))

    def test_invalid_month_falls_back_to_current_month(self):
        response = self.client.get(reverse("inventory:reports"), {"month": "2026-13"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["month_value"], timezone.localdate().strftime("%Y-%m"))


class PlaceholderTextTests(TestCase):
    def test_dashboard_and_release_form_have_real_guidance(self):
        self.client.force_login(_inventory_user("guide"))
        dashboard = self.client.get(reverse("inventory:dashboard")).content.decode()
        form = self.client.get(reverse("inventory:release_create")).content.decode()
        self.assertIn("Needs attention", dashboard)
        self.assertNotIn("Workflow:</strong> Notes.", form)
        self.assertIn("Leave Status empty until", form)
