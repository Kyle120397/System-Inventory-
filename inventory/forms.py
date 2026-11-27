from decimal import Decimal

from django import forms
from django.db.models import Q
from django.utils import timezone

from .models import CollectionRecord, EquipmentRelease, Product, StockUnit
from .units import MAX_BULK_UNITS, normalize_identifier, normalize_mac, parse_unit_lines

MAC_HELP = "Enter 12 hexadecimal digits, e.g. AA:BB:CC:DD:EE:FF (dashes or no separator are fine)."


IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")
MAX_PICTURE_BYTES = 5 * 1024 * 1024


def clean_picture(picture):
    """A product picture: JPG, PNG, WebP or GIF up to 5 MB."""
    if picture and hasattr(picture, "content_type"):
        if picture.content_type not in IMAGE_TYPES:
            raise forms.ValidationError("Use a JPG, PNG, WebP or GIF picture.")
        if picture.size > MAX_PICTURE_BYTES:
            raise forms.ValidationError("The picture is larger than 5 MB.")
    return picture


class ProductForm(forms.ModelForm):
    """A product in the Products list: what the item is, not how many are in stock."""

    class Meta:
        model = Product
        fields = [
            "name",
            "category",
            "identifier_kind",
            "local",
            "quantity",
            "price",
            "description",
            "thumbnail",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Mercusys MR30G"}),
            "identifier_kind": forms.Select(attrs={"class": "form-select"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "local": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "price": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": 0}
            ),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "thumbnail": forms.FileInput(attrs={"class": "form-control", "accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.help_text = ""
        self.fields["identifier_kind"].required = False
        # Quantity is typed only while a product still waits for its physical count.
        if self.instance.tracks_units:
            del self.fields["quantity"]

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        clash = Product.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).first()
        if clash:
            raise forms.ValidationError(f"{clash.name} is already in the Products list. Add stock to it instead.")
        return name

    def clean_identifier_kind(self):
        return self.cleaned_data.get("identifier_kind") or self.instance.identifier_kind or Product.IdentifierKind.SERIAL

    def clean_thumbnail(self):
        return clean_picture(self.cleaned_data.get("thumbnail"))


class StockAddForm(forms.Form):
    """Add stock: which product, its delivery file, and optionally a new picture.

    The units themselves come from a StockUnitBulkForm for the chosen product.
    """

    product = forms.ModelChoiceField(
        queryset=Product.objects.order_by("name"), empty_label="Choose a product",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    attachment = forms.FileField(
        label="Attachment", required=False, widget=forms.FileInput(attrs={"class": "form-control"}),
    )
    thumbnail = forms.ImageField(
        label="Picture", required=False,
        widget=forms.FileInput(attrs={"class": "form-control", "accept": "image/*"}),
    )

    def clean_thumbnail(self):
        return clean_picture(self.cleaned_data.get("thumbnail"))


class StockUnitForm(forms.ModelForm):
    """Edit one unit. The product is fixed (``instance.product``).

    The unit's identifier follows the product: the MAC for MAC products (Mercusys),
    else the S/N or PON S/N in ``serial_number``. The other field and GPON only
    appear for older units that already have a value.
    """

    class Meta:
        model = StockUnit
        fields = ["serial_number", "mac_address", "gpon", "status", "date_received", "remarks"]
        widgets = {
            "serial_number": forms.TextInput(attrs={"class": "form-control"}),
            "mac_address": forms.TextInput(attrs={"class": "form-control", "placeholder": "08:8A:F1:BA:96:13"}),
            "gpon": forms.TextInput(attrs={"class": "form-control"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "date_received": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "remarks": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        product = self.instance.product
        self.main_field = "mac_address" if product.identifies_by_mac else "serial_number"
        other = "serial_number" if self.main_field == "mac_address" else "mac_address"
        self.fields[self.main_field].label = product.identifier_label
        self.fields[other].label = "S/N (older record)" if other == "serial_number" else "MAC address (older record)"
        for name in (other, "gpon"):
            if not getattr(self.instance, name):
                del self.fields[name]
        for field in self.fields.values():
            field.help_text = ""

    def clean_serial_number(self):
        kind = self.instance.product.identifier_kind if self.main_field == "serial_number" else "serial"
        serial = normalize_identifier(self.cleaned_data.get("serial_number"), kind)
        if serial:
            clash = StockUnit.objects.filter(Q(serial_number__iexact=serial) | Q(mac_address=serial))
            clash = clash.exclude(pk=self.instance.pk).select_related("product").first()
            if clash:
                raise forms.ValidationError(f"{serial} is already recorded on {clash.product.name}.")
        return serial

    def clean_mac_address(self):
        try:
            mac = normalize_mac(self.cleaned_data.get("mac_address"))
        except ValueError:
            raise forms.ValidationError(MAC_HELP)
        if mac:
            clash = StockUnit.objects.filter(Q(mac_address=mac) | Q(serial_number__iexact=mac))
            clash = clash.exclude(pk=self.instance.pk).select_related("product").first()
            if clash:
                raise forms.ValidationError(f"{mac} is already recorded on {clash.product.name}.")
        return mac

    def clean_gpon(self):
        return (self.cleaned_data.get("gpon") or "").strip()

    def clean(self):
        cleaned = super().clean()
        product = self.instance.product
        if product.requires_serial and not cleaned.get(self.main_field) and self.main_field not in self.errors:
            self.add_error(self.main_field, f"Each {product.get_category_display().lower()} needs its {product.identifier_label}.")
        return cleaned


class StockUnitBulkForm(forms.Form):
    """Add many units of one product at once, e.g. a box of 10 modems.

    ``product`` may be unsaved (the "add product" page); only its category is used.
    After validation, ``cleaned_data["rows"]`` holds the parsed units.
    """

    lines = forms.CharField(
        label="Units, one per line",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control unit-bulk-lines", "rows": 12, "spellcheck": "false",
                                     "data-unit-lines": "1",
                                     "placeholder": "One per line, as chosen in Identified by"}),
    )
    count = forms.IntegerField(
        label="Or: number of units (no identifiers)",
        required=False,
        min_value=0,
        max_value=MAX_BULK_UNITS,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": MAX_BULK_UNITS}),
    )
    date_received = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    remarks = forms.CharField(
        label="Remarks (optional)",
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Box 3, delivery receipt no."}),
    )

    def __init__(self, *args, product, require_units=True, **kwargs):
        kwargs.setdefault("initial", {}).setdefault("date_received", timezone.localdate())
        super().__init__(*args, **kwargs)
        self.product = product
        self.require_units = require_units
        if product.pk:
            label = product.identifier_label
            self.fields["lines"].label = f"{label}, one per line"
            self.fields["lines"].widget.attrs["placeholder"] = {
                "mac": "08:8A:F1:BA:96:13", "pon": "GPON003AFADD",
            }.get(product.identifier_kind, "One S/N per line")

    def clean(self):
        cleaned = super().clean()
        count = cleaned.get("count") or 0
        if count and self.product.requires_serial:
            self.add_error("count", f"Each {self.product.get_category_display().lower()} needs its {self.product.identifier_label}. Paste them in the units box.")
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
                                      "placeholder": "Type or scan its S/N, PON S/N or MAC", "data-unit-picker": "1"}),
    )
    pulled_serial = forms.CharField(
        label="Its S/N, PON S/N or MAC", required=False, max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off"}),
    )
    pulled_mac = forms.CharField(
        label="MAC address", required=False, max_length=30,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off", "placeholder": "AA:BB:CC:DD:EE:FF"}),
    )
    pulled_product = forms.ModelChoiceField(
        queryset=Product.objects.none(), required=False, label="Its product",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    pulled_new_product = forms.CharField(
        label="Or a new product name", required=False, max_length=200,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "If it is not in the list"}),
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
            "endorsed_to",
        ]
        widgets = {
            "release_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "activity": forms.Select(attrs={"class": "form-select"}),
            "gpon": forms.TextInput(attrs={"class": "form-control"}),
            "serial_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "S/N, PON S/N or MAC"}),
            "mac_address": forms.TextInput(attrs={"class": "form-control"}),
            "remarks": forms.TextInput(attrs={"class": "form-control", "placeholder": "Address or account"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "endorsed_to": forms.TextInput(attrs={"class": "form-control", "list": "release-people", "autocomplete": "off"}),
        }
        labels = {"remarks": "Location", "serial_number": "Unit (typed)"}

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
        # GPON, MAC and the new-product category only stay for older records that use them.
        for name in ("gpon", "mac_address"):
            if not getattr(self.instance, name):
                del self.fields[name]
        del self.fields["pulled_mac"]
        del self.fields["pulled_new_category"]
        for field in self.fields.values():
            field.help_text = ""
        self.fields["status"].required = False
        self.status_help = "Leave Status empty until the F.E. confirms through Viber."
        # Readable labels in the dropdowns; the stored values stay the same.
        self.fields["activity"].choices = [
            (value, label[:1] + label[1:].lower() if value else label) for value, label in self.fields["activity"].choices
        ]
        self.fields["status"].choices = [("", "No status yet")] + [
            (value, label[:1] + label[1:].lower()) for value, label in EquipmentRelease.Status.choices
        ]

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
                self.initial["pulled_serial"] = instance.pulled_unit.identifier

    def clean_mac_address(self):
        raw = (self.cleaned_data.get("mac_address") or "").strip()
        try:
            return normalize_mac(raw) or ""
        except ValueError:
            return raw.upper()  # typed flow stays lenient for old data

    def clean_serial_number(self):
        return (self.cleaned_data.get("serial_number") or "").strip()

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
                    self.add_error("unit_lookup", f"No {product.name} unit with {product.identifier_label} {lookup}.")
                elif unit.status != in_stock and unit.pk != self.initial_unit_id:
                    self.add_error("unit_lookup", f"{unit_label(unit)} is {unit.get_status_display()}, not in stock.")
                    unit = None
            elif not pull_out:
                if product.requires_serial:
                    self.add_error("unit_lookup", f"Pick the unit that goes out: type or scan its {product.identifier_label}.")
                else:
                    # Items without serials: keep the current unit, else take the oldest in stock.
                    current = self.instance.unit if self.instance.unit_id and self.instance.unit.product_id == product.pk else None
                    unit = current or product.units.filter(status=in_stock).order_by("date_received", "pk").first()
                    if unit is None:
                        self.add_error("product", f"No {product.name} units are in stock.")
        elif product is not None:
            # Physical count pending: one typed identifier. A MAC is kept in mac_address.
            typed = cleaned.get("serial_number") or ""
            if typed and "mac_address" not in self.fields:
                try:
                    mac = normalize_mac(typed)
                except ValueError:
                    mac = None
                if mac:
                    cleaned["serial_number"], cleaned["mac_address"] = "", mac
                    self.instance.mac_address = mac
            # Link an in-stock unit when one matches.
            for text in (cleaned.get("serial_number"), cleaned.get("mac_address")):
                match = find_unit(text, product=product)
                if match and (match.status == in_stock or match.pk == self.initial_unit_id):
                    unit = match
                    break

        # The customer's unit taken back: one identifier (S/N, PON S/N or MAC).
        p_serial = cleaned.get("pulled_serial")
        p_product, p_new = cleaned.get("pulled_product"), cleaned.get("pulled_new_product")
        existing = find_unit(p_serial) if p_serial else None
        if existing is not None:
            if unit is not None and existing.pk == unit.pk:
                self.add_error("pulled_serial", "The unit taken back cannot be the unit that goes out.")
            cleaned["pulled_existing"] = existing
        elif p_serial:
            if p_product is None and not p_new:
                self.add_error("pulled_product", "This unit is not in the system yet: choose its product or type a new product name.")
            elif p_product is not None:
                try:
                    cleaned["pulled_serial"] = normalize_identifier(p_serial, p_product.identifier_kind)
                except ValueError:
                    self.add_error("pulled_serial", f"{p_product.name} units are identified by MAC. {MAC_HELP}")
        elif p_product is not None or p_new:
            self.add_error("pulled_serial", "Enter the S/N, PON S/N or MAC of the pull out modem.")

        has_pulled = existing is not None or bool(p_serial)
        if pull_out and not has_pulled and product is None:
            self.add_error("pulled_serial", "Enter the pull out modem.")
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Optional for No collection days; required otherwise (see clean).
        self.fields["prepared_by"].required = False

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
        # Asked when a day is set to Received / Remitted; days imported from the Excel
        # history without these dates can still be edited.
        previous = self.instance.status if self.instance.pk else None
        if status == CollectionRecord.Status.RECEIVED and not date_received and previous != status:
            self.add_error("date_received", "Date received is required for Received status.")
        if status == CollectionRecord.Status.REMITTED and not date_remitted and previous != status:
            self.add_error("date_remitted", "Date remitted is required for Remitted status.")
        if status != CollectionRecord.Status.NO_COLLECTION and not (cleaned.get("prepared_by") or "").strip():
            self.add_error("prepared_by", "Enter who prepared it (the F.E.).")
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
