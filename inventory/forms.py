from decimal import Decimal

from django import forms
from django.utils import timezone

from .models import CollectionRecord, EquipmentRelease, Product, StockUnit
from .units import MAX_BULK_UNITS, normalize_mac, parse_unit_lines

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


class StockUnitBulkForm(forms.Form):
    """Add many units of one product at once, e.g. a box of 10 modems.

    ``product`` may be unsaved (the "add product" page); only its category is used.
    After validation, ``cleaned_data["rows"]`` holds the parsed units.
    """

    lines = forms.CharField(
        label="Units: one per line — Serial, MAC address, GPON (optional)",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control unit-bulk-lines", "rows": 10, "spellcheck": "false",
                                     "data-unit-lines": "1"}),
        help_text="Paste straight from Excel (the Serial, MAC and GPON columns), or separate with commas.",
    )
    count = forms.IntegerField(
        label="Or: number of units without serial numbers",
        required=False,
        min_value=0,
        max_value=MAX_BULK_UNITS,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": MAX_BULK_UNITS}),
        help_text="For items like keyboards or cables. Not for modems and switches.",
    )
    date_received = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        help_text="Today if left empty.",
    )
    remarks = forms.CharField(
        label="Remarks for every unit (optional)",
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Box 3, delivery receipt no."}),
    )

    def __init__(self, *args, product, require_units=True, **kwargs):
        kwargs.setdefault("initial", {}).setdefault("date_received", timezone.localdate())
        super().__init__(*args, **kwargs)
        self.product = product
        self.require_units = require_units
        if product.pk and product.requires_serial:
            del self.fields["count"]

    def clean(self):
        cleaned = super().clean()
        count = cleaned.get("count") or 0
        if count and self.product.requires_serial:
            self.add_error("count", "Modems and switches need a serial and MAC for every unit. Use the lines box.")
        rows, errors = parse_unit_lines(cleaned.get("lines", ""), self.product)
        for message in errors:
            self.add_error("lines", message)
        if len(rows) + count > MAX_BULK_UNITS:
            raise forms.ValidationError(f"Add at most {MAX_BULK_UNITS} units at a time.")
        if self.require_units and not rows and not count and not errors:
            raise forms.ValidationError("Enter at least one unit.")
        cleaned["rows"] = rows
        cleaned["count"] = count
        if "date_received" not in self.errors:
            cleaned["date_received"] = cleaned.get("date_received") or timezone.localdate()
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
