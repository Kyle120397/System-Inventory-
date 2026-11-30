# Permissions matrix

Effective access after the navigation and module-permissions update. The same module read set controls selector cards, direct module URLs and the owning module's uploads. Action permissions are checked separately; hiding a button is not an access check.

| Area / action | Effective requirement |
| --- | --- |
| Operations Portal | Login; renders only assigned modules |
| Login | Public Django login form |
| Logout | Authenticated session, POST and CSRF |
| Own Appearance/Password settings | Login; independent of module access |
| Save own theme | Login, POST and CSRF; updates only the signed-in account |
| Change own password | Login, POST and CSRF; current password and configured validators |
| Settings user/group overview | `auth.view_user` / `auth.view_group`, checked separately |
| Records workspace, lists, history and CSV exports | `records.view_requestrecord` |
| Create request | Records read access + `records.add_requestrecord` |
| Edit/complete request | Records read access + `records.change_requestrecord`; writes require POST and CSRF |
| Schedule view/export | View permissions for Shift Assignment, Staff Member, Team and Shift Type |
| Fill/save/clear schedule shifts | Schedule read access + `technical_schedule.change_shiftassignment` |
| Rename/reorder/soft-remove/restore staff | Schedule editing access + `technical_schedule.change_staffmember` |
| Add/restore staff via Add member | Above + `technical_schedule.add_staffmember` |
| Rename team headings in schedule save | Schedule editing access + `technical_schedule.change_team` |
| Inventory dashboards, lists, product pages, reports and CSV exports | View permissions for Product, Stock Unit, Equipment Release and Collection Record |
| Create/edit inventory records | Inventory read access + the corresponding model's Add/Change permission |
| Add units (bulk, or with a new product) | Inventory read access + `inventory.add_stockunit` (the new-product form also needs `add_product`) |
| Edit a unit (status, remarks, serial, MAC) | Inventory read access + `inventory.change_stockunit` |
| Finish a product's physical count | Inventory read access + `inventory.change_product`, POST and CSRF |
| Release a unit / take back a customer unit | Inventory read access + `inventory.add_equipmentrelease` (or `change_` when editing); unit statuses change with the release |
| Record return | Inventory read access + `inventory.change_equipmentrelease`, plus `inventory.change_stockunit` when the release has a unit |
| Unit page, Trace a unit, unit picker search | Inventory read access |
| Delete a stock Product | Inventory read access + `inventory.delete_product`; refused while the product has units |
| Circuit workspace, lists, details, ticket lists/search and related-circuit search | View permissions for Corporate Circuit, Transport Circuit, Circuit Ticket, Circuit Attachment, Circuit Ticket Attachment and Circuit Related Link |
| Create/edit/inline-edit/status-change circuit | Circuit read access + the relevant circuit model's Add/Change permission |
| Delete circuit | Circuit read access + the relevant circuit model's Delete permission |
| Import CSV | Circuit read access + the target circuit model's Add permission, POST and CSRF |
| Generate corporate ID suggestion | Circuit read access + Corporate Circuit Add permission, AJAX POST and CSRF |
| Create ticket | Circuit read access + Circuit Ticket Add permission |
| Edit/close/reopen ticket | Circuit read access + Circuit Ticket Change permission |
| Add circuit attachments | Circuit Change + Circuit Attachment Add; initial circuit creation instead requires Circuit Add + Attachment Add |
| Delete circuit attachments | Circuit Change + Circuit Attachment Delete; parent ownership is checked |
| Add ticket attachments | Ticket Add/Change as appropriate + Circuit Ticket Attachment Add |
| Delete ticket attachments | Ticket Change + Circuit Ticket Attachment Delete; ticket/circuit ownership is checked |
| Add/remove related link | Parent circuit Add/Change + Circuit Related Link Add/Delete as appropriate |
| Download a module upload directly | Login + complete read access to its owning module; known parent must exist |
| Recover unassigned/orphaned uploads | Superuser; valid path under the configured storage |
| IT Ticketing dashboard, ticket lists and details | `it_ticketing.view_ticket` (viewers see own tickets; editors/managers see all) |
| Create ticket | Ticketing read access + `it_ticketing.add_ticket` |
| Edit ticket / change properties | Ticketing read access + `it_ticketing.change_ticket` |
| Departments and categories | `it_ticketing.change_department` (managers; TSR has add/change on settings models) |
| Delete department or category | Matching delete permission |
| Chat Monitoring dashboard, reports list and Excel export | `chat_monitoring.view_chatreport` plus read access to all four module models |
| Log, edit or delete chats in the grid | `chat_monitoring.add_chatreport` (+ `change_chatreport` to edit/delete); the agent is always the logged-in user, and agents only touch their own rows unless they hold `change_csprofile` |
| CS accounts, locals, concerns | `change_csprofile` / `change_local` / `change_concerntype`; creating a login also needs `auth.add_user` |
| Import Excel workbook | `add_chatreport` + `change_csprofile`, POST + CSRF |
| Django admin | Staff login plus Django's own model permissions; superusers have full access |

`python manage.py setup_module_roles` creates the business groups (Corporate view only, TSR and TSR view); `--legacy` creates the older per-module Viewer / Editor / Manager groups instead. Assign groups in Django admin → Users → Groups. Each module's required read and write permission sets are in `core/modules.py` (`MODULES[...]["read"]` / `["write"]`). Technical Inventory's Add stock deliveries (`StockDelivery`) use the stock-unit permissions, so no extra grant is needed.

Groups and direct grants are additive. A Viewer group does not cancel another group's edit permissions. Existing accounts and group memberships are preserved; ordinary users must have their intended module read set before the updated application restarts.
