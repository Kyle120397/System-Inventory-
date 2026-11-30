# Changelog

## Documentation brought up to date — 30 November 2026

- New `docs/dashboards.md` (dashboard rules, what each module shows, the shared chart)
  and `docs/technical-schedule.md` (pages, shift types, custom shifts, Fill and leave).
- `docs/README.md`: index lists only existing documents; how to apply a patch on the
  server and send the current code when one doesn't apply.
- `DEVELOPMENT_GUIDE.md`: current module map (Products, Add stock, Excel import, Week
  view, custom shifts), shared dashboard chart, test command for all modules, known
  `core` test errors, current theme names, patch-based delivery.
- `inventory-review.md`: Phase 3 progress (products, deliveries, import, dashboard).
- Fixed links to documents that no longer exist (`permissions-matrix.md`,
  `records-dialogs.md`).
- Documentation only: no migration, no `collectstatic`, no restart needed.

## Technical Schedule: custom shift times, leave in Fill — 29 November 2026

- **Custom shift:** "Custom…" in a day's dropdown asks for the start and end time. The
  day shows those times in the month grid, the Week view (placed and coloured by its
  hours: early, mid, late, night), the day's coverage and the CSV export. Times are
  saved on that day only, so the shift list stays short. Migration `0004`.
- **Fill** offers leave (SL, VL/SL, UL) under working shifts. Leave only goes on working
  days; rest days in the range stay REST.
- Dropdowns show the full label as a tooltip.
- Deploy: `migrate`, `collectstatic --noinput`, restart the service.

## IT Ticketing dashboard, information only — 28 November 2026

- **Open on the desk:** one row of numbers (open, assigned to you, urgent, unassigned;
  requesters see their open tickets, urgent and solved today) and open tickets by
  status. Each opens the ticket list behind it.
- **Oldest open tickets:** six oldest, with priority, status, who has it and how long
  it has been open.
- **Tickets opened** chart with a Month / Year switch, the number solved in the same
  period, and the top categories.
- Removed: the "Where do you need to go?" tiles (they repeated the sidebar), repeated
  open counts, the second date and the footer tagline.
- The chart is now shared (`core/charts.py`, `core/_np_chart.html`); the Records
  Activations chart uses it too and works as before.
- Deploy: `collectstatic --noinput`, restart the service. No migration.

## Technical Inventory dashboard, information only — 28 November 2026

- **Needs attention** is one row of four numbers (awaiting status, out not returned,
  not yet remitted, low stock); each opens its list. Amber when there is something to do.
- **Releases** and **F.E. collections** charts: per day in Month view, per month in Year
  view. Hover a bar for its value, click it to open that day's or month's list. Under
  the charts: releases by activity (each opens the filtered list) and cash / online / total.
- **Low stock** lists only products at 5 or fewer (replaces the full stock table).
- **Recent releases** is a short list (last 6) with status, without buttons.
- Removed: the action buttons, card notes and tags, collection status day counts,
  the month-by-month table (the Year charts replace it) and the help line.
- Deploy: `collectstatic --noinput`, restart the service. No migration.

## Records dashboard: Activations chart — 28 November 2026

- "Waiting in the queue" is now **Request queue**.
- New **Activations** chart below it, with a Month / Year switch: per day for a month,
  per month for a year (activation requests by request date). Hover or focus a bar to
  see its count; click it to open the Activation list for that day or month. The
  summary line shows the total and the busiest day or month.
- Deploy: `collectstatic --noinput`, restart the service. No migration.

## Records dashboard is information only — 28 November 2026

- Removed the Complete buttons from "Waiting in the queue" on the dashboard. The
  dashboard only shows information; requests are completed from Requests or from a
  request's details. Client names still open the details.
- Deploy: `collectstatic --noinput`, restart the service.

## Records dashboard, decluttered — 28 November 2026

- **Today:** one row (requests, completed, processing) and a strip with today's count
  per request type; each count opens that list. Replaces the six tiles, which repeated
  the sidebar.
- **Waiting in the queue:** the six oldest processing requests with how long each has
  waited and a Complete button; "N more in the queue" links to the full queue. The
  queue count now shows twice on the page (card and bell) instead of five times.
- **Recent activity** shows first names instead of login names.
- Removed: the "Where do you need to go?" tiles, the "Outstanding processing" footer,
  the separate oldest-request block and the footer tagline.
- Phones: request types become a short list, Complete stays on the right in the queue.
- Deploy: `collectstatic --noinput`, restart the service. No migration.

## Tile arrows mean "go to" — 28 November 2026

- The module selector cards and the Records and IT Ticketing dashboard tiles showed a
  diagonal arrow (↗), which usually means "opens in a new tab". They open in the same
  tab, so the arrow is now a right arrow (→) that nudges on hover. Ctrl+click or
  middle-click still opens any of them in a new tab.
- Deploy: `collectstatic --noinput`, restart the service.

## Records: popup header readable, tables fit the screen — 28 November 2026

- **New / Edit request popup:** the title and close button are white on the blue
  header (light and dark themes); they were dark and almost invisible.
- **Request tables fit the screen** (Requests queue and the five category lists).
  Before, the Continue / Complete buttons were cut off on laptops and the tables ran
  off phone screens.
  - Below 1600px wide, Account and Local show under the client name instead of in
    their own columns, and the queue's Copy button is an icon (it shows "Copied!").
  - Below 1280px (small laptops, tablets, phones), each request is a card: client,
    date, type / status, remarks, who processed it, and the buttons.
- Deploy: `collectstatic --noinput`, restart the service. No migration.

## Technical Inventory dashboard: whole-year view — 27 November 2026

- **Show: Month / Year** on the dashboard. Year shows the year's activity, F.E.
  collections and remitted share, compared with the year before, plus a **Month by
  month** table (releases, installations, collections, remitted %). Click a month to
  open it; the release and collection numbers open those lists for that month.
- Dashboard money amounts use thousands separators.
- Deploy: `collectstatic --noinput`, restart the service. No migration.

## F.E. collections: edit in a popup, sortable columns, import fix — 27 November 2026

- **Import fix:** the collection columns differ by month (Jan–Mar have no received or
  remitted dates; Apr–Jun only a remitted date). The import now reads each sheet's own
  headers, so a day marked REMITTED in the sheet is Remitted here; merged cells (one
  REMITTED over several days) count for each day, and the first days of months whose
  collection table starts higher than the release log are no longer skipped. Text in
  the remitted-date column (e.g. FRONTDESK) goes to Remarks.
  Correct days imported before with `--update-collections` (see the command's help).
- **Add / Edit collection** open in a popup on the list; after saving you are back on
  the same month, sort and scroll position. The full page still works without
  JavaScript and returns to the record's month.
- **Sort** by clicking a column header (Date, Cash, Online, Total, Prep by F.E.,
  Approver, Received, Remitted, Status); click again to reverse. A month is one page.
- **Editing history:** a day already Remitted can be saved without a date remitted (it
  is still asked when a day is newly set to Remitted); Prep by F.E. is optional on
  No collection days.
- **Pictures:** product pictures and Add stock attachments open for every Technical
  Inventory user (before, only superusers could see them).
- Deploy: `collectstatic --noinput`, restart the service. No migration.

## Technical Inventory: Products, Add stock, collection charts, Excel import — 27 November 2026

- **Products (new page, Technical Inventory sidebar):** the list of items the team uses,
  with picture, category, identifier (S/N, PON S/N or MAC), price and who added it.
  Products with the same name (any spacing or capitals) were merged into one row
  (migration `0016`): units, deliveries and quantities moved to the oldest row.
- **Add stock** (was Add product in the Stockroom): pick a product from the list, enter
  one code per line (or a count for products without codes), attachment and an
  optional picture. Each save is a stock delivery with "Stocked by", shown on the
  product page.
- **Low stock:** a product is Low at 5 or fewer left, on the Stockroom and the dashboard.
- **Stockroom wording:** "Stock on hand per product."; buttons say "Add stock".
- **Equipment releases:** "Released equipment and pulled-out equipment."; list grouped
  by day; "Released by" is the logged-in user (the Technical in charge field is gone);
  form sections "Equipment", "Where", "Pull out modem"; new activities (Service upgrade,
  Spare equipment, Technical use) and statuses (Activated, Not used / for return,
  Not yet returned) from the team's sheet.
- **F.E. collections:** "Daily totals" chart (cash and online per day) and "Remitted vs
  not yet" for the month; dates shown as "Thu, Nov 26"; edit is an icon button.
- **Excel import:** `python manage.py import_inventory_workbook "<file.xlsx>" --user <username>`
  imports the monthly sheets (JAN–DEC) as history: releases and F.E. collections only,
  stock is never changed. Use `--dry-run` first and `--map "EXCEL NAME=Product name"`
  to match equipment names. Rows already imported are skipped on a re-run.
- Deploy: `migrate` (inventory `0015`–`0017`), `collectstatic --noinput`, restart the service.

## Technical Inventory: one identifier per unit, faster releases — 26 November 2026

- **Identified by:** each product says which code tells its units apart: S/N, PON S/N
  or MAC address. Mercusys products were set to MAC and VSOL to PON S/N automatically
  (migration `0014`); change any product on its Edit product page.
- **Adding units:** one code per line, saved as typed (PON S/N in capitals, MACs tidied
  to `AA:BB:CC:DD:EE:FF` and checked). Duplicates are refused with the line number.
  The product page lists units by that code only; the unit page and edit form follow it.
- **Add product:** no item code, wider two-column form, fewer descriptions. Stockroom
  wording: "Stocked units", "Out" (released units).
- **Release list:** set the status straight from the list (Returned still goes through
  Return); the summary cards filter the list; activities in normal case; team shown as
  "Endorsed to"; filters apply as soon as a dropdown changes.
- **Release form:** wider, fewer descriptions; the GPON field is gone for new releases
  (the PON S/N is the unit's own code); the "Pull out modem" section (was "Unit taken from the customer")
  needs one code and its product; names typed before are suggested for Technical in charge and Endorsed to.
- Deploy: `migrate` (inventory `0014`), `collectstatic --noinput`, restart the service.

## Technical Inventory: releases use units, new dashboard — 25 November 2026

- **Release equipment:** choose the equipment, then the exact unit by serial or MAC
  (typed, scanned, or picked from the list of In Stock units). The unit becomes Released
  and its serial, MAC and GPON fill in. Two people cannot release the same unit.
  Equipment still waiting for its physical count keeps the typed Serial/MAC.
- **Returns:** "Return" on a release (or setting status Returned) brings the unit back
  In Stock, or For Checking if chosen. A note can be added to the unit.
- **Unit taken from the customer** (change modem, replacement, pull-out): recorded as
  Pulled Out. A unit the system has never seen is created under an existing product or
  a new one (e.g. "Old modems (pulled out)").
- **Unit page:** details, notes and history (received, released, returned, taken back).
- **Dashboard** rebuilt from the mock-up: needs-attention cards, month activity,
  F.E. collections with remitted share, stock by product, recent releases, and
  **Trace a unit** (serial, MAC or GPON across all units and releases).
- All inventory pages use one style set built on the portal theme colours (Light,
  Dark, Notepad). The printable monthly report keeps its workbook layout.
- Deploy: `migrate` (inventory `0012`–`0013`: release links; old releases are linked
  to units by matching serial/MAC, unit statuses unchanged), `collectstatic --noinput`,
  restart. No permission changes.

## Technical Inventory stock units — 25 November 2026

- A stockroom row (product, e.g. MERCUSYS MR30G) now opens a page listing its **units**:
  one per physical item, with serial, MAC, GPON, status and remarks/notes for issues.
  Statuses: In Stock, Released, Pulled Out, For Checking, Defective, Disposed.
- **Add units**: paste a box of units (Serial, MAC, GPON per line, straight from Excel)
  and save them in one click, on the product page or together with a new product. Every
  problem is listed by line and nothing is saved until all lines are valid.
- Modems and switches need a serial and a MAC for every unit. Other items may leave
  them empty or be added by count.
- New products count their In Stock units. Existing products keep their typed quantity
  and show "count pending" until someone enters the counted units and clicks
  **Finish count**.
- The product "Serial" is now an optional "Item code". Products with units can't be
  deleted; mark units Disposed instead.
- Deploy: `migrate` (inventory `0010`–`0011`), `collectstatic --noinput`, restart, then
  `setup_module_roles --sync` so TSR and TSR view include stock units. Migration `0011`
  copies each product permission to stock units, so existing users keep access.

## Technical Inventory fixes (batch 1) — 25 November 2026

From the [inventory review](inventory-review.md), items A1–A5, A7, A11, B1, B2, B5.

- Equipment Releases: a search now covers all dates, so a serial or MAC can be traced
  across months. Without a search or date range the list still shows the current month,
  with a "Show all dates" link. An invalid date in the filter shows a notice instead of
  a server error, and the default month is no longer written into the date boxes.
- Stockroom, Releases and Collections use the shared pagination
  (`core/_pagination.html`). Filters such as the **L & S** local are kept on every page.
- Stockroom: the **New World** filter works. Migration `0007` removes the trailing space
  from stored values. Price is now optional, and quantity and price cannot be negative
  (migration `0009`). Products without a price show "—" and are left out of Total Value.
- Collections: new statuses **No Collection** (amounts must be zero) and **Not Yet
  Remitted** (migration `0008`). Dates must follow collection → received → remitted.
  "Prep by F.E." is no longer prefilled with the signed-in office user.
- Inventory pages now show their success and notice messages. Before, messages queued
  in inventory appeared later on another module's page.
- Both inventory CSV exports start with a UTF-8 BOM so Excel shows names correctly
  (same as Records).
- Replaced the "Notes" placeholder text on the dashboard and release form.
- `inventory/tests.py` grows from 5 to 41 tests: read gate, filters, pagination, CSV
  content and escaping, reports, product and collection rules.
- Deploy: `migrate` (inventory `0007`–`0009`, data-safe) and `collectstatic --noinput`.
  No permission or role changes.

## Workbooks removed from Git — 25 November 2026

- Stopped tracking the team workbooks, which contain staff, customer and payment data:
  `INVENTORY_ F.E COLLECTION_ OFFICE SUPPLIES_ NYLAN ORDERS 2026.xlsx`,
  `chat-mon/Chat Monitoring 2026.xlsx` and a LibreOffice lock file. `.gitignore` now
  ignores `*.xlsx`, `*.xls`, `*.xlsm` and `.~lock.*#`. Share workbooks on the team
  drive instead. Git history still contains the earlier copies (commit `ea43e59`).
- **Before `git pull` on the server, copy both workbooks somewhere safe.** Pulling this
  change deletes them from the server's project folder.
- Chat Monitoring's first-run import (`chat_monitoring` migration `0003`) reads
  `chat-mon/Chat Monitoring 2026.xlsx` by default (`CHAT_MONITORING_IMPORT_FILE`). On a
  new server, put the workbook at that path before `migrate`, or use Chat Monitoring >
  Import afterwards. Servers that already have chats are unaffected.

## Chat Monitoring module — 22 November 2026

- Added the `chat_monitoring` module for CS Facebook chat logging. Agents enter chats
  in an Excel-style grid (Local, Facebook name, Concern, Date, Time) under their own
  account; pasting rows copied from Excel works. Each login has a CS number
  (`CSProfile`), for example "Erica 218".
- Dashboard: total reports, network outages, Network / Service / Other concern
  groups, top concerns, per local, per agent, hourly and daily charts, with date,
  local, agent, group and concern filters. Reports list with Excel export.
- Managers maintain CS accounts, locals and concern types (with group and outage flag).
  The one-time workbook import (`import_chat_monitoring` or the Import page) fixes
  typos and free-text times and is safe to re-run.
- After deploying run `migrate`, then `setup_module_roles --sync` so TSR and TSR view
  get the new module. The "Chat Monitoring Agent" group is created with the first CS account.

## Three themes and the shared form panel — 16 November 2026

- Replaced the four account themes with three: **Notepad** (the paper look
  previously used by IT Ticketing), **Light** (lavender canvas, indigo floating
  sidebar, teal marks) and **Dark** (navy canvas, same shell). Migration
  `records.0011` maps saved values: standard-light and modern-light become
  light, cyber becomes dark; the default is light.
- The sidebar, canvas and card palette now follow the chosen theme in every
  module. The Operations Portal keeps its existing light and dark look.
- Moved the IT Ticketing form look into shared assets: `core/css/form_panel.css`,
  `core/js/liquid_select.js` and `core/js/dropzone.js` load from the shell.
  The liquid dropdown keeps `<optgroup>` headings and shows the empty choice as
  a hint (Select department, Select local, Select a circuit).
- Circuit Profiling uses the same breadcrumb topbar and footer as IT Ticketing;
  the circuit and ticket forms use the shared panel, liquid dropdowns and drop
  zones. Field names, IDs, permissions, validation and the map/related-link
  widgets are unchanged.
- `paste_screenshot.js` now skips zones that `dropzone.js` already handles, so a
  pasted screenshot is attached once.

## Internal IT Ticketing module — 13 November 2026

- Added the `it_ticketing` module with notepad UI, per-user dashboards, Zendesk-style
  statuses and urgency, department/category settings, and optional Mailpit mail.
- Start local mail with `python manage.py runlocal`. Inbox: http://127.0.0.1:8025.

## Direct completion and generic Records hints — 24 October 2026

- Replaced completion review links in the queue and Details with one shared,
  CSRF-protected POST form. Complete now saves immediately, retains remarks and
  records the processor/time without a review dialog.
- Kept in-place list refresh, draft/filter/scroll preservation, duplicate
  submission blocking, error/retry feedback and a JavaScript-free fallback.
- Removed the unused completion-review template. The old confirmation GET
  route displays Details for compatibility; state changes still require POST.
- Replaced customer-specific form placeholders and validation examples with
  generic account/client wording, and aligned the active entry/search hints.
- Updated the development guide and Records workflow notes for the new behavior.
- Passed 178 Django tests and 32 queue/Details layout checks across four themes
  and four widths. Browser workflows covered direct queue/Details/standalone
  completion, JavaScript-free POST, preserved drafts/filters, duplicate
  submission blocking and failure/retry feedback. Validation used disposable
  SQLite data and Chromium/WhiteNoise on Linux, not the production database or
  a native Windows/PostgreSQL migration rehearsal.

## Records comment history and development guide — 24 October 2026

- Changed edited-remarks history to show the actual comment above the author,
  with date/time on the right and the changed-field list in a small footer.
- Removed audit Before/After labels from the display while preserving stored
  history. Clearing remarks keeps the deleted comment readable with a small
  cleared note. Created/Completed remain event entries.
- Added the documentation index and development/AI handoff guide with active
  source maps, architecture and Records flowcharts, reusable-code practices,
  pathing rules and a copyable task brief for teammates and coding assistants.
- Validated 170 Django tests and 24 history theme/viewport layouts, including
  real edit, clear, unchanged-save, completion and escaped-comment behavior.
  Checks used disposable SQLite data and Chromium/WhiteNoise on Linux; no live
  database, Windows service or PostgreSQL migration rehearsal was performed.

## Module access and return navigation — 20 October 2026

- Added validated account-settings return destinations that preserve module pages, filters and months across settings sections and password saves. Form sources return to their module home.
- Added a visible Operations Portal caption to the logo and a portal grid icon in the collapsed sidebar.
- Added shared module read gates, selector visibility, action-specific CRUD checks and owning-module checks for direct upload URLs.
- Added an idempotent `setup_module_roles` command for Viewer, Editor and Manager groups. Existing groups and memberships are preserved; role assignment is performed in Django admin.
- Added read-only circuit ticket details and permission-aware controls throughout Circuits, Inventory and Schedule.
- Fixed Circuit Remarks editing, form-wide error display, excess-attachment validation, unsafe search-label rendering, temporary ticket-number collisions and repeated ticket parent lookups.
- Scoped Circuit CSS to preserve the shared shell, contained wide tables, wrapped long values and improved mobile/tablet controls.
- Documented access setup, rollout order, detailed rules and the Circuit review in the included guides.

## Account and Requests touch-ups — 20 October 2026

- Moved Settings into one shared user menu, available from the portal and every module. Account settings provides Appearance and Password sections, plus permission-checked Users and access tables.
- Added current-password validation and Django's configured password checks for self-service password changes. The signed-in session continues after a successful change.
- Added `/settings/`; retained `/records/settings/` as a working compatibility route. Theme preferences remain in the existing account preference table.
- Removed duplicate portal/back-to-records navigation links. The brand logo opens the portal, and module navigation stays flat.
- Restored the Requests entry form above its queue. A single Save prepares the next client while retaining repeated choices; Ctrl + Enter also saves.
- Kept category-list dialogs and queue actions, including unsaved inline draft preservation during a dialog save.
- Added account and inline-entry regression coverage. Browser inspection/copy/paste remains available; permissions and form validation are enforced by Django.

## Shared platform restructure — 18 October 2026

- Added `core` for authentication, system selection, theme persistence views, protected media, the common shell, pagination, shared styling, and local vendor assets.
- Each module base now supplies its title, navigation, and module-specific assets to `core/base_app.html`. The shared logout panel remains accessible in a short window through a scrolling navigation area.
- Kept existing business URLs and named routes. Added neutral `/login/`, `/logout/`, and `/settings/theme/` routes; retained the previous `/records/...` authentication/theme routes as aliases.
- Split records views into requests, lists, filters, exports, and dashboard files. Five category lists use one implementation and one template while retaining category labels, counts, sorting, pagination, print views, and Google Sheets CSV layouts.
- Split circuit views into circuits, attachments, tickets, imports, and shared helpers. Added the missing package initializer and explicit app configuration. Corporate and transport circuit forms now use one template.
- Fixed circuit CSV import's missing status value: an older CSV without a Status column now supplies the existing `active` default; an optional Status column is validated by the form.
- Centralized CSV formula escaping and applied it to inventory and schedule exports as well as records exports. Numeric amounts remain numeric.
- Preserved Processed By attribution; category tables show `-` when no processor was stored, without substituting Created By.
- Fixed the `DEBUG=False` default. Added `.env.example`, environment-controlled runtime paths, a configurable platform name, and a clear error for a missing secret key. Kept one settings file and the existing session duration/time zone behavior.
- Added inventory migration `0006` to align two field help-text definitions with the models. Existing migration files and business model ownership remain unchanged.
- Added simple search labels throughout `schedule.html` and corrected two comments ending in an extra `>`.
- Added Windows PostgreSQL backup/restore and Waitress launch helpers, plus documentation for staging, cutover, cleanup, and rollback.
- Ignored and untracked runtime uploads and collected static files in the working copy, dropped the supplied obsolete stash, and added text/binary Git attributes. Runtime files are retained on disk and excluded from the deliverable.

### Validation

See [the validation report](validation-report.md) for the final check results. Validation uses synthetic data, including the historical migration graph; no production database dump was provided. A restored production dump rehearsal, the exact live Python/service environment, and execution of the PowerShell helpers on Windows still require verification on the actual host before cutover.
