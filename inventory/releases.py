"""Stock rules for equipment releases, returns and pull-outs.

- Releasing a unit marks it RELEASED (row-locked, so it can't go out twice).
- Changing the unit on a release puts the previous unit back IN STOCK.
- Setting a release to RETURNED, or using Record return, brings its unit back
  (IN STOCK by default, or FOR CHECKING).
- The customer's unit taken back is marked PULLED OUT; a unit the system has never
  seen is created under the chosen product, which may be a new product.
- Products still waiting for their physical count keep the typed serial/MAC flow.
"""

from django.db import transaction
from django.utils import timezone

from .models import EquipmentRelease, Product, StockUnit
from .units import identifier_fields, normalize_identifier, normalize_mac


class UnitUnavailable(Exception):
    """The chosen unit was released by someone else while the form was open."""


def find_unit(text, *, product=None):
    """A unit by serial (any case), MAC (any format) or ``#<id>``; None if not found."""
    text = (text or "").strip()
    if not text:
        return None
    units = StockUnit.objects.select_related("product")
    if product is not None:
        units = units.filter(product=product)
    if text.startswith("#") and text[1:].isdigit():
        return units.filter(pk=int(text[1:])).first()
    unit = units.filter(serial_number__iexact=text).first()
    if unit:
        return unit
    try:
        mac = normalize_mac(text)
    except ValueError:
        return None
    return units.filter(mac_address=mac).first() if mac else None


def unit_label(unit):
    """What the release form shows and accepts back for a unit."""
    if unit is None:
        return ""
    return unit.identifier or f"#{unit.pk}"


def _append_note(unit, text):
    stamp = timezone.localdate().strftime("%m/%d/%Y")
    unit.remarks = f"{unit.remarks}\n{stamp}: {text}".strip()


def display_name(user):
    """The name shown for a user: full name, else username."""
    return (user.get_full_name() or user.get_username()).strip()


def save_release(form, user):
    """Save a validated EquipmentReleaseForm and update the units it touches."""
    data = form.cleaned_data
    release = form.save(commit=False)
    is_new = release.pk is None
    previous_unit_id = form.initial_unit_id
    new_unit = data.get("resolved_unit")
    touched_products = set()

    with transaction.atomic():
        if new_unit is not None:
            locked = StockUnit.objects.select_for_update().select_related("product").get(pk=new_unit.pk)
            if locked.pk != previous_unit_id and locked.status != StockUnit.Status.IN_STOCK:
                raise UnitUnavailable(
                    f"{unit_label(locked)} is now {locked.get_status_display()}; someone else released it. Pick another unit."
                )
            new_unit = locked

        # A different unit (or none) than before: the previous one comes back to stock.
        if previous_unit_id and previous_unit_id != (new_unit.pk if new_unit else None):
            old = StockUnit.objects.select_for_update().get(pk=previous_unit_id)
            if old.status == StockUnit.Status.RELEASED:
                old.status = StockUnit.Status.IN_STOCK
                old.updated_by = user
                old.save(update_fields=["status", "updated_by", "updated_at"])
                touched_products.add(old.product_id)

        if new_unit is not None:
            release.unit = new_unit
            release.equipment = new_unit.product.name
            release.serial_number = new_unit.serial_number or ""
            release.mac_address = new_unit.mac_address or ""
            release.gpon = new_unit.gpon or release.gpon
            if new_unit.pk != previous_unit_id:
                new_unit.status = StockUnit.Status.RELEASED
                new_unit.updated_by = user
                new_unit.save(update_fields=["status", "updated_by", "updated_at"])
            touched_products.add(new_unit.product_id)
        else:
            release.unit = None

        pulled = _save_pulled_unit(data, release, user)
        if pulled is not None:
            release.pulled_unit = pulled
            touched_products.add(pulled.product_id)
            if not release.equipment:
                release.equipment = pulled.product.name

        # Status RETURNED brings the unit back to stock (default per team decision).
        if release.status == EquipmentRelease.Status.RETURNED and release.unit_id:
            unit = StockUnit.objects.select_for_update().get(pk=release.unit_id)
            if unit.status == StockUnit.Status.RELEASED:
                unit.status = StockUnit.Status.IN_STOCK
                unit.updated_by = user
                unit.save(update_fields=["status", "updated_by", "updated_at"])
                touched_products.add(unit.product_id)
            release.returned_on = release.returned_on or timezone.localdate()

        if is_new:
            release.created_by = user
            # "Released by" is whoever records it; older rows keep the name typed then.
            release.technical_in_charge = display_name(user)
            release.legacy_product = None
        release.updated_by = user
        release.save()

        for product in Product.objects.filter(pk__in=touched_products):
            product.refresh_quantity()
    return release


def _save_pulled_unit(data, release, user):
    """Mark or create the customer's unit taken back; None when none was entered."""
    existing = data.get("pulled_existing")
    if existing is not None:
        unit = StockUnit.objects.select_for_update().get(pk=existing.pk)
        if unit.status != StockUnit.Status.PULLED_OUT:
            unit.status = StockUnit.Status.PULLED_OUT
            _append_note(unit, f"Pulled out ({release.get_activity_display()}{', ' + release.remarks if release.remarks else ''}).")
            unit.updated_by = user
            unit.save(update_fields=["status", "remarks", "updated_by", "updated_at"])
        return unit

    identifier = data.get("pulled_serial")
    if not identifier:
        return None
    product = data.get("pulled_product")
    if product is None:
        name = data["pulled_new_product"]
        product = Product.objects.filter(name__iexact=name).first() or Product.objects.create(
            name=name, category=data.get("pulled_new_category") or "modem",
            description="Created for a unit taken back from a customer.",
        )
        try:
            identifier = normalize_identifier(identifier, product.identifier_kind)
        except ValueError:
            pass  # an existing MAC product typed by name: keep the code as typed
    fields = identifier_fields(product, identifier)
    if fields["mac_address"]:
        try:
            fields["mac_address"] = normalize_mac(fields["mac_address"])
        except ValueError:
            fields = {"serial_number": identifier, "mac_address": None}
    return StockUnit.objects.create(
        product=product, **fields,
        status=StockUnit.Status.PULLED_OUT, date_received=release.release_date,
        remarks=f"Pulled out ({release.get_activity_display()}{', ' + release.remarks if release.remarks else ''}).",
        created_by=user, updated_by=user,
    )


def record_return(release, *, user, return_to, returned_on, note=""):
    """Record return of a released unit (or a release without a unit)."""
    with transaction.atomic():
        release = EquipmentRelease.objects.select_for_update().get(pk=release.pk)
        if release.unit_id:
            unit = StockUnit.objects.select_for_update().get(pk=release.unit_id)
            if unit.status == StockUnit.Status.RELEASED:
                unit.status = return_to
            if note:
                _append_note(unit, f"Returned: {note}")
            unit.updated_by = user
            unit.save(update_fields=["status", "remarks", "updated_by", "updated_at"])
            unit.product.refresh_quantity()
        release.status = EquipmentRelease.Status.RETURNED
        release.returned_on = returned_on
        release.updated_by = user
        release.save(update_fields=["status", "returned_on", "updated_by", "updated_at"])
    return release
