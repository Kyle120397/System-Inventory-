"""Dashboard bar charts shared by the module dashboards (Records, IT Ticketing).

A chart shows one number per day of a month, or per month of a year. The period
comes from the query string: ``?chart=month&month=2026-11`` or
``?chart=year&year=2026`` (this month by default). Render it with
``core/_np_chart.html``.
"""
from calendar import monthrange
from datetime import date


def chart_period(request, today):
    """(mode, first day, last day) of the period picked on the dashboard."""
    if request.GET.get("chart") == "year":
        try:
            year = int(request.GET.get("year") or "")
        except ValueError:
            year = today.year
        if not 2000 <= year <= today.year + 1:
            year = today.year
        return "year", date(year, 1, 1), date(year, 12, 31)
    try:
        year, month = (int(part) for part in (request.GET.get("month") or "").split("-"))
        start = date(year, month, 1)
    except (TypeError, ValueError):
        start = today.replace(day=1)
    return "month", start, start.replace(day=monthrange(start.year, start.month)[1])


def build_chart(*, mode, start, end, today, counts, url_for, first_year, unit):
    """Bars and summary for the chart.

    counts:     {date: n} in month mode, {month number: n} in year mode.
    url_for:    (first day, last day) -> URL of the list for that bar, or None
                when the list cannot filter by date (the bar then only shows its count).
    first_year: earliest year offered in the year picker.
    unit:       noun for one item, e.g. "activation" (used in labels).
    """
    bars = []
    if mode == "year":
        for month in range(1, 13):
            first = date(start.year, month, 1)
            last = first.replace(day=monthrange(start.year, month)[1])
            bars.append({
                "value": counts.get(month, 0), "tick": first.strftime("%b"),
                "name": first.strftime("%B %Y"), "future": first > today,
                "url": url_for(first, last) if url_for else "",
            })
    else:
        for day in range(1, end.day + 1):
            when = start.replace(day=day)
            bars.append({
                "value": counts.get(when, 0),
                "tick": str(day) if day in (1, 5, 10, 15, 20, 25) or day == end.day else "",
                "name": f"{when:%a}, {when:%b} {day}", "future": when > today,
                "url": url_for(when, when) if url_for else "",
            })
    peak = max([bar["value"] for bar in bars] + [0])
    for bar in bars:
        bar["pct"] = round(bar["value"] * 100 / peak) if peak else 0
    busiest = max(bars, key=lambda bar: bar["value"]) if peak else None
    first_year = min(first_year or today.year, today.year)
    return {
        "mode": mode,
        "label": str(start.year) if mode == "year" else start.strftime("%B %Y"),
        "month_value": start.strftime("%Y-%m") if mode == "month" else (
            today.strftime("%Y-%m") if start.year == today.year else f"{start.year}-12"
        ),
        "year": start.year,
        "years": list(range(today.year, first_year - 1, -1)),
        "bars": bars,
        "columns": len(bars),
        "total": sum(bar["value"] for bar in bars),
        "peak": peak,
        "busiest": busiest,
        "unit": unit,
    }
