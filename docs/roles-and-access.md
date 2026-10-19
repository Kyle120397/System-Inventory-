# Module roles and Django permissions

The portal uses Django's existing user, group and model-permission tables. No new user model or business-data migration is required.

## CRUD in Django

| Operation | Django permission | Meaning |
| --- | --- | --- |
| Create | Add | Create a new record |
| Read | View | Open lists, details and permitted downloads/exports |
| Update | Change | Edit records and perform permitted status changes |
| Delete | Delete | Delete records where the application exposes that action |

Permissions belong to models, such as Corporate Circuit or Product. The website now checks those permissions in its views; Django admin also checks them independently.

## Standard groups

From the project folder, using the application's Python environment:

```powershell
python manage.py setup_module_roles
```

This creates the following groups:

| Module | Read only | Add and edit | Add, edit and delete |
| --- | --- | --- | --- |
| Records | Records Viewer | Records Editor | Records Manager |
| Technical Schedule | Schedule Viewer | Schedule Editor | Schedule Manager |
| Technical Inventory | Inventory Viewer | Inventory Editor | Inventory Manager |
| Circuit Profiling | Circuits Viewer | Circuits Editor | Circuits Manager |

Editor and Manager groups include the module's View permissions. Records roles do not grant the ability to edit audit history, account preferences or users. Schedule editing includes filling/clearing shifts; changing staff names or positions needs the staff Change permission. Soft-removing a staff row changes its active status and preserves its history.

The command creates missing groups and their permissions. It does not assign users, change existing memberships, make anyone Staff/Superuser, or overwrite existing groups. If a group with the same name already exists, its permissions are preserved and missing standard permissions are reported for review.

## Give User X read-only access to Circuit Profiling

1. Sign in to **Django admin** at `/admin/` with a trusted administrator/superuser account.
2. Open **Authentication and Authorization → Users** and select User X.
3. In **Groups**, add **Circuits Viewer** to the selected groups.
4. If this account must have only Circuits access, review and remove unrelated module groups and direct user permissions. Permissions from all groups and direct grants are combined.
5. Save, then verify with that ordinary account. Its selector should show only Circuit Profiling with a **View only** badge. It can open circuits, tickets and their attachments but cannot create/edit records, change status, upload/delete files, import CSV or remove related links.

For editing, assign **Circuits Editor** instead. **Circuits Manager** additionally grants Delete permissions, including attachment and related-link removal. Existing features that intentionally have no delete button do not gain a new button simply because the permission exists.

**Staff status** allows entry to the Django admin site. It does not grant module data access by itself. Normal website users do not need Staff status. **Superuser status** grants full access and overrides ordinary role restrictions; use a separate ordinary account when testing Viewer restrictions.

Role assignment should be performed by trusted administrators. Module groups do not grant user/group administration permissions. The account-settings Users and access section remains an overview, while changes are made in Django admin.

## What the selector and URLs enforce

- The selector renders only modules for which the account has the complete module read set.
- Opening a hidden module's URL, API action, export or upload directly returns Access unavailable/403.
- Personal Appearance and Password settings remain available even when no modules are assigned.
- Authorized Viewers may download their module's attachments and use its read-only exports.
- Uploaded files are checked against their owning module. Unassigned or orphaned uploads are available only to superusers for recovery.
- Permission changes take effect on the next request. Refresh the page to update visible navigation and controls.

Module read sets match the information shown in each workspace:

| Module | Required View permissions |
| --- | --- |
| Records | Request Record |
| Schedule | Shift Assignment, Staff Member, Team, Shift Type |
| Inventory | Product, Equipment Release, Collection Record |
| Circuits | Corporate Circuit, Transport Circuit, Circuit Ticket, Circuit Attachment, Circuit Ticket Attachment, Circuit Related Link |

Assigning a standard group supplies the complete set. Giving only one Change permission does not grant the module's base read access.

## Rollout order

Assign ordinary users their intended module groups before restarting the updated application. Accounts without a matching read set will see **No modules assigned**. Superusers retain access without a new group assignment.

If Waitress is running the previous code without automatic reload, you can copy the update, create the groups with the command, assign them through the existing admin site, collect static files, and then restart. Alternatively, complete the role assignments during a planned maintenance window using the administrator account.
