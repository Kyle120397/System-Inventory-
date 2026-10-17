# Validation report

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
