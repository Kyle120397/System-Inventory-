from decimal import Decimal

from django import forms

from .models import CollectionRecord, EquipmentRelease, Product, StockUnit
from .units import normalize_mac

MAC_HELP = "Enter 12 hexadecimal digits, e.g. AA:BB:CC:DD:EE:FF (dashes or no separator are fine)."


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "serial",
            "category",
            "local",
            "quantity",
            "price",
            "date",
            "description",
            "attachment",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "serial": forms.TextInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "local": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "price": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": 0}
            ),
            "date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "attachment": forms.FileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["serial"].help_text = "Optional. Serial numbers and MAC addresses are entered per unit."
        # Quantity is typed only while a product still waits for its physical count.
        if self.instance.tracks_units:
            del self.fields["quantity"]

    def clean_name(self):
        return self.cleaned_data["name"].strip()

    def clean_serial(self):
        # Stored as NULL when empty so several products can have no item code.
        return (self.cleaned_data.get("serial") or "").strip() or None


class StockUnitForm(forms.ModelForm):
    """Edit one unit. The product is fixed (``instance.product``)."""

    class Meta:
        model = StockUnit
        fields = ["serial_number", "mac_address", "gpon", "status", "date_received", "remarks"]
        widgets = {
            "serial_number": forms.TextInput(attrs={"class": "form-control"}),
            "mac_address": forms.TextInput(attrs={"class": "form-control", "placeholder": "AA:BB:CC:DD:EE:FF"}),
            "gpon": forms.TextInput(attrs={"class": "form-control"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "date_received": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "remarks": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def clean_serial_number(self):
        serial = (self.cleaned_data.get("serial_number") or "").strip() or None
        if serial:
            clash = StockUnit.objects.filter(serial_number__iexact=serial).exclude(pk=self.instance.pk)
            clash = clash.select_related("product").first()
            if clash:
                raise forms.ValidationError(f"Serial {serial} is already recorded on {clash.product.name}.")
        return serial

    def clean_mac_address(self):
        try:
            mac = normalize_mac(self.cleaned_data.get("mac_address"))
        except ValueError:
            raise forms.ValidationError(MAC_HELP)
        if mac:
            clash = StockUnit.objects.filter(mac_address=mac).exclude(pk=self.instance.pk)
            clash = clash.select_related("product").first()
            if clash:
                raise forms.ValidationError(f"MAC {mac} is already recorded on {clash.product.name}.")
        return mac

    def clean_gpon(self):
        return (self.cleaned_data.get("gpon") or "").strip()

    def clean(self):
        cleaned = super().clean()
        if self.instance.product.requires_serial:
            category = self.instance.product.get_category_display().lower()
            if not cleaned.get("serial_number") and "serial_number" not in self.errors:
                self.add_error("serial_number", f"Serial # is required for a {category}.")
            if not cleaned.get("mac_address") and "mac_address" not in self.errors:
                self.add_error("mac_address", f"MAC address is required for a {category}.")
        return cleaned


class EquipmentReleaseForm(forms.ModelForm):
    equipment = forms.ChoiceField(
        choices=(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = EquipmentRelease
        fields = [
            "release_date",
            "activity",
            "equipment",
            "gpon",
            "serial_number",
            "mac_address",
            "remarks",
            "status",
            "technical_in_charge",
            "endorsed_to",
        ]
        widgets = {
            "release_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "activity": forms.Select(attrs={"class": "form-select"}),
            "gpon": forms.TextInput(attrs={"class": "form-control"}),
            "serial_number": forms.TextInput(attrs={"class": "form-control"}),
            "mac_address": forms.TextInput(attrs={"class": "form-control"}),
            "remarks": forms.TextInput(attrs={"class": "form-control"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "technical_in_charge": forms.TextInput(attrs={"class": "form-control"}),
            "endorsed_to": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        product_names = list(
            Product.objects.order_by("name")
            .values_list("name", flat=True)
            .distinct()
        )

        current_equipment = ""
        if self.instance and self.instance.pk:
            current_equipment = self.instance.equipment or ""
            if current_equipment and current_equipment not in product_names:
                product_names.append(current_equipment)
                product_names.sort(key=str.casefold)

        self.fields["equipment"].choices = [("", "---------")] + [
            (name, name) for name in product_names
        ]
        self.fields["status"].required = False
        self.fields["status"].choices = [("", "")] + list(
            EquipmentRelease.Status.choices
        )

    def clean_mac_address(self):
        return self.cleaned_data.get("mac_address", "").strip().upper()

    def clean_serial_number(self):
        return self.cleaned_data.get("serial_number", "").strip()

    def clean_equipment(self):
        return self.cleaned_data.get("equipment", "").strip()


class CollectionRecordForm(forms.ModelForm):
    class Meta:
        model = CollectionRecord
        fields = [
            "collection_date",
            "cash_amount",
            "online_payment",
            "prepared_by",
            "approved_by",
            "date_received",
            "date_remitted",
            "status",
            "remarks",
        ]
        widgets = {
            "collection_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "cash_amount": forms.NumberInput(
                attrs={"class": "form-control", "min": "0", "step": "0.01"}
            ),
            "online_payment": forms.NumberInput(
                attrs={"class": "form-control", "min": "0", "step": "0.01"}
            ),
            "prepared_by": forms.TextInput(attrs={"class": "form-control"}),
            "approved_by": forms.TextInput(attrs={"class": "form-control"}),
            "date_received": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "date_remitted": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "status": forms.Select(attrs={"class": "form-select"}),
            "remarks": forms.TextInput(attrs={"class": "form-control"}),
        }

    def clean(self):
        cleaned = super().clean()
        cash = cleaned.get("cash_amount") or Decimal("0.00")
        online = cleaned.get("online_payment") or Decimal("0.00")
        status = cleaned.get("status")
        date_received = cleaned.get("date_received")
        date_remitted = cleaned.get("date_remitted")

        collection_date = cleaned.get("collection_date")

        if cash < 0 or online < 0:
            raise forms.ValidationError("Collection amounts cannot be negative.")
        if status == CollectionRecord.Status.RECEIVED and not date_received:
            self.add_error("date_received", "Date received is required for Received status.")
        if status == CollectionRecord.Status.REMITTED and not date_remitted:
            self.add_error("date_remitted", "Date remitted is required for Remitted status.")
        if status == CollectionRecord.Status.NO_COLLECTION and (cash or online):
            self.add_error("status", "No Collection records must have zero cash and online amounts.")

        # Dates follow the money: collected -> received by the team -> remitted.
        if collection_date and date_received and date_received < collection_date:
            self.add_error("date_received", "Date received cannot be before the collection date.")
        if collection_date and date_remitted and date_remitted < collection_date:
            self.add_error("date_remitted", "Date remitted cannot be before the collection date.")
        if date_received and date_remitted and date_remitted < date_received:
            self.add_error("date_remitted", "Date remitted cannot be before the date received.")
        return cleaned
