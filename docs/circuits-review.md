# Circuit Profiling review — 20 October 2026

Reviewed circuit lists, corporate/transport forms, inline edits, status changes, related circuits, CSV import, tickets, attachments, module access and responsive layouts.

## Changes made

- Added complete module read gating and action-specific Add/Change/Delete checks. Nested form actions check attachment and relationship permissions before saving the parent record.
- Kept Viewer pages readable without exposing edit, import, upload, status-change or delete controls. Added a dedicated read-only ticket page with parent/ticket ownership checks.
- Protected direct circuit/ticket attachment URLs with the owning module's read access. Removed the redundant raw database-file route so uploads use the protected view.
- Made form-wide validation errors visible. Oversized attachment selections now show an error before saving rather than silently discarding excess files.
- Fixed the Remarks inline editor's missing field label, which caused a browser error before the textarea could open. Decorative icons now stay out of control names for assistive technology.
- Rejected malformed selection IDs and ticket circuit IDs without server errors or partial saves.
- Replaced HTML insertion of circuit-search names with text nodes, and rendered map-search popup labels as text. Names containing markup stay literal.
- Fixed ticket-number creation so new tickets no longer briefly share an empty value in the unique ticket-number field. Final numbers retain the existing `TICK-<primary key>` format.
- Prefetched ticket parent circuits to reduce repeated database lookups in the ticket list.
- Removed broad CSS rules that forced the shared shell, every form and every grid row to full width. Added scoped layouts, contained table scrolling, wrapping for long names/files, responsive type buttons and theme-aware pagination.
- Hid the unsupported Transport bandwidth edit control while retaining the displayed value.

## Scope of verification

Automated permission tests exercise Viewer/Editor/Manager boundaries, forged direct submissions, parent ownership, upload downloads, validation, CSRF and existing module workflows. Browser checks cover the selector, shared settings, Records, Schedule, Inventory, circuit lists/details/forms, tickets and attachments at desktop, phone and tablet widths across the existing themes.

Checks use disposable local data. The production PostgreSQL database and Windows service are not accessed. External map tiles and geocoding responses are stubbed during browser verification; local map rendering, popup escaping and editing controls are exercised, while external provider availability is not tested.

The corporate Circuit ID generator continues to suggest the next ID; it is not a reservation service. Changing the existing database's ID uniqueness rules would require a separate review of stored IDs and a migration.
