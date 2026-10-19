# Validation report

## Module access and return navigation — 20 October 2026

Verified the updated source with isolated SQLite databases and disposable preview accounts. No production database or Windows service was accessed.

| Check | Result |
| --- | --- |
| Django tests and system check | 122 tests passed; no system-check issues. |
| Responsive browser layouts | 246 checks passed. All four themes at 390/1440 px across 24 pages; additional light/dark checks at 320/768/1024 px for portal, settings and Circuit pages. |
| Return navigation | Original URLs, filters and months survived settings sections and password saves; separate tabs retained separate destinations. |
| Module roles | Unassigned, Viewer, Editor and superuser behavior verified; unrelated module URLs and uploads were denied. |
| CRUD and nested actions | Server tests covered direct/forged writes, file/link permissions, parent ownership, role composition, CSRF and absent write controls. |
| Circuit browser workflows | Read-only tickets, circuit creation, ID generation, uploads, ticket creation/closing and inline Remarks saves passed. |
| Search rendering | Circuit names and geocoder labels containing markup were rendered as text, without executing it. |
| Browser errors/assets | No unexpected JavaScript errors or failed local pages/assets. |
| Static collection | 173 source assets collected with valid hashed entries for updated styles/scripts. |

Browser checks used headless Chromium. External map tiles and geocoding responses were stubbed; provider availability and a production PostgreSQL migration run were not part of this UI/permissions patch. No model or schema migration files changed.

## Account and Requests touch-ups — 20 October 2026

Validated the updated source using isolated SQLite databases and disposable browser preview data. The production PostgreSQL database and Windows service were not accessed.

| Check | Result |
| --- | --- |
| Django application suite | 90 tests passed; system check reported no issues. |
| Browser layout/theme/viewports | 64 checks passed across four themes and desktop/mobile. |
| Account menu | Portal and module menus remained within the viewport, clickable outside the sidebar, and keyboard accessible. |
| Personal settings | Appearance saved across modules; current-password validation and successful password changes worked while retaining the current session. |
| Inline Requests | Creation, validation, retained choices, cleared next-client fields, Ctrl + Enter, and field focus passed. |
| Queue dialogs | Existing actions worked; an unfinished inline form survived a queued edit and refresh. |
| Access checks | Tests covered forged target-user IDs, denied Records creation, CSRF, permission-checked user/group tables and existing endpoint protections. |
| Browser errors | No JavaScript errors or failed page/static-asset requests. |
| Production-style static collection | 173 source assets collected; new/updated assets had valid hashed manifest entries. |

## Original restructure verification

Validated on 18 October 2026, Manila time, using the supplied source snapshot and synthetic data. The live Windows application, its database, and its service were not changed.

| Check | Result |
| --- | --- |
| Original records/inventory/schedule regression suite | 31 tests passed after the restructure. |
| Expanded suite: core, records, inventory, technical schedule, circuits | 48 tests passed, including all original tests. |
| Fresh historical migration graph | Applied successfully on disposable PostgreSQL. |
| Upgrade from the supplied inventory `0005` to new `0006` | Passed with sampled historical rows unchanged. |
| Credentials, groups, permissions, preference IDs, request identity snapshots, inventory data, schedule assignments | Retained in the synthetic upgrade check. |
| `makemigrations --check --dry-run` after upgrade | No changes detected. |
| Django system checks | No issues. |
| Shared/new Python view and test lint checks | No undefined or unused-name errors. |
| Python source parsing | Passed. |
| Production static manifest / WhiteNoise collection | Passed, including local Bootstrap, icon fonts, Leaflet CSS/JS and marker images. |
| Template static asset references | No missing source assets. |
| Historical migration file comparison | No content changes to any supplied application migration. |
| Protected uploads | Authenticated download works with DEBUG both False and True; signed-out access redirects; traversal, directories and symlink escape rejected; active content downloads as an attachment. |
| Existing URLs and theme storage | Legacy authentication/theme aliases work; account theme persists across the selector and all four modules. |
| Browser smoke checks | Login, selector, records, inventory, circuit detail, and schedule opened with no JavaScript errors or failed local asset requests. |
| Responsive shell | Logout inside a 900 px and a 500 px-high viewport; collapsed navigation icons retained; 390 px-wide schedule contained within the viewport. |
| Theme/browser check | Dark theme saved through the authenticated endpoint and applied after opening another module. |
| Working-copy repository cleanup | Runtime media/static output untracked; supplied stash removed; whitespace check passed. |

The automated checks ran with Python 3.12.14, the archive's Django 6.1 package, Psycopg 3.3.4, WhiteNoise 6.12.0, and a disposable PostgreSQL 18.6 engine through PGlite 0.5.10. The browser checks used Chromium on Linux. Test databases, generated assets, screenshots, and test harnesses are not part of the source ZIP.

The PostgreSQL migration path was exercised without substituting SQLite or skipping the supplied PostgreSQL-specific SQL. PGlite is an embedded PostgreSQL environment, so this is not a rehearsal of the live Windows PostgreSQL installation or its concurrency/service configuration.

No production dump was included. Before cutover, perform the staging restore and checks in `technical-guide-v3.md` with the actual production dump, upload copy, service Python, and Windows PostgreSQL tools. The PowerShell helpers were reviewed and packaged with Windows line endings; they could not be executed on Windows here. Map tile/geocoding internet services were excluded from the local browser smoke check.
