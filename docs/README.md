# ActivationRecords documentation

**Start with [the development and AI handoff guide](DEVELOPMENT_GUIDE.md)** before
asking a teammate or AI to modify the application. It contains the current file
map, recommended modular/reusable style, architecture and Records flowcharts,
pathing rules, preserved behavior and a copyable AI task brief.

An AI may not automatically read this directory. Explicitly tell it to read the
guide and supply the current checkout. Keep the guide updated as reviewed work
changes the architecture.

| Document | Use |
| --- | --- |
| [Development and AI handoff guide](DEVELOPMENT_GUIDE.md) | Architecture, active source locations, coding and collaboration rules. |
| [Changelog](changelog.md) | Reviewed changes by date, newest first, with deploy steps. |
| [Dashboards](dashboards.md) | Dashboard rules (information only), what each module shows, the shared chart. |
| [Records dialogs](records-dialogs.md) | Inline entry, dialogs, request history and workflow behavior. |
| [Technical Inventory review](inventory-review.md) | Inventory findings, decisions, stock units, products, Excel import. |
| [Technical Schedule](technical-schedule.md) | Month / Week / Edit pages, shift types, custom shifts, Fill and leave. |
| [Permission matrix](permissions-matrix.md) | Action and read-access rules. |
| [Ticketing email](ticketing-email.md) | Local Mailpit inbox used by IT Ticketing. |
| [Earlier deployment guide](technical-guide-v3.md) | Staging, backup and deployment guidance from October 2026; check its release details against current source. |

The checkout and latest agreed requirements determine what should run. Older
installation examples, filenames and test counts describe their own releases;
do not use them to revert newer code or claim tests passed for a new change.

## Applying a change on the server

Reviewed changes arrive as Git patches (`*.patch`). On the server PC, in the project
folder with the virtual environment active:

```powershell
git am change.patch                     # applies and commits it
python manage.py migrate                # only when the changelog says so
python manage.py collectstatic --noinput
Restart-Service ActivationRecords
```

If `git am` stops, run `git am --abort` (nothing is changed) and send the current
code: `git archive -o WNI_Portal.zip HEAD` (tracked files only, no `venv` or `.env`).
