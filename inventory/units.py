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


_HEADER_IDENTIFIER = {"identifier", "serial / pon / mac", "mac", "mac address", "pon", "pon serial"}


def normalize_identifier(raw):
    """One unit identifier as stored: trimmed; a plain MAC becomes ``AA:BB:CC:DD:EE:FF``.

    Anything else (a serial, a PON serial, a longer code such as
    ``22:0A:36:01:48:29:1``) is kept exactly as typed.
    """
    value = (raw or "").strip()
    if not value:
        return None
    try:
        return normalize_mac(value)
    except ValueError:
        return value


def parse_unit_lines(text, product):
    """Parse one identifier per line (serial, PON serial or MAC) for ``product``.

    Returns ``(rows, errors)``. Each row is a dict with ``line``, ``serial_number``,
    ``mac_address`` and ``gpon``; the identifier goes in ``serial_number``.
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
            errors.append(f"Line {number}: enter one identifier per line (serial, PON serial or MAC).")
            continue
        identifier = normalize_identifier(value)
        key = identifier.upper()
        if key in seen:
            errors.append(f"Line {number}: {identifier} repeats line {seen[key]}.")
            continue
        seen[key] = number
        rows.append({"line": number, "serial_number": identifier, "mac_address": None, "gpon": ""})

    if len(rows) > MAX_BULK_UNITS:
        errors.append(f"Add at most {MAX_BULK_UNITS} units at a time ({len(rows)} entered).")

    # Identifiers already recorded on any unit, as its serial (any case) or its MAC.
    if seen:
        taken = (
            StockUnit.objects.annotate(serial_upper=Upper("serial_number"))
            .filter(Q(serial_upper__in=list(seen)) | Q(mac_address__in=list(seen)))
            .select_related("product")
        )
        for unit in taken:
            for value in {unit.serial_number, unit.mac_address} - {None, ""}:
                if value.upper() in seen:
                    errors.append(f"Line {seen[value.upper()]}: {value} is already recorded on {unit.product.name}.")

    errors.sort(key=lambda message: int(message.split(":")[0].split()[1]) if message.startswith("Line ") else 0)
    return rows, errors


def create_units(product, rows, *, user, date_received, remarks="", count=0):
    """Save the parsed rows plus ``count`` units without serials, all or nothing.

    Raises IntegrityError if another user saved one of the serials or MACs meanwhile.
    Returns the number of units created.
    """
    from .models import Product, StockUnit

    common = {"product": product, "date_received": date_received, "remarks": remarks,
              "created_by": user, "updated_by": user}
    units = [
        StockUnit(serial_number=row["serial_number"], mac_address=row["mac_address"], gpon=row["gpon"], **common)
        for row in rows
    ]
    units += [StockUnit(**common) for _ in range(count)]
    with transaction.atomic():
        # One add at a time per product keeps its quantity correct.
        Product.objects.select_for_update().filter(pk=product.pk).first()
        StockUnit.objects.bulk_create(units)
        product.refresh_quantity()
    return len(units)
