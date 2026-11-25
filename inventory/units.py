"""Stock unit helpers shared by the unit forms and views."""

import re

from django.db import transaction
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


def _split_line(line):
    """Cells of one pasted line: tab (Excel), comma or semicolon; otherwise spaces."""
    if _CELL_SEPARATORS.search(line):
        return [cell.strip() for cell in _CELL_SEPARATORS.split(line)]
    return line.split()


def parse_unit_lines(text, product):
    """Parse "Serial, MAC, GPON" lines (one unit per line) for ``product``.

    Returns ``(rows, errors)``. Each row is a dict with ``line``, ``serial_number``,
    ``mac_address`` and ``gpon``. ``errors`` lists every problem with its line number,
    so the whole box can be fixed in one pass. Callers save nothing when there are
    errors. A header row copied from Excel is skipped.
    """
    from .models import StockUnit

    rows, errors = [], []
    serial_lines, mac_lines = {}, {}
    first = True
    for number, line in enumerate((text or "").splitlines(), start=1):
        if not line.strip():
            continue
        cells = _split_line(line)
        if first and cells and cells[0].strip().lower() in _HEADER_WORDS:
            first = False
            continue
        first = False
        if len(cells) > 3:
            errors.append(f"Line {number}: expected Serial, MAC, GPON but found {len(cells)} columns.")
            continue
        cells += [""] * (3 - len(cells))
        serial, mac_raw, gpon = (cell.strip() for cell in cells)
        try:
            mac = normalize_mac(mac_raw)
        except ValueError:
            errors.append(f"Line {number}: {mac_raw} is not a valid MAC address.")
            continue
        if product.requires_serial:
            if not serial:
                errors.append(f"Line {number}: Serial # is required for this product.")
            if not mac:
                errors.append(f"Line {number}: MAC address is required for this product.")
        if serial:
            key = serial.upper()
            if key in serial_lines:
                errors.append(f"Line {number}: serial {serial} repeats line {serial_lines[key]}.")
            serial_lines.setdefault(key, number)
        if mac:
            if mac in mac_lines:
                errors.append(f"Line {number}: MAC {mac} repeats line {mac_lines[mac]}.")
            mac_lines.setdefault(mac, number)
        rows.append({"line": number, "serial_number": serial or None, "mac_address": mac, "gpon": gpon})

    if len(rows) > MAX_BULK_UNITS:
        errors.append(f"Add at most {MAX_BULK_UNITS} units at a time ({len(rows)} entered).")

    # Serials and MACs already recorded on any product (serials compared case-insensitively).
    if serial_lines:
        taken = (
            StockUnit.objects.annotate(serial_upper=Upper("serial_number"))
            .filter(serial_upper__in=list(serial_lines))
            .select_related("product")
        )
        for unit in taken:
            line = serial_lines[unit.serial_number.upper()]
            errors.append(f"Line {line}: serial {unit.serial_number} is already recorded on {unit.product.name}.")
    if mac_lines:
        for unit in StockUnit.objects.filter(mac_address__in=list(mac_lines)).select_related("product"):
            errors.append(f"Line {mac_lines[unit.mac_address]}: MAC {unit.mac_address} is already recorded on {unit.product.name}.")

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
