from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import CollectionRecord, EquipmentRelease, Product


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

    def test_release_is_independent_and_can_start_without_status(self):
        response = self.client.post(
            reverse("inventory:release_create"),
            {
                "release_date": timezone.localdate().isoformat(),
                "activity": EquipmentRelease.Activity.INSTALLATION,
                "equipment": "MERCUSYS MR30G",
                "gpon": "GPON001",
                "serial_number": "UNIT001",
                "mac_address": "08-8a-f1-ba-87-88",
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
        self.assertEqual(release.mac_address, "08-8A-F1-BA-87-88")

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
