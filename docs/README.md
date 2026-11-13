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
| [Records dialogs](records-dialogs.md) | Inline entry, dialogs, request history and workflow behavior. |
| [Roles and access](roles-and-access.md) | Shared module access and role setup. |
| [Permission matrix](permissions-matrix.md) | Action and read-access rules. |
| [Ticketing email](ticketing-email.md) | Local Mailpit inbox used by IT Ticketing. |
| [Schedule quick fill](schedule-quick-fill.md) | Schedule date ranges and rest-day behavior. |
| [Circuit review](circuits-review.md) | Circuit-specific findings and rationale. |
| [Changelog](changelog.md) | Reviewed changes by release/date. |
| [Earlier deployment guide](technical-guide-v3.md) | Staging, backup and deployment guidance; check dated release assumptions against current source. |
| [Validation report](validation-report.md), [cleanup validation](cleanup-validation.md) | Historical check results and environment limits for their stated packages. |

The checkout and latest agreed requirements determine what should run. Older
installation examples, filenames and test counts describe their own releases;
do not use them to revert newer code or claim tests passed for a new change.
