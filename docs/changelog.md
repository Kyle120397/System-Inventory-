# Changelog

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
