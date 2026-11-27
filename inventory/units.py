"""Stock unit helpers shared by the unit forms and views."""

import re

from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Upper

MAX_BULK_UNITS = 500

_MAC_SEPARATORS = re.compile(r"[\s:.\-]")
_MAC_DIGITS = re.compile(r"[0-9A-F]{12}")
_CELL_SEPARATORS = re.compile(r"[\t,;]")
_HEADER_WORDS = {"serial", "serial #", "serial no", "serial no.", "serial number", "sn", "s/n"}


def normalize_mac(raw):
    """Return ``AA:BB:CC:DD:EE:FF`` or None for empty input.

    Accepts the formats found in the team workbook: ``08:8A:F1:40:90:DA``,
    ``08-8a-f1-40-90-da``, ``088AF140E195`` and dotted ``088a.f140.e195``.
    Raises ValueError when the value is not 12 hexadecimal digits.
    """
    value = (raw or "").strip()
    if not value:
        return None
    digits = _MAC_SEPARATORS.sub("", value).upper()
    if not _MAC_DIGITS.fullmatch(digits):
        raise ValueError(f"{value!r} is not a MAC address")
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2))


MAC_FORMATS = "Use 12 letters/digits, e.g. 08:8A:F1:BA:96:13 or 088AF1BA9613."

_HEADER_IDENTIFIER = {"identifier", "serial / pon / mac", "mac", "mac address", "pon", "pon serial",
                      "pon s/n", "s/n", "sn"}


def normalize_identifier(raw, kind="serial"):
    """One unit identifier as stored, for a product identified by ``kind``.

    - ``mac``: must be a MAC address; saved as ``AA:BB:CC:DD:EE:FF`` (ValueError if not).
    - ``pon``: PON S/N such as ``GPON003AFADD``; saved in capitals.
    - ``serial``: kept exactly as typed.
    Returns None for an empty value.
    """
    value = (raw or "").strip()
    if not value:
        return None
    if kind == "mac":
        mac = normalize_mac(value)
        if not mac:
            raise ValueError(value)
        return mac
    if kind == "pon":
        return value.upper()
    return value


def identifier_fields(product, identifier):
    """Model fields for a new unit of ``product`` with this identifier."""
    if product.identifies_by_mac:
        return {"serial_number": None, "mac_address": identifier}
    return {"serial_number": identifier, "mac_address": None}


def parse_unit_lines(text, product):
    """Parse one identifier per line for ``product`` (its S/N, PON S/N or MAC).

    Returns ``(rows, errors)``. Each row is a dict with ``line``, ``serial_number``,
    ``mac_address`` and ``gpon``; the identifier goes in ``mac_address`` for MAC
    products and in ``serial_number`` otherwise.
    ``errors`` lists every problem with its line number, so the whole box can be
    fixed in one pass. Callers save nothing when there are errors. A header row
    copied from Excel is skipped.
    """
    from .models import StockUnit

    rows, errors = [], []
    seen = {}
    first = True
    for number, line in enumerate((text or "").splitlines(), start=1):
        value = line.strip()
        if not value:
            continue
        if first and value.lower() in _HEADER_WORDS | _HEADER_IDENTIFIER:
            first = False
            continue
        first = False
        if _CELL_SEPARATORS.search(value):
            errors.append(f"Line {number}: enter one {product.identifier_label} per line.")
            continue
        try:
            identifier = normalize_identifier(value, product.identifier_kind)
        except ValueError:
            errors.append(f"Line {number}: {value} is not a MAC address. {MAC_FORMATS}")
            continue
        key = identifier.upper()
        if key in seen:
            errors.append(f"Line {number}: {identifier} repeats line {seen[key]}.")
            continue
        seen[key] = number
        rows.append({"line": number, **identifier_fields(product, identifier), "gpon": ""})

    if len(rows) > MAX_BULK_UNITS:
        errors.append(f"Add at most {MAX_BULK_UNITS} units at a time ({len(rows)} entered).")

    # Identifiers already recorded on any unit, as its serial (any case) or its MAC
    # (a MAC typed in any format still matches).
    if seen:
        as_mac = {}
        for key, number in seen.items():
            try:
                mac = normalize_mac(key)
            except ValueError:
                mac = None
            if mac:
                as_mac[mac] = number
        taken = (
            StockUnit.objects.annotate(serial_upper=Upper("serial_number"))
            .filter(Q(serial_upper__in=list(seen)) | Q(mac_address__in=list(seen) + list(as_mac)))
            .select_related("product")
        )
        for unit in taken:
            lines = set()
            for value in {unit.serial_number, unit.mac_address} - {None, ""}:
                number = seen.get(value.upper()) or as_mac.get(value)
                if number and number not in lines:
                    lines.add(number)
                    errors.append(f"Line {number}: {value} is already recorded on {unit.product.name}.")

    errors.sort(key=lambda message: int(message.split(":")[0].split()[1]) if message.startswith("Line ") else 0)
    return rows, errors


def create_units(product, rows, *, user, date_received, remarks="", count=0, attachment=None):
    """Save the parsed rows plus ``count`` units without serials, all or nothing.

    Records them as one StockDelivery ("Stocked by" ``user``), with ``attachment``
    (e.g. the delivery receipt) when given.
    Raises IntegrityError if another user saved one of the serials or MACs meanwhile.
    Returns the number of units created.
    """
    from .models import Product, StockDelivery, StockUnit

    total = len(rows) + count
    if not total:
        return 0
    with transaction.atomic():
        # One add at a time per product keeps its quantity correct.
        Product.objects.select_for_update().filter(pk=product.pk).first()
        delivery = StockDelivery.objects.create(
            product=product, date_received=date_received, unit_count=total,
            attachment=attachment, remarks=remarks, created_by=user,
        )
        common = {"product": product, "delivery": delivery, "date_received": date_received,
                  "remarks": remarks, "created_by": user, "updated_by": user}
        units = [
            StockUnit(serial_number=row["serial_number"], mac_address=row["mac_address"], gpon=row["gpon"], **common)
            for row in rows
        ]
        units += [StockUnit(**common) for _ in range(count)]
        StockUnit.objects.bulk_create(units)
        product.refresh_quantity()
    return total
