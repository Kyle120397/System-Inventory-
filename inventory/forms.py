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


class ProductSelect(forms.Select):
    """A product <select> whose options carry data-* flags for the release form script."""

    def __init__(self, *args, option_data=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.option_data = option_data or {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        option["attrs"].update(self.option_data.get(str(getattr(value, "value", value)), {}))
        return option


class EquipmentReleaseForm(forms.ModelForm):
    """Release form: pick the product, then the exact unit that goes out.

    Products waiting for their physical count keep the typed Serial/MAC fields.
    The customer's unit taken back (change modem, replacement, pull-out) is entered
    in the pulled_* fields. Stock changes happen in ``releases.save_release``.
    """

    product = forms.ModelChoiceField(
        queryset=Product.objects.none(), required=False, label="Equipment",
        widget=ProductSelect(attrs={"class": "form-select", "data-release-product": "1"}),
    )
    unit_lookup = forms.CharField(
        label="Unit that goes out", required=False, max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off",
                                      "placeholder": "Type or scan the serial or MAC", "data-unit-picker": "1"}),
        help_text="Only In Stock units of the chosen equipment are accepted.",
    )
    pulled_serial = forms.CharField(
        label="Serial #", required=False, max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off"}),
    )
    pulled_mac = forms.CharField(
        label="MAC address", required=False, max_length=30,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off", "placeholder": "AA:BB:CC:DD:EE:FF"}),
    )
    pulled_product = forms.ModelChoiceField(
        queryset=Product.objects.none(), required=False, label="Its product",
        widget=forms.Select(attrs={"class": "form-select"}),
        help_text="Needed only when this unit is not in the system yet.",
    )
    pulled_new_product = forms.CharField(
        label="Or a new product name", required=False, max_length=200,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Old modems (pulled out)"}),
    )
    pulled_new_category = forms.ChoiceField(
        label="New product category", required=False, choices=Product.CATEGORY_CHOICES, initial="modem",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = EquipmentRelease
        fields = [
            "release_date",
            "activity",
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
        from .releases import unit_label

        products = list(Product.objects.order_by("name"))
        self.fields["product"].queryset = Product.objects.order_by("name")
        self.fields["pulled_product"].queryset = Product.objects.order_by("name")
        self.fields["product"].widget.option_data = {
            str(p.pk): {"data-tracks": "1" if p.tracks_units else "0", "data-serial": "1" if p.requires_serial else "0"}
            for p in products
        }
        self.fields["product"].empty_label = "Choose equipment"
        self.fields["pulled_product"].empty_label = "Not in the list"
        self.fields["serial_number"].help_text = "Typed only for equipment still waiting for its physical count."
        self.fields["status"].required = False
        self.fields["status"].choices = [("", "No status yet")] + list(EquipmentRelease.Status.choices)

        instance = self.instance
        self.initial_unit_id = instance.unit_id if instance.pk else None
        if instance.pk and not self.is_bound:
            if instance.unit_id:
                self.initial["product"] = instance.unit.product_id
                self.initial["unit_lookup"] = unit_label(instance.unit)
            else:
                match = next((p for p in products if p.name.casefold() == (instance.equipment or "").casefold()), None)
                self.initial["product"] = match.pk if match else None
            if instance.pulled_unit_id:
                self.initial["pulled_serial"] = instance.pulled_unit.serial_number or ""
                self.initial["pulled_mac"] = instance.pulled_unit.mac_address or ""

    def clean_mac_address(self):
        raw = (self.cleaned_data.get("mac_address") or "").strip()
        try:
            return normalize_mac(raw) or ""
        except ValueError:
            return raw.upper()  # typed flow stays lenient for old data

    def clean_serial_number(self):
        return (self.cleaned_data.get("serial_number") or "").strip()

    def clean_pulled_mac(self):
        try:
            return normalize_mac(self.cleaned_data.get("pulled_mac"))
        except ValueError:
            raise forms.ValidationError(MAC_HELP)

    def clean_pulled_serial(self):
        return (self.cleaned_data.get("pulled_serial") or "").strip() or None

    def clean_pulled_new_product(self):
        return (self.cleaned_data.get("pulled_new_product") or "").strip()

    def clean(self):
        from .releases import find_unit, unit_label

        cleaned = super().clean()
        activity = cleaned.get("activity")
        product = cleaned.get("product")
        lookup = (cleaned.get("unit_lookup") or "").strip()
        pull_out = activity == EquipmentRelease.Activity.PULL_OUT
        in_stock = StockUnit.Status.IN_STOCK
        unit = None

        if product is not None and product.tracks_units:
            if lookup:
                unit = find_unit(lookup, product=product)
                if unit is None:
                    self.add_error("unit_lookup", f"No {product.name} unit with serial or MAC {lookup}.")
                elif unit.status != in_stock and unit.pk != self.initial_unit_id:
                    self.add_error("unit_lookup", f"{unit_label(unit)} is {unit.get_status_display()}, not in stock.")
                    unit = None
            elif not pull_out:
                if product.requires_serial:
                    self.add_error("unit_lookup", "Pick the unit that goes out: type or scan its serial or MAC.")
                else:
                    # Items without serials: keep the current unit, else take the oldest in stock.
                    current = self.instance.unit if self.instance.unit_id and self.instance.unit.product_id == product.pk else None
                    unit = current or product.units.filter(status=in_stock).order_by("date_received", "pk").first()
                    if unit is None:
                        self.add_error("product", f"No {product.name} units are in stock.")
        elif product is not None:
            # Physical count pending: typed serial/MAC; link an in-stock unit when one matches.
            for text in (cleaned.get("serial_number"), cleaned.get("mac_address")):
                match = find_unit(text, product=product)
                if match and (match.status == in_stock or match.pk == self.initial_unit_id):
                    unit = match
                    break

        # The customer's unit taken back.
        p_serial, p_mac = cleaned.get("pulled_serial"), cleaned.get("pulled_mac")
        p_product, p_new = cleaned.get("pulled_product"), cleaned.get("pulled_new_product")
        existing = find_unit(p_serial) if p_serial else None
        existing = existing or (find_unit(p_mac) if p_mac else None)
        if existing is not None:
            if unit is not None and existing.pk == unit.pk:
                self.add_error("pulled_serial", "The unit taken back cannot be the unit that goes out.")
            cleaned["pulled_existing"] = existing
        elif p_serial or p_mac:
            if p_product is None and not p_new:
                self.add_error("pulled_product", "This unit is not in the system yet: choose its product or type a new product name.")
        elif p_product is not None or p_new:
            self.add_error("pulled_serial", "Enter the serial or MAC of the unit taken from the customer.")

        has_pulled = existing is not None or bool(p_serial or p_mac)
        if pull_out and not has_pulled and product is None:
            self.add_error("pulled_serial", "Enter the unit taken from the customer.")
        if product is None and not pull_out and not (self.instance.pk and self.instance.equipment):
            self.add_error("product", "Choose the equipment.")

        if product is not None:
            self.instance.equipment = product.name
        cleaned["resolved_unit"] = unit
        return cleaned


class ReleaseReturnForm(forms.Form):
    return_to = forms.ChoiceField(
        label="The unit goes back as",
        choices=[(StockUnit.Status.IN_STOCK, "In Stock (unused, ready to release)"),
                 (StockUnit.Status.FOR_CHECKING, "For Checking (opened or needs testing)")],
        initial=StockUnit.Status.IN_STOCK,
        widget=forms.RadioSelect,
    )
    returned_on = forms.DateField(widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}))
    note = forms.CharField(
        label="Note (optional)", required=False, max_length=300,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Rescheduled, client not home"}),
    )

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("initial", {}).setdefault("returned_on", timezone.localdate())
        super().__init__(*args, **kwargs)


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
