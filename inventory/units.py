"""Stock unit helpers shared by the unit forms and views."""

import re

_MAC_SEPARATORS = re.compile(r"[\s:.\-]")
_MAC_DIGITS = re.compile(r"[0-9A-F]{12}")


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
