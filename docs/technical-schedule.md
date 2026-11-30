# Technical Schedule

Monthly shifts, rest days and leave for the technical teams. Source: `technical_schedule/`.

## Pages

| Page | URL | What it does |
| --- | --- | --- |
| Month | `/schedule/?month=2026-10` | Grid of every active member by day. Click a date for that day's coverage ("who works"). |
| Week | `/schedule/?view=week&day=2026-10-12` | One week, daily counts and the "who works when" 24-hour timeline. Built in `week.py`. |
| Edit | `/schedule/?month=2026-10&edit=1` | Dropdown per day, Fill per member, add / move / remove rows, rename teams and members. Needs edit permission. |
| Export | `/schedule/export/?month=2026-10` | CSV of the month. |

## Shift types

`ShiftType` rows (admin) with a category: **work**, **remote**, **rest**, **leave**,
**absent**. Timed work shifts have start / end times; `week.py` → `shift_style()`
colours them Standard (8am–5pm), Early, Mid, Late or Night (ends the next day).

### Custom shift (migration `0004`)

For shifts that aren't in the list. In edit mode, pick **Custom…** in a day's
dropdown and enter the start and end time. An end earlier than the start means
the shift ends the next day.

- Stored on that day only: `ShiftAssignment.custom_start` / `custom_end` with the
  `CUSTOM` shift type. The shift list doesn't grow.
- `ShiftAssignment.label` gives the day's text ("6:30am-3:30pm");
  `week.effective_shift(assignment)` makes a custom day behave like a timed work
  shift, so the Week view, timeline and colours follow its own hours.
- The month grid shortens long custom times ("6:30a–3:30p"); the tooltip, Week view,
  coverage and CSV show the full time. It counts as a working shift.
- The form value is `custom:HH:MM-HH:MM`; `views._parse_custom()` validates it.
  Choosing a listed shift again clears the times.

## Fill

**Fill** beside a member's name sets a date range in one go
(`static/technical_schedule/js/schedule.js` → `fillPlan()`), previewed before applying
and saved with **Save schedule**.

- **Working shifts:** the chosen shift on working days, REST on the ticked weekly
  rest days.
- **Leave (SL, VL/SL, UL):** the weekly rest-days section hides. Leave goes on working
  days only; rest days already in the range stay REST.
- **Existing dates:** "Fill blanks only" or "Replace dates in range".
- **Undo fill** reverts fills one at a time, until you save.

## Tests

`technical_schedule/tests.py` (including `CustomShiftAndLeaveFillTests`) and
`technical_schedule/test_week.py`.
