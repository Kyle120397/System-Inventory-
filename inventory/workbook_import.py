"""Import the team's 2026 Excel workbook (monthly sheets) into releases and F.E. collections.

Each month sheet (JAN ... DEC) has the release log on the left (DATE, ACTIVITY,
EQUIPMENT, GPON, SERIAL #, MAC ADDRESS, REMARKS, STATUS, TECHNICAL IN CHARGE,
ENDORSED TO) and the F.E. collections on the right (DATE, CASH AMOUNT, ONLINE
PAYMENT, PREP BY F.E., APPROVER, DATE RECEIVED, DATE REMITTED, STATUS).

Rules agreed with the team (27 Nov 2026):
- Releases are history only: no stock unit is linked or moved.
- The GPON column is the modem's PON S/N, kept as the release's S/N; a MAC goes in
  the MAC field; a serial only fills S/N when there is no PON S/N.
- Equipment names are matched to Products by name (``name_map`` first); an
  unmatched name becomes a new product.
- Collections: NO COLLECTION days are imported; an empty status with money is
  Remitted when a remitted date is filled, else Not yet remitted; empty template
  rows (no money, no status) are skipped.
- Every imported row remembers where it came from (``import_ref``), so running the
  import again skips rows already imported.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction

from .models import CollectionRecord, EquipmentRelease, Product
from .units import normalize_mac

MONTH_SHEETS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUNE", "JULY", "AUG", "SEPT", "OCT", "NOV", "DEC"]

# Excel equipment name -> product name, as told by the team. Matching ignores case and spaces.
DEFAULT_NAME_MAP = {
    "4GE + 2WIFI + USB + CATV (WIFI 6)": "VSOL Wifi 6",
}

ACTIVITY_MAP = {
    "INSTALLATION": EquipmentRelease.Activity.INSTALLATION,
    "TROUBLESHOOT (CHANGE MODEM)": EquipmentRelease.Activity.TROUBLESHOOT_CHANGE_MODEM,
    "REPLACEMENT": EquipmentRelease.Activity.REPLACEMENT,
    "PULL-OUT": EquipmentRelease.Activity.PULL_OUT,
    "PULL OUT": EquipmentRelease.Activity.PULL_OUT,
    "PULL-OUT MODEM": EquipmentRelease.Activity.PULL_OUT,
    "PROJECT": EquipmentRelease.Activity.PROJECT,
    "EXTRA ROUTER": EquipmentRelease.Activity.EXTRA_ROUTER,
    "TROUBLESHOOT/EXTRA": EquipmentRelease.Activity.TROUBLESHOOT_EXTRA,
    "TROUBLESHOOT/ EXTRA": EquipmentRelease.Activity.TROUBLESHOOT_EXTRA,
    "ACTIVATION": EquipmentRelease.Activity.ACTIVATION,
    "ACTIVATION CORPORATE": EquipmentRelease.Activity.ACTIVATION,
    "SERVICE UPGRADE": EquipmentRelease.Activity.SERVICE_UPGRADE,
    "SPARE EQUIPMENT": EquipmentRelease.Activity.SPARE_EQUIPMENT,
    "TECHNICAL USE FOR INSTALLATION": EquipmentRelease.Activity.TECHNICAL_USE,
}

RELEASE_STATUS_MAP = {
    "INSTALLED": EquipmentRelease.Status.INSTALLED,
    "PENDING": EquipmentRelease.Status.PENDING,
    "RESCHEDULE": EquipmentRelease.Status.RESCHEDULE,
    "MODEM REPLACEMENT": EquipmentRelease.Status.MODEM_REPLACEMENT,
    "RETURNED": EquipmentRelease.Status.RETURNED,
    "ACTIVATED": EquipmentRelease.Status.ACTIVATED,
    "NOT USED / FOR RETURN": EquipmentRelease.Status.NOT_USED,
    "NOT USED/FOR RETURN": EquipmentRelease.Status.NOT_USED,
    "NOT YET RETURNED": EquipmentRelease.Status.NOT_YET_RETURNED,
}

COLLECTION_STATUS_MAP = {
    "REMITTED": CollectionRecord.Status.REMITTED,
    "NOT YET REMITTED": CollectionRecord.Status.NOT_YET_REMITTED,
    "NO COLLECTION": CollectionRecord.Status.NO_COLLECTION,
    "RECEIVED": CollectionRecord.Status.RECEIVED,
    "PENDING": CollectionRecord.Status.PENDING,
}

# Template prompts left in unused cells ("Who's In charge", "Endorsed to . . .").
_PLACEHOLDER = re.compile(
    r"^(choose activity|what equipment|what's the status|who's in charge|requested by|endorsed to|"
    r"prepared by|approver|status)\b.*|^\?+$|^-+$",
    re.IGNORECASE,
)


def _text(value):
    """A cell as clean text; placeholders, dashes and empty cells become ""."""
    if value is None:
        return ""
    text = " ".join(str(value).split())
    if not text or _PLACEHOLDER.match(text) or ". . ." in text:
        return ""
    return text


def _key(name):
    return " ".join((name or "").split()).casefold()


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _money(value):
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    try:
        return Decimal(_text(value).replace(",", "")).quantize(Decimal("0.01")) if _text(value) else Decimal("0")
    except InvalidOperation:
        return Decimal("0")


def _guess_product_fields(name):
    """Category and identifier for a product created from an Excel name."""
    upper = name.upper()
    if "SWITCH" in upper:
        return {"category": "switch", "identifier_kind": Product.IdentifierKind.SERIAL}
    if "MERCUSYS" in upper:
        return {"category": "modem", "identifier_kind": Product.IdentifierKind.MAC}
    if any(word in upper for word in ("VSOL", "ONU", "GPON", "4GE", "WIFI")):
        return {"category": "modem", "identifier_kind": Product.IdentifierKind.PON}
    return {"category": "other", "identifier_kind": Product.IdentifierKind.SERIAL}


@dataclass
class ImportReport:
    releases: dict = field(default_factory=dict)        # sheet -> rows imported
    collections: dict = field(default_factory=dict)     # sheet -> rows imported
    skipped_existing: int = 0
    products_matched: dict = field(default_factory=dict)  # Excel name -> product name
    products_created: list = field(default_factory=list)
    unknown_values: dict = field(default_factory=dict)  # "activity: X" -> count
    warnings: list = field(default_factory=list)

    def note_unknown(self, kind, value):
        key = f"{kind}: {value}"
        self.unknown_values[key] = self.unknown_values.get(key, 0) + 1


def _find_header_row(ws):
    """The row number holding DATE / ACTIVITY / EQUIPMENT headers, or None."""
    for row in ws.iter_rows(min_row=1, max_row=20):
        cells = [_text(c.value).upper() for c in row[:4]]
        if cells[:2] == ["DATE", "ACTIVITY"]:
            return row[0].row
    return None


class ProductMatcher:
    def __init__(self, name_map, user, report, create=True):
        self.map = {_key(k): v for k, v in {**DEFAULT_NAME_MAP, **(name_map or {})}.items()}
        self.user, self.report, self.create = user, report, create
        self.cache = {}

    def __call__(self, excel_name):
        key = _key(excel_name)
        if key in self.cache:
            return self.cache[key]
        target = self.map.get(key, excel_name)
        product = Product.objects.filter(name__iexact=" ".join(target.split())).first()
        if product is None and self.create:
            product = Product.objects.create(
                name=" ".join(target.split()), created_by=self.user,
                description="Added by the Excel import (2026 release log).",
                **_guess_product_fields(target),
            )
            self.report.products_created.append(product.name)
        name = product.name if product else " ".join(target.split())
        self.report.products_matched[excel_name] = name
        self.cache[key] = name
        return name


def import_workbook(path, *, user, name_map=None, sheets=None, dry_run=False):
    """Import releases and collections. Returns an ImportReport. With dry_run nothing is saved."""
    from openpyxl import load_workbook

    workbook = load_workbook(path, data_only=True, read_only=True)
    report = ImportReport()
    sheets = [s for s in (sheets or MONTH_SHEETS) if s in workbook.sheetnames]

    with transaction.atomic():
        matcher = ProductMatcher(name_map, user, report)
        existing_releases = set(EquipmentRelease.objects.exclude(import_ref="").values_list("import_ref", flat=True))
        existing_collections = set(CollectionRecord.objects.exclude(import_ref="").values_list("import_ref", flat=True))
        for sheet in sheets:
            ws = workbook[sheet]
            header = _find_header_row(ws)
            if header is None:
                report.warnings.append(f"{sheet}: no DATE / ACTIVITY header found, skipped.")
                continue
            rows = list(ws.iter_rows(min_row=header + 1, values_only=True))
            first_date = next((_date(r[0]) for r in rows if r and _date(r[0])), None)
            current = None
            new_releases, new_collections = [], []
            for offset, raw in enumerate(rows):
                number = header + 1 + offset
                r = list(raw) + [None] * (28 - len(raw))
                current = _date(r[0]) or current
                release = _release_from_row(r, sheet, number, current or first_date, matcher, user, report)
                if release is not None:
                    if release.import_ref in existing_releases:
                        report.skipped_existing += 1
                    else:
                        new_releases.append(release)
                collection = _collection_from_row(r, sheet, number, user)
                if collection is not None:
                    if collection.import_ref in existing_collections:
                        report.skipped_existing += 1
                    else:
                        new_collections.append(collection)
            EquipmentRelease.objects.bulk_create(new_releases)
            CollectionRecord.objects.bulk_create(new_collections)
            report.releases[sheet] = len(new_releases)
            report.collections[sheet] = len(new_collections)
        if dry_run:
            transaction.set_rollback(True)
    workbook.close()
    return report


def _release_from_row(r, sheet, number, when, matcher, user, report):
    activity_text = _text(r[1]).upper()
    equipment = _text(r[3])
    if not activity_text and not equipment:
        return None
    if when is None:
        report.warnings.append(f"{sheet} row {number}: no date above it, skipped.")
        return None
    activity = ACTIVITY_MAP.get(activity_text)
    if activity is None:
        report.note_unknown("activity", activity_text or "(empty)")
        activity = EquipmentRelease.Activity.INSTALLATION if not activity_text else EquipmentRelease.Activity.TROUBLESHOOT_EXTRA
    status_text = _text(r[11]).upper()
    status = RELEASE_STATUS_MAP.get(status_text, "")
    if status_text and not status:
        report.note_unknown("status", status_text)

    pon, serial, mac_raw = _text(r[5]), _text(r[6]), _text(r[7])
    remarks = _text(r[9])
    try:
        mac = normalize_mac(mac_raw) if mac_raw else ""
    except ValueError:
        mac = mac_raw.upper()
    if pon and serial:
        remarks = f"{remarks} · S/N {serial}" if remarks else f"S/N {serial}"
    identifier = (pon or serial).upper() if pon else serial

    return EquipmentRelease(
        release_date=when,
        activity=activity,
        equipment=matcher(equipment) if equipment else "",
        serial_number=identifier[:100],
        mac_address=(mac or "")[:100],
        remarks=remarks[:255],
        status=status,
        technical_in_charge=_text(r[13])[:150],
        endorsed_to=_text(r[15])[:150],
        created_by=user,
        updated_by=user,
        import_ref=f"xlsx:{sheet}:{number}",
    )


def _collection_from_row(r, sheet, number, user):
    when = _date(r[18])
    if when is None:
        return None
    cash, online = _money(r[19]), _money(r[21])
    status_text = _text(r[27]).upper()
    status = COLLECTION_STATUS_MAP.get(status_text, "")
    remitted_on = _date(r[26])
    if not status:
        if not cash and not online:
            return None  # an empty template day
        status = CollectionRecord.Status.REMITTED if remitted_on else CollectionRecord.Status.NOT_YET_REMITTED
    return CollectionRecord(
        collection_date=when,
        cash_amount=cash,
        online_payment=online,
        prepared_by=_text(r[23])[:150],
        approved_by=_text(r[24])[:150],
        date_received=_date(r[25]),
        date_remitted=remitted_on,
        status=status,
        created_by=user,
        updated_by=user,
        import_ref=f"xlsx:{sheet}:{number}",
    )
