"""Clean values coming from the Excel sheet (or pasted from it).

The sheet was typed by hand, so concerns carry typos and case variants, times are
sometimes free text ("Wed 8:31 PM") and agents appear with different spellings.
Everything here is pure (no database) so it can be unit tested directly.
"""

import re
from datetime import date, datetime, time

NETWORK, SERVICE, OTHER = "network", "service", "other"

# (canonical name, group, is_outage)
CONCERN_CATALOG = [
    ("No Internet - Isolated", NETWORK, False),
    ("No Internet - Network Outage", NETWORK, True),
    ("No Internet - LOS", NETWORK, False),
    ("Slow/Intermittent Connection", NETWORK, False),
    ("Reconnection", NETWORK, False),
    ("Wiring Issue", NETWORK, False),
    ("Modem Issue", NETWORK, False),
    ("Technical Issue", NETWORK, False),
    ("Gaming Issue", NETWORK, False),
    ("No CATV", NETWORK, False),
    ("Cable Snowy", NETWORK, False),
    ("Channel Issue", NETWORK, False),
    ("General Inquiry", SERVICE, False),
    ("Service Inquiry", SERVICE, False),
    ("Application Inquiry", SERVICE, False),
    ("Payment Facilities", SERVICE, False),
    ("Payment Posting", SERVICE, False),
    ("Payment Extension", SERVICE, False),
    ("Job Order Follow-up", SERVICE, False),
    ("Application Follow-up", SERVICE, False),
    ("Installation Follow-up", SERVICE, False),
    ("Follow Up", SERVICE, False),
    ("Billing", SERVICE, False),
    ("Billing Statement", SERVICE, False),
    ("Balance Inquiry", SERVICE, False),
    ("Promo Inquiry", SERVICE, False),
    ("Change SSID/Password", SERVICE, False),
    ("Modem Transfer", SERVICE, False),
    ("Change in Location", SERVICE, False),
    ("Updating Account Information", SERVICE, False),
    ("Upgrade/Downgrade", SERVICE, False),
    ("Disconnection Process", SERVICE, False),
    ("UPS Request", SERVICE, False),
    ("UPS Replacement", SERVICE, False),
    ("Website Issue", SERVICE, False),
    ("No Specific Concern", OTHER, False),
]

LOCAL_CATALOG = ["PADECO", "SBC", "L&S", "WEAVETECH", "LUDECO", "NEWWORLD", "TERRASERV"]

_CONCERN_TYPOS = {
    "Job Order Follow-up": ["Job Order Follw-up", "Job Order Follow Up"],
    "Disconnection Process": ["Disconnection/ Diconnection Process", "Diconnection Process", "Disconnection"],
    "Upgrade/Downgrade": ["Upgarde/Downgrade", "Upgrade Downgrade"],
    "Application Follow-up": ["Application Follow Up"],
    "Installation Follow-up": ["Installation Follow Up"],
    "Wiring Issue": ["Wiring issue", "Wiring"],
}
_LOCAL_TYPOS = {"NEWWORLD": ["NEW WOLRD", "NEW WORLD", "NEWORLD"]}


def key(value):
    """Case, punctuation and spacing insensitive comparison key."""
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def clean_text(value, limit=None):
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit] if limit else text


def _alias_map(catalog_names, typos):
    mapping = {key(name): name for name in catalog_names}
    for canonical, aliases in typos.items():
        for alias in aliases:
            mapping[key(alias)] = canonical
    return mapping


CONCERN_ALIASES = _alias_map([name for name, _, _ in CONCERN_CATALOG], _CONCERN_TYPOS)
LOCAL_ALIASES = _alias_map(LOCAL_CATALOG, _LOCAL_TYPOS)


def normalize_concern(raw):
    """Return (canonical_name, known). Unknown values come back cleaned, known=False."""
    text = clean_text(raw, 120)
    if not text:
        return "", True
    canonical = CONCERN_ALIASES.get(key(text))
    return (canonical, True) if canonical else (text, False)


def normalize_local(raw):
    """Return (canonical_name, known). Blank stays blank."""
    text = clean_text(raw, 80)
    if not text:
        return "", True
    canonical = LOCAL_ALIASES.get(key(text))
    return (canonical, True) if canonical else (text.upper(), False)


_TIME_RE = re.compile(r"(\d{1,2})\s*[:;.]+\s*(\d{2})(?:\s*[:;.]+\s*(\d{2}))?(?:[.,]\d+)?\s*(?:([ap])\s*\.?\s*m?)?")


def parse_time(value):
    """Return a datetime.time, or None when nothing usable is there."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.time().replace(microsecond=0)
    if isinstance(value, time):
        return value.replace(microsecond=0)
    if isinstance(value, (int, float)):
        if 0 <= value < 1:
            seconds = round(value * 86400)
            return time(seconds // 3600 % 24, seconds // 60 % 60, seconds % 60)
        return None
    match = _TIME_RE.search(str(value).lower())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    second = int(match.group(3) or 0)
    meridian = match.group(4)
    if minute > 59 or second > 59:
        return None
    if meridian:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridian == "p" else 0)
    elif hour > 23:
        return None
    return time(hour, minute, second)


_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%B %d, %Y", "%b %d, %Y", "%d-%b-%Y", "%Y/%m/%d")


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = clean_text(value)
    if not text:
        return None
    # "January 1, 2026 12:00 AM" as shown by Excel: drop the clock part.
    text = re.sub(r"\s+\d{1,2}:\d{2}.*$", "", text)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


_AGENT_RE = re.compile(r"^(?P<name>[A-Za-z][A-Za-z .'-]*?)\s*(?P<number>\d{2,4})$")


def parse_agent(raw):
    """Return (label, cs_number or None). 'JD251' and 'JD 251' give ('JD 251', 251)."""
    text = clean_text(raw, 100)
    if not text:
        return "", None
    match = _AGENT_RE.match(text)
    if match:
        number = int(match.group("number"))
        return f"{match.group('name').strip()} {number}", number
    return text, None
