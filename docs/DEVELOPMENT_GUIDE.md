# ActivationRecords development and AI handoff guide

Start here before changing the application. This guide explains the intended
programming style, active file locations and behavior that future changes must
preserve. It is for team members and coding assistants.

**Reference:** the `main` branch as of 30 November 2026, Asia/Manila (after the
Technical Inventory, dashboard and Technical Schedule revisions; see
[changelog.md](changelog.md)). Check the current Git checkout before editing;
later reviewed requirements and source changes may supersede this guide. Update
this guide when those relationships change.

The flowcharts below are editable Mermaid definitions. Each has a linked SVG
copy for viewers without Mermaid support; keep those exports in sync when
changing a diagram.

## 1. Give this context to an AI

Markdown files in `docs/` are not automatically read by every AI tool. Attach
this guide or explicitly instruct the assistant to read it and the relevant
current source files. Supply the latest checkout or changed files too.

Copy this task brief and fill in the last two lines:

```text
Read docs/README.md and docs/DEVELOPMENT_GUIDE.md before editing.
Use the current checkout as the source of implementation truth. Trace the
relevant URL, imported view, templates/includes and static assets first.
Identify which active files implement the requested behavior and which other
pages share those files. Preserve the documented behavior and access checks.
Reuse existing views, forms, templates and theme variables where appropriate.
Keep the change focused; do not recreate unused legacy pages or generated CSS.
Do not overwrite unrelated teammate changes. Report any guide/source mismatch.
Return the exact changed/deleted paths, reason, checks performed, migration
requirements and installation steps. Update the guide if architecture changes.

Task: [describe the requested behavior]
Acceptance criteria: [what should happen, where, and for which users]
```

A guide supplies context; code review and verification are still necessary.
Do not treat an old ZIP, screenshot, previous AI response or historical test
report as proof of what the current checkout runs.

## 2. Recommended programming style

Use **modular, reusable Django code**. The backend is Python; pages use HTML
and the Django Template Language, with CSS and JavaScript for presentation and
interaction. Django describes its architecture as **Model–Template–View**.

| Principle | Practice in this project |
| --- | --- |
| Separate responsibilities | Models define data; forms validate input; views coordinate permissions, queries and writes; templates present data. |
| DRY: Don't Repeat Yourself | Share behavior and markup that should stay identical across pages. Fix a common table once. |
| Configuration-driven pages | Store meaningful category differences in a small configuration such as `LISTS`. |
| Template inheritance and includes | Extend the common shell and include shared form fields, dialogs and pagination. |
| Small, named functions | Split a large view module by responsibility, following the existing Records view package. |
| Explicit dependencies | Keep imports, public view exports, URL names and asset references readable and traceable. |
| Practical abstraction | Share common behavior; keep genuinely different workflows separate. Avoid a complicated universal framework for one small feature. |

Reuse is useful when the behavior should be shared. A category with a genuinely
different layout can use a documented template block or include. Update the
actual rendering view and tests when adding a new template; a matching filename
alone does not make Django use it. Avoid long chains of unrelated template
conditions or many near-identical copies of complete pages.

## 3. Project map and ownership

Paths below are relative to the project root: the directory containing
`manage.py`. Keep existing app names and public URL names stable.

| Path | Responsibility |
| --- | --- |
| `config/` | Project settings, top-level URL routing, WSGI/ASGI entry points. |
| `core/` | Shared shell, portal, login/logout, account settings, navigation, permissions, protected uploads and common assets. |
| `records/` | Client requests, category lists, request history and exports. |
| `circuits_profiling/` | Corporate/transport circuits, maps, attachments, tickets and imports. |
| `technical_schedule/` | Staff, teams, shift definitions, monthly assignments, Week view (`week.py`), custom shift times and Fill. See `docs/technical-schedule.md`. |
| `inventory/` | Products catalog, stockroom (one identifier per unit by product: S/N, PON S/N or MAC; `units.py`), Add stock deliveries, equipment releases and pull-outs (`releases.py`), F.E. collections, the monthly-workbook import (`workbook_import.py`, `import_inventory_workbook` command) and reports. Review and plan: `docs/inventory-review.md`. |
| `office_templates/` | Shared office document templates. |
| `it_ticketing/` | Internal helpdesk tickets, departments, categories and local Mailpit mail. |
| `chat_monitoring/` | CS Facebook chat log (Excel-style grid per agent), dashboard by local and Network/Service/Other concern group, CS accounts with CS numbers, xlsx import and export. Normalization of typos and free-text times lives in `services/normalize.py`; the import is `services/importer.py` and the `import_chat_monitoring` command. Concerns and locals are deactivated, never deleted. |
| `templates/` | Existing project-level templates where still referenced; app templates normally belong inside their owning app. |
| `scripts/linux/` | `start_local.sh` starts Mailpit (if installed) and Django via `runlocal`. |
| `scripts/windows/` | Waitress launch, database backup/restore and reviewed cleanup helpers. |
| `docs/` | Architecture, workflows, maintenance guidance and dated validation reports. |

The application routes requests to a module, which combines its own logic and
templates with the shared shell:

```mermaid
flowchart TD
    A["Browser request"] --> B["Project URLs and access checks"]
    B --> C["Core portal and account views"]
    B --> D["Requested business module"]
    C <--> E[("Application data in database")]
    D <--> E
    C --> F["Relevant page template or response"]
    D --> F
    G["Shared core and module base templates"] --> F
    F --> H["Response to browser"]
```

[Open the system flowchart](diagrams/system-flow.svg).

This is a conceptual map. Actual request permissions are enforced by middleware
and individual view checks, not by the layout or sidebar.

### Shared foundations

- The canonical application shell is `core/templates/core/base_app.html`.
  Each module's base template extends it and supplies navigation and assets.
- `core/modules.py`, `core/navigation.py` and `core/permissions.py` own shared
  module/access helpers. `core/middleware.py` applies module-level gates.
- `core/views.py` and `core/media.py` participate in protected upload access.
- `core/templates/core/_pagination.html` is the shared pagination fragment.
- Dashboards follow [dashboards.md](dashboards.md): information only, each number
  once. `core/charts.py` with `core/templates/core/_np_chart.html` is the shared
  Month / Year bar chart (Records, IT Ticketing); `workspace.js` auto-applies its
  filter. The dashboard pieces (`.np-summary`, `.np-types`, `.np-queue`,
  `.np-chart`) are in `notepad.css`.
- Shared CSS lives in `core/static/core/css/`; theme files are under `themes/`
  (`notepad.css`, `light.css`, `dark.css`). Each theme defines the shell
  tokens (`--np-*`) and the shared palette (`--text`, `--card-bg`, ...).
  `notepad.css` styles the shell for every theme (sidebar, topbar, hero,
  cards) and `form_panel.css` the shared form look (`.it-form-panel`, liquid
  dropdowns, drop zones) used by IT Ticketing and Circuit Profiling forms.
  The portal keeps its own light/dark canvas (`landing.css`). Module-specific
  CSS stays with its app.
- `core/static/core/js/liquid_select.js` enhances single-choice selects inside
  `.it-form-panel`; `dropzone.js` powers `[data-file-dropzone]` and
  `[data-paste-screenshot]` zones and marks them so `paste_screenshot.js`
  leaves them alone. The native inputs keep their names and events.

Changing the shared shell, access helpers or shared CSS can affect every
module. Check that scope before making a change for one page.

## 4. Records: active files and flow

### Category pages share one implementation

Activation, Reactivation, Reconnection, Change Plan and Disconnection use
`records/views/lists.py` and `records/templates/records/record_list.html`.
`LISTS` supplies each category's title, description, request types and completion
label. `_record_list()` applies the common list behavior and renders the shared
template.

| Category | Configuration key | Request types |
| --- | --- | --- |
| Activation | `activation` | `activation` |
| Reactivation | `reactivation` | `reactivation` |
| Reconnection | `reconnection` | `reconnection` |
| Change Plan | `change_plan` | `upgrade`, `downgrade` |
| Disconnection | `disconnection` | `disconnection` |

The public `activation_list` name refers to a view/URL name. It does not mean
the view automatically loads `activation_list.html`. The explicit `render()`
call determines the active template. Removed category HTML files were unused
legacy copies; do not restore them as parallel sources of truth.

```mermaid
flowchart TD
    A["Open a Records category"] --> B["records/urls.py selects its view"]
    B --> C{"Category"}
    C -->|Activation| D["Activation settings in LISTS"]
    C -->|Another category| E["That category's settings"]
    D --> F["Shared _record_list()"]
    E --> F
    G[("RequestRecord rows")] --> F
    F --> H["Shared list template"]
    I["Records base and core shell"] --> H
    H --> J["Selected category page"]
```

[Open the Records category flowchart](diagrams/records-list-flow.svg).

### Where to edit

| Change | Active source |
| --- | --- |
| Business route | `config/urls.py`, then `records/urls.py` |
| Public view exports | `records/views/__init__.py` |
| Category labels, types and list orchestration | `records/views/lists.py` |
| Shared category table, filters and actions | `records/templates/records/record_list.html` |
| Date, Local, search filters and pagination | `records/views/filters.py` |
| Category CSV exports | `records/views/exports.py`; shared CSV escaping in `core/utils.py` |
| Requests queue and inline entry | `records/templates/records/request_list.html`, `records/templates/records/includes/_request_entry.html` |
| Create, edit, complete and audit writes | `records/views/requests.py` |
| Form fields and validation | `records/forms.py` |
| Dialog responses, return locations and history presentation | `records/views/dialogs.py` |
| New/Edit popup markup | `records/templates/records/dialogs/_form.html` |
| Details and History markup | `records/templates/records/dialogs/_detail.html` |
| Direct completion POST button shared by queue and Details | `records/templates/records/includes/_complete_action.html` |
| Records dashboard (today, request queue, Activations chart, recent activity) | `records/views/dashboard.py`, `records/templates/records/dashboard.html` |
| Records base and sidebar | `records/templates/records/base.html`, `records/templates/records/_sidebar_nav.html` |
| Dialog behavior, save/refresh, draft protection | `records/static/records/js/requests.js` |
| Inline entry shortcuts and retained choices | `records/static/records/js/request_entry.js` |
| Records-specific styling | `records/static/records/css/requests.css` |
| Stored request data and activity fields | `records/models.py` |

For example, edit `LISTS["activation"]["description"]` to change Activation's
description only. Editing the shared table changes all five category pages.
For a small category-only template addition, the existing `list_route` value
can distinguish `activation_list`. Keep category differences small and explicit.

### Request editing and history

```mermaid
flowchart TD
    A["Open Edit popup"] --> B["Change fields and submit"]
    B --> C{"Form valid?"}
    C -->|No| D["Show errors and retain input"]
    D --> B
    C -->|Yes| E{"Real changes?"}
    E -->|No| F["Keep record and history unchanged"]
    E -->|Yes| G["Save request and activity together"]
    G --> H["Refresh list and counters"]
    I["Preserve filters, scroll and inline draft"] --> H
```

[Open the Records edit flowchart](diagrams/records-edit-flow.svg).

### Direct completion

**Complete** in the queue or Details sends a CSRF-protected POST directly to
`request_complete`. It immediately records the processor/time, saves the status
and activity, then refreshes the list while retaining filters and the inline
draft. It preserves existing remarks. Use Edit request to change remarks first
when needed. The review dialog and its `_complete.html` template are removed.

Keep completion POST-only, permission-checked, transactional and idempotent.
Block repeated button submissions while a save is pending; show failures and
allow retry. The plain POST form must also work without JavaScript. The old
`request_complete_confirm` GET URL remains a compatibility view of Details and
does not modify the request. Optional completion-note POST data from older
clients remains validated server-side, but the current UI has no note/review
step. Do not reintroduce a completion confirmation without a new requirement.

Preserve these existing rules:

- `RequestRecord` is the active request model for all category pages. Old
  `ActivationRecord` and `ReconnectionRecord` models/migrations remain in the
  source; their presence is not permission to delete historical tables.
- Request account/name fields are historical snapshots. Editing a request
  must not rename the shared `Client` or change other requests.
- `created_by`, `processed_by` and `last_updated_by` have different meanings.
  A later remarks edit must not take completion credit from the processor.
- Processing to Completed sets the processor/time. Reopening clears the
  current completion fields while previous history remains.
- Repeated completion must not append a note twice or replace the processor.
- Request edits and audit writes remain in the same transaction. Preserve
  the existing row locks for concurrent writes.
- A valid unchanged save adds no activity and changes no editor/timestamp.
  Equivalent spacing in `ID - Name` does not create an identity change.
- Remarks edits display as comments: actual text above the author, date/time
  aligned to the right, and `Changed: Remarks` in a small footer below.
  Created/Completed remain event entries. Clearing remarks retains the deleted
  comment with a small `cleared` note. Do not show audit Before/After labels.
- Stored audit text is preserved. History presentation must not silently
  rewrite old database entries or use the current remarks as an old comment.
  Historical text that was never captured cannot be reconstructed.
- History shows the latest 50 activities, newest first. Older entries remain
  in storage; the display limit is not a deletion policy.
- Preserve inline Viber drafts, saved entry choices, modal discard prompts,
  filters, sorting, pagination, scroll positions and full-page fallbacks.
- Keep server-side view/add/change permissions, CSRF protection, validated
  return destinations and permission-aware controls.
- Category lists default to today's date when no valid date range is supplied.
  The Requests queue shows outstanding Processing entries regardless of date.

## 5. File structure and pathing rules

### Templates and routes

1. Put app templates under `<app>/templates/<app>/` to avoid filename collisions.
2. Extend the existing module base and shared shell. Do not create a second
   shell under a project-level path that shadows the canonical template.
3. Use `{% url 'activation_list' %}` or `reverse("activation_list")` for Records.
   Records currently uses unnamespaced URL names. Other apps have namespaced
   routes; follow their actual `app_name` and URL configuration.
4. Keep a full-page fallback when extending the current dialog workflow.
5. Preserve element IDs, `data-*` attributes and form names used by JavaScript,
   accessibility attributes, CSRF fields and permission checks.

### Static assets and image sources

Keep source assets under `<app>/static/<app>/`. Reference their logical static
paths, allowing Django's configured storage to resolve production filenames:

```django
{% load static %}
<img src="{% static 'core/img/weavetech_logo.png' %}" alt="WeaveTech Networks, Inc.">
<link rel="stylesheet" href="{% static 'records/css/requests.css' %}">
```

Use URLs relative to the CSS asset for CSS-owned images, for example
`url("../img/example.png")` from a sibling `css/` directory, after creating and
verifying the actual image path. The example filename is illustrative, not an
asset supplied by this project.

Do not embed a developer's Windows drive path, `file://` URL, fixed host/IP,
`../../static/` page traversal or generated fingerprint in a template. Preserve
filename case; a path that works on Windows can fail on a case-sensitive host.
Use existing locally bundled Bootstrap, icons and map assets where available.

| File class | Editing and cleanup rule |
| --- | --- |
| App `static/` source | Edit and track in Git. |
| Generated `staticfiles/` output | Rebuild with `collectstatic`; do not hand-edit or commit. |
| Current hashed files and `.gz` variants | Legitimate build output recreated by static collection. |
| Uploads/attachments | Use the configured storage and owning module's access checks; do not treat them as source assets. |
| Models and migrations | Keep versioned; use reviewed migrations for schema changes. |
| Local secrets, virtual environments, caches and backups | Keep out of source deliverables and Git history. |

The current default file storage is `dbfiles.storage.DBStorage`; static storage
is WhiteNoise's compressed manifest storage. Do not assume every attachment is
just a file under `media/`, change the storage backend during a UI cleanup, or
delete uploaded files without checking their database ownership. Preserve the
effective runtime paths configured by the host.

### Styling and behavior

- Keep module styles scoped to their module or component. Avoid broad selectors
  that accidentally restyle other modules or the shared shell.
- Reuse existing theme variables such as `var(--text)`, `var(--muted)`,
  `var(--accent)` and `var(--card-border)` rather than fixed light/dark colors.
- Preserve the portal's dotted background, saved per-user themes (`notepad`,
  `light`, `dark` in `UserPreference.Theme`), sidebar collapse, account
  controls, logout confirmation and responsive navigation.
- Keep wide tables within their horizontal scroll container and allow long
  comments/names to wrap. Avoid whole-page horizontal overflow.
- Keep full remarks in Details/history/print even when a table preview is short.
- Use generic placeholders and validation examples such as
  `Account ID - Client Name`. Keep actual customer IDs/names out of hardcoded hints, example text and
  frontend fixtures. The shared form hint is `CLIENT_ENTRY_PLACEHOLDER` in
  `records/forms.py`; real saved values still populate the appropriate fields.
- Check the Light, Dark and Notepad themes; include desktop, tablet and narrow
  mobile widths. Preserve keyboard use and print behavior.

## 6. Team workflow and cleanup discipline

1. Start from the latest shared branch/checkout. Inspect `git status` and
   preserve unrelated local work. Use a focused branch for the task.
2. Trace the active route, view, template inheritance/includes, forms and assets.
   Search callers before renaming or removing anything.
3. State the requested behavior and the impact of changing a shared file.
4. Make the smallest coherent change in the owning module. Keep public imports
   and URL names compatible unless the task explicitly changes them.
5. Verify the relevant workflows and shared consumers. Report checks actually
   run, environment limits and any remaining failures.
6. Review the diff and commit the intended source changes together. Update this
   guide when paths, ownership, configuration or behavior changes.

For a deletion, identify the exact path and why it is obsolete. Check template
loader precedence, imports, URLs, includes, dynamic JavaScript references and
database relationships. A filename absent from one search is insufficient.

Never remove migrations, models, uploads, environment configuration or a
teammate's feature as a generic cleanup. The existing cleanup script is limited
to its reviewed manifest and backs up matching files. Do not broaden that
manifest without a fresh review. `.gitignore` does not untrack files already
committed; intended tracked deletions must be included in the shared commit.

Reviewed changes are delivered as Git patches applied with `git am` (see
[README.md](README.md#applying-a-change-on-the-server)); a patch records deletions
and its commit message. A patch ZIP overwrites included files but cannot represent deletions. Include
an exact deletion list and a focused helper or Git patch when removal is part
of the change. Do not distribute a whole virtual environment, runtime database,
credentials, Git metadata, uploads, static build output or local backups as a
source update.

## 7. Validation and deployment

Use the application's virtual environment and a separate test database. The
project uses PostgreSQL and has existing PostgreSQL-specific migrations; an
isolated SQLite test run does not prove the migration graph or concurrency
behavior on PostgreSQL. Never point a test/staging task at the live database.

From the project root, typical checks are:

```powershell
python manage.py check
python manage.py test records inventory it_ticketing technical_schedule core
```

Run additional affected app tests for shared changes. As of 30 November 2026,
`core` has 25 known errors that predate the recent work (see
`inventory-review.md` §8); a change must not add to them. For model changes, inspect
`makemigrations --check --dry-run` results and create/review the intended
migration in development. Rehearse database changes on a separate restored
PostgreSQL database; do not rewrite applied migration files or use `--fake` to
hide an unexplained error. A presentation-only update needs no migration.

Browser checks should cover changed behavior, permissions, error/no-op paths,
dialog and full-page flows, asset loading and the relevant theme/viewport
combinations. Add meaningful regression tests for behavior, not tests that only
repeat implementation details. Avoid unrelated dependency or framework changes.

For deployment, identify the existing service's Python executable, working
directory and configuration. Stop the application process before replacing
running source. Merge only the reviewed update. After CSS/image/JavaScript
changes, rebuild assets using that environment:

```powershell
python manage.py check
python manage.py collectstatic --noinput
```

Use `--clear` only after verifying the effective `STATIC_ROOT` is dedicated
generated output, separate from uploads and source assets. Apply `migrate` only
when the delivered change includes reviewed migrations. Restart the service and
verify the browser. Keep the current host's database, port, storage and secret
configuration intact. Commit source/deletions so teammates receive the same
structure. See the Windows helpers and deployment notes for host operations;
their sample paths and old release details must be checked against the host.

## 8. Handoff checklist

The person or AI delivering a change should provide:

- A plain description of the problem and resulting behavior.
- Exact created, modified and deleted paths, including shared consumers.
- Any database, dependency or environment changes; explicitly say when none.
- Tests/browser checks run and limitations; distinguish earlier reports from
  this task's actual results.
- Installation/rollback steps and any manual deletion step a ZIP cannot apply.
- Updated documentation when another developer would otherwise lose context.

## References

- [Documentation index](README.md)
- [Records dialogs and interaction rules](records-dialogs.md)
- [Permission matrix](permissions-matrix.md)
- [Dashboards](dashboards.md)
- [Technical Schedule](technical-schedule.md)
- [Technical Inventory review](inventory-review.md)
- [Deployment notes from the earlier restructure](technical-guide-v3.md)
- [Django design principles](https://docs.djangoproject.com/en/6.1/misc/design-philosophies/)
- [Django template language](https://docs.djangoproject.com/en/6.1/ref/templates/language/)
- [Django static files](https://docs.djangoproject.com/en/6.1/howto/static-files/)
