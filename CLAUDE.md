# ActivationRecords (repo: System-Inventory-)

Internal operations portal for WeaveTech Networks Inc. (WNI): service activation requests, disconnections, plan changes, circuit profiling, technical scheduling, inventory and office templates, with role-based module access, activity history, dashboards and reports. Another team uses it over VPN. The deployed folder on the server PC is named `Activationrecords`; locally it's usually `System-Inventory-`. Same code.

## Stack
- Python 3.14, Django 6.1, server-rendered templates (MVT), Bootstrap, vanilla JS, Leaflet.js
- PostgreSQL (driver: `psycopg` 3), WhiteNoise for static files, `django-dbfiles`
- Production: Waitress on a Windows server PC on the office LAN (`scripts/windows/start_waitress.ps1`)
- Single settings file: `config/settings.py`; all machine-specific values come from `.env`

## Apps
- `core`: auth, module access (`core.middleware.ModuleAccessMiddleware`), roles, navigation, shared UI
- `records`: activation / disconnection / plan-change records, history and comments
- `circuits_profiling`, `technical_schedule`, `inventory`, `office_templates`

Docs live in `docs/`: `DEVELOPMENT_GUIDE.md`, `technical-guide-v3.md` (deployment), `permissions-matrix.md`, `records-dialogs.md`, `changelog.md`. Read the relevant one before changing permissions or record dialogs.

## Local setup (Windows)
1. `python -m venv venv` then `venv\Scripts\activate` (PowerShell may need `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`)
2. `pip install -r requirements.txt` and, on a PC without PostgreSQL's libpq on PATH, `pip install "psycopg[binary]==3.3.4"`
3. Create `.env` in the project root:
   ```
   DJANGO_SECRET_KEY=<new random key>
   DJANGO_DEBUG=True
   DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
   DB_NAME=activation_records
   DB_USER=activationrecords
   DB_PASSWORD=<local password>
   DB_HOST=127.0.0.1
   DB_PORT=5432
   ```
   Optional: `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_TIME_ZONE` (default Asia/Manila), `PORTAL_NAME`, `STATIC_ROOT`, `MEDIA_ROOT`.
4. The DB role must have LOGIN and own the database (PostgreSQL 15+ blocks table creation in `public` otherwise).
5. `python manage.py migrate` then `python manage.py runserver` (port 8000). PostgreSQL stays on 5432.

Local data comes from a restored server backup (pgAdmin Backup/Restore or `scripts/windows/backup_db.ps1` / `restore_db.ps1`).

## Deploying to the server PC
`git pull`, `python manage.py migrate`, `python manage.py collectstatic --noinput`, then restart Waitress.

## Tests
`python manage.py test` (needs PostgreSQL; migrations are Postgres-specific). Test files: `core/test_*.py`, `records/test_*.py`, `*/tests.py`, `circuits_profiling/tests/`. Keep them; they cover module access, file-download permissions and record history.
Known harness issues: tests that call `response.close()` on file downloads close the DB connection mid-test; a stale `staticfiles/` manifest makes static-URL assertions fail. Delete `staticfiles/` before running tests.

## Rules
- Never point a dev machine at the live database. Never restore a local dump onto the server (local PostgreSQL may be newer).
- Never commit `.env`, database backups (`*.backup`, `*.dump`), `media/`, `staticfiles/` or `venv/`.
- New settings go through `.env` with a safe default in `config/settings.py`, not hardcoded values.
- Every page requires login; preserve `ModuleAccessMiddleware` checks when adding views or media/download URLs.
- Include migrations with model changes; check with `python manage.py makemigrations --check --dry-run`.
- Production runs with `DJANGO_DEBUG` off.
