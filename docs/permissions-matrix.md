# Permissions matrix

This records the supplied ZIP's effective view checks, preserved by the restructure. Moving a view or sidebar item does not grant or revoke a permission. Hiding a button is not an access check.

| Area / action | Effective requirement |
| --- | --- |
| System selector | Login |
| Login | Public login form; Django authentication |
| Logout | Login/session semantics, POST and CSRF |
| Save own theme | Login, POST and CSRF; only the current user's preference is updated |
| Download any upload | Login; valid file under `MEDIA_ROOT` |
| Records dashboard and Settings page | Login + `records.view_requestrecord` |
| Record category lists and CSV exports | Login + `records.view_requestrecord` |
| Requests page | Login + `records.view_requestrecord` |
| Create request | Above + `records.add_requestrecord` |
| Edit request | Login + `records.change_requestrecord` |
| Complete request | Login + `records.change_requestrecord`, POST and CSRF |
| User table in Settings | `auth.view_user`, in addition to page access |
| Group table in Settings | `auth.view_group`, in addition to page access |
| Circuit lists, detail, create/edit, inline edit, attachment upload/delete, related-link search/delete | Login; existing object/type/ownership validation remains |
| Circuit deletion | Login + `circuits_profiling.delete_corporatecircuit` or `delete_transportcircuit` for that circuit type |
| Circuit CSV import | Login + `circuits_profiling.add_corporatecircuit` or `add_transportcircuit` for that circuit type, POST and CSRF |
| Corporate circuit ID preview | Login; existing AJAX POST behavior |
| Circuit ticket list/create/edit/close/reopen and attachment deletion | Login; existing ticket/circuit ownership validation remains |
| Inventory dashboards, stock, release/collection forms, reports, exports and product deletion | Login; existing POST/confirmation behavior remains |
| View/export monthly technical schedule | Login |
| Save schedule, rename/add/remove/restore/reorder staff rows | Login + superuser or `technical_schedule.change_shiftassignment`, POST and CSRF |
| Django admin | Existing Django staff/model permissions |

The ZIP's dashboard and Settings checks include `records.view_requestrecord`; this matrix reflects those actual checks and their supplied regression tests. Circuits and inventory deliberately retain their current broader authenticated access. This release does not introduce a new role scheme or tighten those modules during a file restructure.

Existing `records` content types, permission codenames, groups, user memberships, and preference ownership are retained because no business model is moved into `core`.
