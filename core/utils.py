"""Small helpers shared by independent modules."""


def csv_safe(value):
    """Escape formula-like text without converting real numbers to text cells."""
    if value is None:
        return ""
    if not isinstance(value, str):
        return value
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + value
    return value
