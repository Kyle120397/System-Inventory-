# Roles and module access

The supported business roles are:

| Role | Scope | Actions |
| --- | --- | --- |
| Corporate view only | All Corporate circuits, their tickets and attachments | View/download; no Transport or other systems |
| TSR | Records, Schedule, Inventory and Circuit Profiling | View, add and edit; no deletion or user administration |
| TSR view | The same four systems | View/download/export only |

Corporate access is internal access to all Corporate circuit records. It is not
restricted to one customer or company. If customer-specific accounts are needed,
that requires a separate object-level access design.

## Create the roles

```powershell
python manage.py setup_module_roles
```

This now creates the three business roles, not twelve module groups. It does
not assign users or delete existing groups. If a business group already exists,
its permissions are preserved and differences are reported.

To deliberately set the existing three business groups to the definitions above:

```powershell
python manage.py setup_module_roles --sync
```

`--sync` changes permissions on those three groups, including removing extra
permissions. Group memberships and all other groups are retained. Review the
scope above before using it on existing business groups.

The previous twelve module groups can still be created explicitly with
`--legacy` for compatibility. Existing legacy groups remain functional. The
Groups / Roles table in Settings lists the three business roles; the users table
continues to show each user's actual memberships, including legacy groups.

## Assign access

In Django admin, open **Users**, choose a user, select the appropriate business
role under **Groups**, and save. Use **TSR view** for a read-only internal user,
or **Corporate view only** for access to Corporate circuit data only.

Django combines permissions from every assigned group and direct user grant.
When converting an account to view-only, remove its former editor/manager
memberships and direct write permissions. Adding a read-only group does not
cancel another group's write access.

Staff status permits entry to Django admin; it does not grant module access.
Superusers retain full access. None of these business roles grants account,
group or permission administration. Keep administration with trusted accounts.

## Enforcement

The module selector and middleware use the same module access rules. Circuit
Profiling accepts Corporate-only readers when they have the shared ticket and
attachment view permissions. Each typed circuit endpoint then checks the model
View permission, and all writes still require the corresponding action permission.

The global ticket list/search, related circuits, parent-specific pages and
direct upload URLs respect the allowed circuit type. Corporate-only accounts
cannot view Transport circuits, Transport tickets or their uploaded files by
changing a URL. Unowned uploads remain administrator-only.

Settings and password changes remain available without any module assignment.
The gear opens Settings directly and preserves the current module's URL, filters
and selected dates. The logout icon submits a POST immediately.
