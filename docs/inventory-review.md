# Technical Inventory review (Phase 1)

Review of the `inventory/` app against the current checkout. **Only this file was
changed. No source code was modified.** The team should pick items from
[section 6](#6-proposed-improvements) for Phase 2.

- Branch: `inventory-review` (from `main` at `3f038a2`)
- Date: 25 November 2026, Asia/Manila
- Scope: `inventory/` plus the core files that gate it (`core/modules.py`,
  `core/middleware.py`, `core/media.py`, `core/views.py`, `core/navigation.py`,
  `core/templatetags/module_tags.py`, `setup_module_roles`)

Severity scale: **High** = act soon (data exposure or loss); **Medium** = wrong
results or errors in normal use; **Low** = edge case, polish or maintainability;
**Info** = design note, no defect.

---

## 1. How the review was done

| Step | Result |
| --- | --- |
| `python manage.py test inventory -v 2` (PostgreSQL test DB) | **5 tests, all pass** (3.2 s). System check: no issues. |
| `python manage.py makemigrations inventory --check --dry-run` | No changes detected. Models and migrations agree. |
| 12 throwaway probe tests (temporary file `inventory/test_zz_review_probe.py`, deleted afterwards) | Reproduced findings F2–F5 and F7–F11 below. Results are quoted as "Probe" in the evidence. |
| Read the workbook structure (sheet names, headers, status/activity vocab only) | No names, amounts or customer data were copied into this document. |
| Traced every URL → view → form → template → static file | See section 2. |

---

## 2. How the module works today

### 2.1 Request flow

```
/inventory/<path>
  └─ core.middleware.ModuleAccessMiddleware        (read gate, every inventory view)
       └─ inventory/views.py                        (@login_required, + @permission_required on writes)
            ├─ inventory/forms.py                   (ProductForm, EquipmentReleaseForm, CollectionRecordForm)
            └─ inventory/templates/inventory/*.html → base.html → core/base_app.html
                 └─ static: inventory/css/inventory.css
Uploads (Product.attachment) → /media/<path> → core.views.protected_media → core.media.require_media_access
```

| URL name | View | Write permission | Template | Notes |
| --- | --- | --- | --- | --- |
| `dashboard` | `dashboard` | – | `dashboard.html` | Month tally, stock counters, collections total, 10 latest releases |
| `product_list` | `product_list` | – | `product_list.html` | Search name/serial, filter category/local, 10 per page |
| `product_create` / `product_update` | `_product_form_view` | `add_product` / `change_product` | `product_form.html` | multipart; attachment upload |
| `product_delete` | `product_delete` | `delete_product` | `product_confirm_delete.html` | GET confirms, POST hard-deletes |
| `release_list` | `release_list` | – | `release_list.html` | Search, activity, status, date range; **defaults to current month** |
| `release_create` / `release_update` | `_release_form_view` | `add_` / `change_equipmentrelease` | `release_form.html` | Sets `created_by` / `updated_by` |
| `collection_list` | `collection_list` | – | `collection_list.html` | One month at a time |
| `collection_create` / `collection_update` | `_collection_form_view` | `add_` / `change_collectionrecord` | `collection_form.html` | Sets `created_by` / `updated_by` |
| `reports` | `reports` | – | `reports.html` | Printable month report (releases and collections) |
| `release_export_csv` / `collection_export_csv` | same | – | – | Month CSV, values passed through `core.utils.csv_safe` |

There are no delete routes for releases or collections (see observation 7).

### 2.2 Data flow

- **Product** is entered and edited by hand. `quantity` changes only when someone edits the product.
- **EquipmentRelease** saves the product *name* as text (`equipment`). The dropdown lists the distinct `Product.name` values (`inventory/forms.py:80-95`). Saving a release never touches `Product.quantity` (`inventory/views.py:288-290`). The existing test asserts this.
- **CollectionRecord** stands alone. Totals are computed per month in the views.
- The dashboard and reports compute the same activity tally separately (`views.py:110-124` and `views.py:413-421`).

### 2.3 Permissions

| Layer | Where | What it checks |
| --- | --- | --- |
| Read gate | `core/middleware.py:9-13`, registered in `config/settings.py:72` | For any view whose module is `inventory`, the user must have **all three** of `view_product`, `view_equipmentrelease` and `view_collectionrecord` (`core/modules.py:25-31, 78-82`). Otherwise the response is 403. |
| Login | `@login_required` on every view | Anonymous users are redirected to login (the middleware skips anonymous users) |
| Write | `@permission_required(..., raise_exception=True)` | add/change/delete per model |
| UI | `{% if perms.inventory.* %}` in templates | Hides buttons only |
| Uploads | `core/media.py:26-27` | A Product attachment needs inventory read access. Non-image/PDF files are served as `application/octet-stream` downloads with `nosniff` and a `sandbox` CSP (`core/views.py:188-205`) |
| Roles | `core/modules.py:111-149` | `setup_module_roles` creates the business roles (Corporate view only, TSR, TSR view) by default. **Viewer/Editor/Manager groups are created only with `--legacy`** (`setup_module_roles.py:25`). |

This matches `docs/permissions-matrix.md` lines 22–24.

---

## 3. Findings

| # | Sev. | Area | Finding | Location | Evidence |
| --- | --- | --- | --- | --- | --- |
| F1 | **High** | Security / data protection | The team workbook is committed and pushed to `origin/main`. It contains staff names, collection amounts, customer unit/building locations and device MAC/GPON identifiers. The same commit also added `chat-mon/Chat Monitoring 2026.xlsx` and a LibreOffice lock file (`chat-mon/.~lock…#`). | repo root; commit `ea43e59` (22 Nov 2026) | `git branch -r --contains ea43e59` → `origin/main`. Neither file is in `.gitignore`. Removing a file from the current tree does not remove it from history. |
| F2 | Medium | Bug | Filtering the stockroom by **New World** never returns rows. The stored value is `"New World "` (trailing space), but the view strips the GET value before filtering. | `models.py:15`, `views.py:157,164-165` | Probe: product with local "New World " → filter returns **0 rows** |
| F3 | Medium | Bug | A date filter that is well formed but not a real date (e.g. `?start_date=2026-02-30`) raises an unhandled `ValueError`, which becomes a server error page. | `views.py:62-63` (`parse_date`) | Probe: `ValueError: day 30 must be in range 1..28` |
| F4 | Medium | Data integrity | Negative `quantity` and `price` are accepted. `min=0` exists only in the HTML widget. A negative row shows a "Low Stock" badge but is excluded from both the Low and the Out counters. | `models.py:40-41`, `forms.py:27-30`, `views.py:127-128,178-179` | Probe: qty −5, price −10 → form valid; badge "low"; low count 0, out count 0 |
| F5 | Medium | UX / correctness | The release list is always limited to the current month unless both dates are entered. Searching a serial or MAC to trace a unit finds nothing outside this month, and no message says the list is date-limited. | `views.py:57-60` | Probe: release from Jan 2025, `?search=` its equipment → **0 results** |
| F6 | Medium | Data integrity | Product has no `created_by` / `updated_by` and no change history, and deletion is permanent. Stock quantity is adjusted by hand, so there is no record of who changed a count or why. Releases and collections do record their editor. | `models.py:19-59`, `views.py:239-247` | Code reading |
| F7 | Low | Bug | Stockroom pagination links don't URL-encode `search` and `local`. With local **L & S**, page 2 drops the filter. A search containing `&` or `#` breaks the same way. | `product_list.html:142,155,160` | Probe: rendered link `local=L &amp; S&page=2` |
| F8 | Low | Interop | Inventory CSVs have no UTF-8 BOM, so Excel garbles names with `ñ` and other non-ASCII letters. The Records and Schedule exports already write a BOM. | `views.py:448,490`; compare `records/views/exports.py:20`, `technical_schedule/views.py:509` | Probe: release CSV has no BOM |
| F9 | Low | UX / storage | Product attachments are write-only in the UI: no link in the list or edit form, and `FileInput` (not `ClearableFileInput`) can't remove one. Any type and size is accepted and stored in PostgreSQL (django-dbfiles). The file stays in storage after the product is deleted or the attachment replaced. | `forms.py:33`; no `attachment` reference in any inventory template | Probe: `.html` upload accepted; file still exists after product delete. Serving is safe (see 2.3), so this is not an XSS. |
| F10 | Low | Data integrity | The same serial or MAC can be released twice as INSTALLED with no warning. MAC is only upper-cased, and the workbook mixes `:`, `-` and no separator, so a search for one format misses the others. | `forms.py:101-105` | Probe: two identical releases both valid |
| F11 | Low | Validation | A collection can be "Remitted" with a remit date before the collection date and no received date. "Prep by F.E." defaults to the logged-in office user, not the field engineer. | `forms.py:147-161`, `views.py:376-379` | Probe: form valid |
| F12 | Low | UX | Placeholder text is still live: dashboard shows "Notes" and the release form shows "Workflow: Notes." | `dashboard.html:19-22`, `release_form.html:28-30` | Code reading |
| F13 | Low | Code quality | There are three hand-written pagination blocks, each building query strings differently. The shared `core/templates/core/_pagination.html` is already used by Records and Chat Monitoring. | `product_list.html:139-167`, `release_list.html:54-61`, `collection_list.html:45-52` | Code reading |
| F14 | Low | Code quality | The activity tally is duplicated in dashboard and reports. The dashboard runs 20 queries, several of which one `aggregate()` could replace. `default_to_month` is a parameter with only one caller value. | `views.py:48,110-124,413-421` | Probe: 20 queries on dashboard |
| F15 | Low | Theming | `inventory.css` hard-codes colours instead of theme variables, so status pills and activity cards may have poor contrast in the Dark theme. | `inventory.css:34-35,69-73,116-122` | 18 hard-coded colours vs 12 `var(--…)` uses |
| F16 | Info | Access design | Inventory read access is all-or-nothing: a collections-only or stockroom-only role isn't possible. The Manager role's delete permission on releases and collections can only be used in Django admin. | `core/modules.py:29-30,78-82` | Code reading |
| F17 | Info | Docs / repo | (a) The brief says `setup_module_roles` creates Viewer/Editor/Manager groups, but that needs `--legacy`. (b) `DEVELOPMENT_GUIDE.md` and `permissions-matrix.md` link to `roles-and-access.md`, `schedule-quick-fill.md` and `validation-report.md`, which don't exist. (c) `System-Inventory-` is a tracked gitlink (mode 160000) with no `.gitmodules`. | `docs/`, repo root | `ls`, `git ls-files -s` |

| F18 | Low | Bug | *(Found during Phase 2.)* No inventory template renders flash messages, so "Product added successfully." and similar messages never appear in inventory. They show up later on another module's page that does render messages. | `inventory/templates/inventory/base.html` | `grep "in messages"` finds no inventory template |

Outside this module, not changed (noted only): `chat_monitoring` is missing from
`_MODULE_SIDEBAR_TEMPLATES` in `core/templatetags/module_tags.py:10-17`, so
Account Settings opened from Chat Monitoring doesn't show its sidebar.

---

## 4. The section 6 observations

| # | Observation | Verdict | Evidence and notes |
| --- | --- | --- | --- |
| 1 | Releases don't move stock, so stockroom and release log can disagree | **Confirmed** | `views.py:288-290`, the model docstring (`models.py:75-81`) and `tests.py` (asserts quantity unchanged). A movement model (in/out/return/adjust) is the right fix, **but decide observation 2 first**. The OFFICE SUPPLY sheet already tracks total/used/remaining plus stock-in logs, so the team already thinks in movements. |
| 2 | `serial` is unique, yet `quantity` can be > 1 | **Confirmed** (ambiguous model) | Migration `0003` renamed `sku` → `serial`, so the field began as a SKU/item code. In practice a Product is a **stock line** (one model or batch with a count): releases record per-unit serial and MAC separately, and the release dropdown uses distinct product *names*. Side effect: to release an item not yet in the stockroom, someone must invent a unique "serial" for a new Product. Cheapest clarification: relabel the field "Item code". |
| 3 | `LOCAL_CHOICES` is hard-coded, with a trailing space on "New World " | **Confirmed** | `models.py:8-16`. The trailing space causes bug **F2**. Adding a branch needs a code change and a migration. |
| 4 | Low-stock threshold (< 10) is hard-coded and the same for all categories | **Confirmed** | Repeated in `models.py:69`, `views.py:127` and `views.py:178`, and the text "below 10" in `dashboard.html:52`. A fixed 10 makes sense for modems but not for monitors or switches. |
| 5 | Collection status has no "No collection" | **Confirmed** | `models.py:166-169`. The workbook uses NO COLLECTION in every month and NOT YET REMITTED in several. Today a no-collection day must be entered as ₱0 PENDING, which looks outstanding. |
| 6 | People fields are free text | **Confirmed** | `models.py:130-135, 182-183`. `technical_schedule.StaffMember` exists (name, team, `is_active`), but "endorsed to" and "approver" may be office or TSR staff who aren't on the schedule. Linking means importing from another module, so ask first. A text-snapshot field plus suggestions is the safe first step. |
| 7 | Releases and collections can't be deleted | **Confirmed, intentional** | No URL in `urls.py`. `collection_form.html:20` says records "are not hard-deleted from this screen". The gap: a wrong entry can't be voided in the UI and still counts in totals. A "void" flag is better than delete. |
| 8 | Office supplies and Nylan orders are not covered | **Confirmed** | No models, views or URLs. See section 5. |
| 9 | Read-permission enforcement on list, report and export views | **Rejected as a gap: it is enforced**, by `core.middleware.ModuleAccessMiddleware` for every view in the `inventory` app. Covered by `core/test_access.py:104-112` (unassigned user → 403 on both exports) and `:275-285` (viewer reads everything, every write → 403). Caveat: the gate is implicit. A view moved out of `inventory/views.py` into another app would lose it, and `inventory/tests.py` itself doesn't test it. |
| 10 | Thin tests for permissions, CSV, filters and reports | **Partly confirmed** | Permissions are covered in `core/test_access.py` (see 9). Untested: CSV content and escaping, release filters and month bounds, report and dashboard totals, collection form rules, product create/edit/delete, pagination, attachments. `inventory/tests.py` has 5 tests. |

---

## 5. Gap between the workbook and the module

| Workbook area | In the module? | Gap |
| --- | --- | --- |
| Monthly release log: date, activity, equipment, GPON, serial #, MAC, remarks, status, technical in charge, endorsed to | Yes (`EquipmentRelease`) | JAN–FEB sheets label the last column "REQUESTED BY"; later months use "ENDORSED TO". Map both to `endorsed_to` if history is imported. |
| Activity values | Partly | Missing: **TECHNICAL USE FOR INSTALLATION**, **SERVICE UPGRADE**. The model has PROJECT and EXTRA ROUTER, which the sheet uses rarely. The sheet spells `TROUBLESHOOT/ EXTRA` with a space. |
| Release status values | Partly | Missing: **ACTIVATED**, **NOT YET RETURNED**, **NOT USED / FOR RETURN**. The last two are exactly the "return the dispatched equipment" reminder printed on every sheet, which the module can't track. |
| Monthly activity tally | Yes (dashboard, reports) | Same four buckets plus total. Other activities count only in the total, as in the sheet. |
| F.E. collection table: date, cash, online, prep by, approver, date received, date remitted, status | Yes (`CollectionRecord`) | Missing statuses **NO COLLECTION** and **NOT YET REMITTED**. The sheet layout changed during the year: no dates in JAN–MAR, "date remitted" from APR, both dates from JUL. |
| OFFICE SUPPLY: requests (date, item, technical in charge, requested by), stock totals (total/used/remaining), stock-in logs (date, description, quantity, endorsed by) | **No** | A separate consumables stock with in/out logs. It needs the same movement pattern as observation 1. |
| NYLAN ORDERS: request date, project/activity, description, item ordered/received, request no., quotation no., remarks, date delivered, delivery no., ordered by, received by, status (PENDING / INCOMPLETE / COMPLETED) | **No** | A purchase-order tracker. Partial receipt (INCOMPLETE) suggests ordered vs received quantities. On delivery it should feed stock-in. |
| TEMPLATE sheet | n/a | Replaced by the month filter. |
| Data quality in the workbook | n/a | Mixed MAC formats, placeholder text left in cells ("What equipment …", "Status . . ."), inconsistent building names. Any import needs normalisation like `chat_monitoring/services/normalize.py`. |

---

## 6. Proposed improvements

Each item is a small, independent change unless "Depends on" says otherwise.
Migrations are additive or data-only, and none drops records.
"Migration: choices" means a migration that changes only field metadata (choices or validators), with no column change.

### A. Quick fixes (no model change)

| ID | Change | Fixes | Migration | Risk | Effort |
| --- | --- | --- | --- | --- | --- |
| A1 | Treat invalid filter dates as empty and show a notice, instead of raising a server error | F3 | No | Low | S |
| A2 | Release list: when a search term is given and no dates, search **all dates**. Show "Showing <month>" with an "All dates" link | F5 | No | Low | S |
| A3 | Switch all three lists to `core/_pagination.html` with a URL-encoded `list_query` | F7, F13 | No | Low | S |
| A4 | Write a UTF-8 BOM in both CSV exports (same as Records) | F8 | No | Low | S |
| A5 | Replace the "Notes" placeholders with real guidance text, or remove them | F12 | No | Low | S |
| A6 | Attachments: show a view link in the list and edit form, use `ClearableFileInput`, and allow images/PDF/Office files up to a size limit | F9 | No | Low | S |
| A7 | Collection form: remit date ≥ received date ≥ collection date, and leave "Prep by F.E." empty by default | F11 | No | Low | S |
| A8 | MAC: normalise to `AA:BB:CC:DD:EE:FF` on save, search all formats, and warn (without blocking) about an open release with the same serial or MAC | F10 | No (optional data migration to normalise old rows) | Low | S–M |
| A9 | Merge the duplicated tally into one helper using one `aggregate()` | F14 | No | Low | S |
| A10 | Move `inventory.css` colours to theme variables and check Light, Dark and Notepad | F15 | No | Low | S |
| A11 | Tests: filters, month bounds, CSV content and escaping, report totals, form rules, product CRUD, and a read-gate test inside `inventory/tests.py` | Obs. 9, 10 | No | None | M |

### B. Vocabulary and configuration

| ID | Change | Fixes | Migration | Risk | Effort |
| --- | --- | --- | --- | --- | --- |
| B1 | Fix the "New World" value: change the choice to `"New World"` and update stored rows | F2, obs. 3 | **Yes**, data-only (UPDATE) | Low | S |
| B2 | Add collection statuses **No collection** and **Not yet remitted**. Totals are unaffected. | Obs. 5 | Yes (choices) | Low | S |
| B3 | Add the release activities and statuses the workbook uses (section 5). **The team must confirm the labels.** | Section 5 | Yes (choices) | Low | S |
| B4 | Per-product `reorder_level` (default 10) used by the badge and counters | Obs. 4 | Yes, additive field with default | Low | S |
| B5 | Server-side `MinValueValidator(0)` on quantity and price. Check for existing negative rows first. | F4 | Yes (validators) | Low | S |
| B6 | Make locals a data table that admins can edit. Option: reuse `chat_monitoring.Local`, but that touches another module, so ask first. | Obs. 3 | Yes, new model + data migration | Medium | M |

### C. Data model

| ID | Change | Fixes | Migration | Risk | Effort | Depends on |
| --- | --- | --- | --- | --- | --- | --- |
| C1 | Relabel `Product.serial` as "Item code" (label only) and document a Product as a stock line | Obs. 2 | Yes (verbose_name only) | Low | S | Team decision |
| C2 | Product audit: `created_by` / `updated_by` plus a simple change log for quantity edits | F6 | Yes, additive | Low | S–M | – |
| C3 | Void instead of delete for releases and collections (`is_void`, reason, who/when), excluded from totals and CSVs | Obs. 7 | Yes, additive | Low | M | – |
| C4 | Staff suggestions: a `<datalist>` from previous values and active `StaffMember` names. The text field stays. | Obs. 6 | No | Low | S | – |
| C5 | Optional staff link: nullable FK to `StaffMember` beside the existing text snapshot | Obs. 6 | Yes, additive | Medium (cross-module dependency) | M | C4, approval |
| C6 | **Stock movements**: `StockMovement(product, kind in/out/return/adjust, qty, date, release?, note, user)`. Releases create "out" movements and returns create "return" movements, transactionally. `Product.quantity` becomes the running balance. Data migration: one "opening balance" movement per product. | Obs. 1, F6 | Yes, additive + data migration | **Medium–High**: changes what "quantity" means | L | C1 decision, B3 |

### D. New features

| ID | Change | Migration | Risk | Effort | Depends on |
| --- | --- | --- | --- | --- | --- |
| D1 | Office supplies: item, request (out) and stock-in logs, with a remaining balance | Yes, new models | Medium | L | C6 pattern |
| D2 | Nylan / purchase orders: request → quotation → ordered → partially/fully received, with optional stock-in on receipt | Yes, new models | Medium | M–L | (C6 for stock-in) |
| D3 | Notepad UI trial for inventory, following `technical_schedule` (`{% block ui_variant %}`, own CSS) | No | Low–Medium | M | A10 |
| D4 | Import command for past workbook months, run on the server from a file **outside the repo**, with normalisation | No (data only) | Medium | M–L | B2, B3, A8 |

> **Permission warning for D1/D2 (and any new inventory model):** the read gate
> requires *every* model in `MODULES["inventory"]["read"]`. Adding a new model
> there immediately locks every existing inventory user out with 403 until they
> get the new view permission. The change must either (a) include a data
> migration that grants the new view permissions to every group and user that
> already has inventory read access, or (b) leave the new models out of the
> required read set and check them in their own views. Update `business_roles()`
> and `docs/permissions-matrix.md` either way.

### E. Repository hygiene (ask first; outside the module code)

| ID | Change | Risk | Effort |
| --- | --- | --- | --- |
| E1 | Stop tracking both workbooks and the lock file (`git rm --cached`) and add `*.xlsx` / `.~lock*` rules to `.gitignore`. The files stay on disk. | Low | S |
| E2 | Optionally purge them from history (`git filter-repo`). Needs a force-push and every clone re-cloned, so coordinate with the team. The repo is private, but anyone with past access keeps a copy. | Medium | S–M |
| E3 | Fix the doc mismatches in F17: correct the role-setup wording, and add or remove the missing linked files | Low | S |
| E4 | Remove the orphan `System-Inventory-` gitlink | Low | S |

### Suggested order

1. **Batch 1, safe and visible:** A1–A5, A7, B1, B2, B5, A11 (with E1 if approved).
2. **Batch 2, small additions:** A6, A8, B3, B4, C2, C3, C4, A9, A10.
3. **Decision needed first:** C1 (what a Product is), then C6. Then D1 and D2 on the same movement pattern, then D4.

---

## 7. Phase 1 summary

- Files changed: `docs/inventory-review.md` (new). No source, template, static or migration changes.
- Migrations: none.
- Commands run: `git checkout -b inventory-review`; `manage.py test inventory` (5 pass); `manage.py makemigrations inventory --check --dry-run` (no changes); a temporary probe test run (12 probes; file deleted).
- Deployment: none needed for Phase 1.

## 8. Phase 2 progress

| Batch | Items | Status |
| --- | --- | --- |
| 1 | A1, A2, A3, A4, A5, A7, A11, B1, B2, B5, plus optional price and F18 | Done, 25 Nov 2026. Migrations `0007`–`0009`. See `changelog.md`. |
| E1 | Untrack the workbooks and lock file, plus `.gitignore` rules | Done, 25 Nov 2026 (commit `975895e`). E2, the history purge, was declined: the repo is private and the portal is internal. |
| Units 1 | Stock units, product page, bulk add (section 9) | Done, 25 Nov 2026. Migrations `0010`–`0011`. Replaces C1 and is the base for C6. |
| Units 2 | Releases pick a unit, status sync, Record return, pull-outs, unit history | Done, 25 Nov 2026. Migrations `0012`–`0013`. Team decisions: typed serial allowed until the count is finished; returns default to In Stock; unknown pulled-out units may create a new product. |
| UI | Dashboard from the mock-up, Trace a unit, shared `inv-*` page styles | Done, 25 Nov 2026. In review with the team. |

Unrelated pre-existing test failures (also on `main`):
- `core.test_access` loses its database connection in the protected-media test, and 24 later tests in that class then error.
- `core.test_business_roles` creates a circuit ticket number of 23 characters (`core/test_business_roles.py:28`), but the field allows 20.
- `core.test_cleanup` has 1 failure.

None of them involves inventory code.

## 9. Stock units (single-unit stockroom)

Team decisions (25 Nov 2026):

- A **stockroom row is a product**, e.g. "MERCUSYS MR30G" with quantity 20.
- Opening the row lists its **units**: one per physical item, each with its own serial, MAC, GPON, status and remarks/notes for issues.
- **Serial and MAC are required for modems and switches** and optional for other categories.
- Existing products keep their typed quantity until a one-time **physical count**. Nothing is deleted.
- New deliveries are added **in bulk**: paste a box of serials and MACs and save in one click.

### 9.1 What was built (step 1)

| Part | Detail |
| --- | --- |
| `StockUnit` model | `product` (PROTECT), `serial_number` and `mac_address` (unique when filled; empty is NULL), `gpon`, `status`, `remarks`, `date_received`, created/updated by and at. Statuses: IN STOCK, RELEASED, PULLED OUT, FOR CHECKING, DEFECTIVE, DISPOSED. Units are not deleted in the app; use DISPOSED. |
| `Product` | New `tracks_units`. On (all new products): quantity = number of IN STOCK units. Off (all products that existed before migration `0010`): the typed quantity is kept until **Finish count**. `serial` became an optional "Item code". A product with units can't be deleted. |
| Product page (`stockroom/<id>/`) | Status counts, search (serial, MAC, GPON, remarks), status filter, edit a unit, Add units, Finish count. |
| Bulk add (`stockroom/<id>/units/add/`, and on Add Product) | One unit per line: `Serial, MAC, GPON`. Tabs from Excel, commas or spaces. MACs are saved as `AA:BB:CC:DD:EE:FF`. A header row is skipped. Repeats within the box, serials/MACs already recorded, missing values and bad MACs are listed by line number, and nothing is saved until all lines are valid. Items without serials can be added by count. At most 500 per save. |
| Code | `inventory/units.py` (MAC normalisation, line parser, saving), `StockUnitForm` and `StockUnitBulkForm` in `forms.py`, `inventory/static/inventory/js/unit_bulk.js` (live unit counter only). |
| Access | `stockunit` joined the inventory read and write sets in `core/modules.py`. Migration `0011` gives every group and user the stock-unit permission matching each product permission they hold, so nobody loses access. |

### 9.2 Releases with units (step 2, built)

Stock rules live in `inventory/releases.py`:

- **Release:** the form picks an IN STOCK unit of the chosen product (serial, MAC in any format, or `#id`). Saving locks the row and marks it RELEASED, and serial, MAC and GPON are copied into the release. Items without serials take the oldest unit in stock.
- **Count pending** products keep the typed serial/MAC. A typed value that matches an in-stock unit of that product links and releases it.
- **Change of unit** on an edit puts the previous unit back IN STOCK.
- **Return:** status Returned, or Record return, sets the unit IN STOCK (default) or FOR CHECKING and stores `returned_on`.
- **Taken back:** the customer's unit is marked PULLED OUT. An unknown unit is created under the chosen or a new product.
- The unit page shows the history built from releases, returns and pull-outs.
- Release CSV, the printable report and old releases are unchanged.

Possible follow-ups: dashboard tweaks after team review; per-product reorder level (B4); the Returns list in the mock-up's sidebar.

## 10. Phase 3: products, imports and dashboard (27–28 Nov 2026)

| Item | Status |
| --- | --- |
| One identifier per unit by product: S/N, PON S/N (VSOL GPON) or MAC address (Mercusys) | Done. Migration `0014` sets Mercusys products to MAC and VSOL to PON S/N. |
| **Products** page (sidebar, after Stockroom): the catalog of items the team uses, with picture, category, identifier kind, price and **Added by** | Done. Migration `0015`. Names must be unique (case and spacing ignored). |
| Same-name products merged into one row (units, deliveries and quantities moved to the oldest row) | Done. Migration `0016`. |
| **Add stock** (was Add product): pick a product, paste one code per line or a count, attachment and picture. Each save is a `StockDelivery` with **Stocked by**, listed on the product page | Done. Uses the stock-unit permissions. |
| Low stock at **5 or fewer** (`LOW_STOCK_AT`), on the Stockroom and dashboard | Done. |
| Equipment releases: grouped by day, **Released by** = logged-in user, quick status, sections Equipment / Where / Pull out modem, activities and statuses from the team workbook | Done. Migration `0017`. |
| F.E. collections: daily totals and remitted-vs-not-yet charts, edit in a popup, sortable columns, a month per page | Done. |
| Product pictures and stock attachments open for every inventory user (were superuser-only) | Done (`core/media.py`). |
| **Excel import** of the monthly workbook: `python manage.py import_inventory_workbook "<file.xlsx>" --user <username> [--map "EXCEL NAME=Product"] [--dry-run] [--update-collections]` | Done. History only: releases and collections, stock is never changed. Collection columns are read from each sheet's headers (Jan–Mar, Apr–Jun and Jul–Dec differ); merged cells count for each day. Re-runs skip imported rows (`import_ref`). First import on the server 27 Nov 2026 (709 releases, 236 collection days); `--update-collections` adds the days the first run missed and corrects their status. Office Supply and Nylan Orders are not imported. |
| Dashboard: information only, charts per day / month, Month / Year switch | Done. See `dashboards.md`. |

F17 (b) is fixed: the docs index and guide no longer link missing files.

Open follow-ups: per-product reorder level (B4); "TROUBLESHOOT (CHANGE MODEM)" could
read "Change modem"; a date filter on the IT ticket list would make its chart bars
clickable.
