# Technical guide v3

Applies to the supplied `ActivationRecords (2).zip` refactored on 18 October 2026, Manila time. This is a source and application-layout change for the existing single-host LAN installation.

## 1. Identify the running application

The earlier deployment notes report Python 3.14.7 and Django 6.1. The supplied requirements pin Django 6.1, but the archive's bundled Windows virtual environment does not contain every listed server package. Inspect the live service instead of assuming its executable path or installed dependencies.

```powershell
nssm get ActivationRecords Application
nssm get ActivationRecords AppDirectory
nssm get ActivationRecords AppParameters
```

Use the actual service name if it has changed. Run the service's Python executable with `--version` and `-m pip freeze` to record its environment before changing anything. Keep that inventory with the deployment backup. The supplied requirements retain their existing version pins and now request the Psycopg binary extra, which matches the binary driver included in the supplied Windows environment.

Changing a browser hostname for LAN access does not move the host or database. A later platform rename can use `PORTAL_NAME`, the allowed hostnames, DNS/hosts configuration, and service paths; it does not require renaming Django apps, database tables, or existing permission codenames.

## 2. Back up the application and runtime data

Save the current code, `.env`, service configuration, and dependency inventory. Record the effective upload path; a relative `MEDIA_ROOT` resolves from `manage.py`'s directory.

The backup helper loads the same `.env` and Django database settings as the application. Pass the actual service Python and the directory containing the installed PostgreSQL utilities:

```powershell
.\scripts\windows\backup_db.ps1 -Python 'C:\path\to\venv\Scripts\python.exe' -PgBin 'C:\Program Files\PostgreSQL\18\bin' -OutputDirectory 'D:\OperationsBackups'
```

The PostgreSQL path above is an example; use the installed tools appropriate to the server. The helper writes a custom-format database dump to a temporary filename and renames it after success. It restores any previous `PGPASSWORD` value on exit and does not put the password into command-line arguments.

Back up the entire effective `MEDIA_ROOT` separately. It contains attachments and screenshots referenced by database rows. Include it in scheduled host backups. Pause writes while taking the paired database/upload backup when a consistent set is required. `staticfiles` can be rebuilt with `collectstatic`; it is not the upload backup.

## 3. Restore into staging first

Create a separate code directory and a separate upload directory. Use the new source tree, copy the host configuration into that staging tree, and set its `MEDIA_ROOT` to the staging upload copy. Keep the live service pointed at the live tree.

```powershell
.\scripts\windows\restore_db.ps1 -BackupFile 'D:\OperationsBackups\database_TIMESTAMP.dump' -DatabaseName activationrecords_restore -Python 'C:\path\to\venv\Scripts\python.exe' -PgBin 'C:\Program Files\PostgreSQL\18\bin'
```

This helper creates a new database and refuses to use the configured live database name. It also refuses an already-existing target through `createdb`; it never drops or cleans a database. The configured role needs permission to create the staging database. A failed restore leaves the new target available for inspection. The database role's login/password is server configuration and must already exist on a new host; the application users, groups, permissions, and preferences are in the database dump.

Set `DB_NAME=activationrecords_restore` **in the staging copy only**, then run the README checks and migrations. Never use `--fake` to dismiss an unexplained migration error. Do not run `makemigrations` as a deployment step to invent changes on the host; `makemigrations --check --dry-run` is a consistency check.

For migration smoke checks, compare counts and sample values before/after: users and group memberships; request identity snapshots and Processed By; saved themes; locals; circuits and attachment links; stock and releases; collections; and schedule assignments. Confirm uploads open after login and redirect to login in a signed-out browser.

## 4. What changes in the database

The only new migration is `inventory.0006_alter_equipmentrelease_endorsed_to_and_more`. It aligns the `endorsed_to` help text and the capitalization of the `remarks` help text with the existing models. It does not move models, change table names, rewrite records, or alter equipment quantities.

All earlier migrations are retained. The supplied circuit migration `0015` uses PostgreSQL-specific SQL, so use PostgreSQL for a deployment rehearsal. The existing inventory `0005` is also unchanged: if a host has not reached that migration, its pre-existing removal of the old stock-movement model/return fields must be reviewed during the staging rehearsal. The new restructure does not introduce those older operations.

`Local` and `UserPreference` remain in `records`. A future move needs a separately designed state-only migration and a rehearsal against a restored production dump, including content types, permissions, and table mappings. It is unnecessary for this shared-shell refactor.

## 5. Deploy the code tree

Use a clean code tree so the old monolithic view files and duplicate templates do not remain next to the new packages. Retain the live `.env` and point `MEDIA_ROOT` at the existing uploads or a verified copy. Do not replace them with blank example values. The ZIP contains source only, excluding `.git`, virtual environments, uploads, collected assets, and backups.

For a new virtual environment, use the intended Python version, then install `requirements.txt`. For an existing environment, use the exact executable identified from the service. When moving directories, recreate the virtual environment rather than copying an installed environment to an unrelated path.

Run the checks in the README against staging. For live cutover, stop the service, take the final backup, switch to the tested code/configuration, run `migrate` and `collectstatic --noinput`, and restart. Keep the old code and final backup until the application and attachments are verified. Avoid continuing to run the old process while replacing its code and static assets.

No automatic service configuration change is made by this package. The optional launcher works relative to its own location:

```powershell
.\scripts\windows\start_waitress.ps1 -Python 'C:\path\to\venv\Scripts\python.exe' -Bind 0.0.0.0 -Port 8000 -Threads 8
```

Keep the current host's bind address/port when using it. When running through NSSM, configure the service executable, parameters, working directory, and logging to match the chosen launcher. There is no browser-side need to move the database.

## 6. Configuration and files

| Setting | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required; preserve the existing host value on upgrade. |
| `DJANGO_DEBUG` | Defaults to `False`; explicitly set `False` in the live host's `.env`. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated names/IPs used to access this host. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Optional trusted origins with scheme and port. |
| `DJANGO_TIME_ZONE` | Defaults to `Asia/Manila`. |
| `PORTAL_NAME` | Shared platform name for login, records shell, selector, and page titles. |
| `DB_*` | Existing PostgreSQL connection configuration. |
| `MEDIA_ROOT` | Upload path; absolute or relative to the project root. |
| `STATIC_ROOT` | Generated `collectstatic` output path. |

There is still one `config/settings.py`. Runtime directories are ignored by Git. The shared `core` static files contain Bootstrap 5.3.8, Bootstrap Icons 1.11.3 (including fonts), and Leaflet 1.9.4 (including marker images and licenses). Maps still use external tile/geocoding services; local Leaflet assets do not make map imagery available offline.

Manifest-based static URLs replace manual asset version bumps. Run `collectstatic` with the production settings after code updates. Restart the server and load a fresh page so the browser receives the new shared asset URLs.

Uploads use `/media/...` URLs through `core.views.protected_media` in both DEBUG modes. Login is required, file paths are constrained to `MEDIA_ROOT`, directory/traversal requests are rejected, and upload responses use private/no-store caching. Raster images and PDFs can display inline; other file types download as attachments. Do not configure a web server to expose the same media directory publicly, as that would bypass the Django login view.

## 7. Source control cleanup

The extracted working repository was cleaned by untracking `media/` and `staticfiles/` and dropping the supplied stash. The delivered source ZIP omits Git metadata. To apply that cleanup to the existing host's own repository, review its current state and perform the corresponding source-control operations there:

```powershell
git status
git rm -r --cached --ignore-unmatch media staticfiles
git stash list
```

Remove only the obsolete stash from the supplied snapshot if it is still present; its original object ID was `2f9101f81c079baa3444211761d3a37a219619e8`. Use its current `stash@{N}` selector after matching the ID with `git stash list --format='%gd %H %s'`. A stash created later on the host is a different item. `--cached` keeps the upload/static files on disk. The new `.gitattributes` standardizes text files and Windows script line endings. No branch, commit, or remote repository is rewritten by this package.

## 8. Finding code quickly

| Task | File / search label |
| --- | --- |
| Shared sidebar, user panel, logout, CSS/JS includes | `core/templates/core/base_app.html` |
| One module's navigation | That module's `templates/.../base.html` |
| Login, selector, theme save, protected uploads | `core/views.py` and `core/urls.py` |
| Existing access helper rules | `core/permissions.py` |
| CSV formula escaping | `core/utils.py` → `csv_safe` |
| Category labels, common list behavior | `records/views/lists.py` and `records/templates/records/record_list.html` |
| Request workflow and audit attribution | `records/views/requests.py` |
| Circuit CRUD, attachments, tickets, CSV import | Corresponding files under `circuits_profiling/views/` |
| Schedule name inputs | `schedule.html` → `Names Edit` |
| Schedule row controls | `Add Staff Row` / `Move and Remove Rows` |
| Schedule shifts and save bar | `Shift Cells and Dropdowns` / `Save and Cancel Buttons` |

Schedule staff names, team names, and assignments are database content. The comments identify the rendering/editing controls; changing comments does not change saved staff data.

## 9. Rollback

Keep the pre-upgrade code, dependencies, `.env`, and paired database/upload backup. If the cutover fails, stop the new process and return the service paths to the previous tested code. For this release's metadata-only `0006`, there is no business data conversion to undo. If any older migrations were applied during the same deployment, rehearse the rollback separately and restore the paired backup when needed; do not assume those older operations are reversible without data loss.

Before opening the service again, confirm its configured database and upload path are the intended matching set. See the changelog for checks performed on this package and the checks still required on the actual Windows host.
