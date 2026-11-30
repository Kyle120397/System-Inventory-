# Module dashboards

Agreed with the team in November 2026. Applies to the Records, Technical Inventory
and IT Ticketing dashboards; use the same rules for any new module dashboard.

## Rules

- **Information only.** A dashboard shows numbers, lists and charts. It has no action
  buttons (no Complete, Set status, Release, Add…). Actions live on the module's own
  pages. Links that open a filtered list are fine, and so is the module's main
  "New …" button in the page header.
- **Say each number once.** A count appears in one place on the page (the bell in the
  top bar is the only allowed repeat). Don't repeat the sidebar as tiles.
- **Three blocks, top to bottom:** one summary row (today / needs attention), one
  "oldest first" list of what is waiting, and the trend chart. Recent activity sits
  in the right-hand column.
- **Every number links to the list behind it** when that list can filter to it.
- **Plain labels.** Sentence case, first names instead of usernames, no all-caps
  eyebrow labels, no tagline under the page.

## What each dashboard shows

| Module | Summary | Waiting list | Chart (Month / Year) | Right column |
| --- | --- | --- | --- | --- |
| Records (`records/views/dashboard.py`) | Today: requests, completed, processing; today's count per request type | Request queue: six oldest processing requests, days waiting | Activations per day / month; bars open the Activation list for that day / month | Recent activity |
| Technical Inventory (`inventory/views.py` → `dashboard`) | Needs attention: awaiting status, out not returned, not yet remitted, low stock (5 or fewer) | Low stock list; recent releases | Releases and F.E. collections per day / month, with breakdown strips | (same page, two-column grid) |
| IT Ticketing (`it_ticketing/views/dashboard.py`) | Agents: open, assigned to you, urgent, unassigned. Requesters: their open, urgent, solved today. Open tickets by status | Oldest open tickets: priority, status, owner, days open | Tickets opened per day / month, solved count, top categories. Bars don't link (the ticket list has no date filter yet) | Recent activity |

Technical Inventory keeps its own page header with **Trace a unit** and a page-wide
Month / Year switch (`?month=2026-11` or `?period=year&year=2026`).

## Shared chart (Records, IT Ticketing)

| Part | File |
| --- | --- |
| Period and bars | `core/charts.py`: `chart_period(request, today)` reads `?chart=month&month=YYYY-MM` or `?chart=year&year=YYYY` (this month by default); `build_chart(...)` returns bars, peak, total, busiest bar and the year list. |
| Markup | `core/templates/core/_np_chart.html`: title, summary line (`note=` adds e.g. "12 solved"), Month / Year switch, month or year picker, bars with hover / focus tooltips. A bar without a URL is shown but not clickable. |
| Auto-apply | `core/static/core/js/workspace.js`: a `form[data-auto-submit]` submits when its month or year changes. |
| Styles | `core/static/core/css/notepad.css`: `.np-chart*`, `.np-seg`, `.np-summary`, `.np-types`, `.np-queue` (works in all three themes). |

Use it from a view:

```python
from core.charts import build_chart, chart_period

mode, start, end = chart_period(request, today)
counts = ...  # {date: n} in month mode, {month number: n} in year mode
chart = build_chart(mode=mode, start=start, end=end, today=today, counts=counts,
                    url_for=lambda first, last: f"{list_url}?start_date={first}&end_date={last}",
                    first_year=..., unit="activation")
```

```django
<section class="np-card" aria-labelledby="npChartTitle">
  {% include "core/_np_chart.html" with chart=chart title="Activations" plural="activations" %}
</section>
```

Technical Inventory uses its own `_period_bars()` and `inventory/_dash_chart.html`
(same look, `inv-dchart*` styles) because its period comes from the page header.

## Checks

Tests: `records.tests.DashboardTests`, `records.tests.DashboardActivationChartTests`,
`inventory.tests.DashboardYearTests`, `it_ticketing.tests.DashboardTests`.
In the browser, check light, dark and notepad at desktop and phone width; the page
must not scroll sideways.
