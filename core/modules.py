"""Shared module visibility and standard role definitions.

Module read permissions cover every dataset shown in its dashboard and details.
Action permissions are checked separately in the views; hiding a link is not a
permission check. Existing user/group memberships are never changed here.
"""

from django.urls import reverse


MODULES = {
    "records": {
        "app": "records", "label": "Records", "route": "dashboard",
        "icon": "bi-clipboard-check", "entry": "Open records",
        "description": "Manage client requests, activations, and reports",
        "read": ("requestrecord",), "write": ("requestrecord",),
    },
    "schedule": {
        "app": "technical_schedule", "label": "Technical Engineer Schedule",
        "route": "technical_schedule:schedule", "icon": "bi-calendar3-week",
        "entry": "Open schedule", "description": "View monthly shifts, rest days, and leave",
        "read": ("shiftassignment", "staffmember", "team", "shifttype"),
        "write": ("shiftassignment", "staffmember", "team", "shifttype"),
    },
    "inventory": {
        "app": "inventory", "label": "Technical Inventory", "route": "inventory:dashboard",
        "icon": "bi-box-seam", "entry": "Open inventory",
        "description": "Track stockroom releases, returns, equipment stock, and collections",
        # stockunit was added in inventory migration 0011, which also grants it to
        # everyone holding the matching product permission.
        "read": ("product", "stockunit", "equipmentrelease", "collectionrecord"),
        "write": ("product", "stockunit", "equipmentrelease", "collectionrecord"),
    },
    "circuits": {
        "app": "circuits_profiling", "label": "Circuit Profiling",
        "route": "circuits_profiling:mainpage", "icon": "bi-hdd-network",
        "entry": "Open circuits", "description": "Track corporate circuits, locations, and attachments",
        "read": ("corporatecircuit", "transportcircuit", "circuitticket", "circuitattachment", "circuitticketattachment", "circuitrelatedlink"),
        "write": ("corporatecircuit", "transportcircuit", "circuitticket", "circuitattachment", "circuitticketattachment", "circuitrelatedlink"),
    },
    "office_templates": {
        "app": "office_templates",
        "label": "Office Templates",
        "route": "office_templates:template_list",
        "icon": "bi-file-earmark-text",
        "entry": "Open templates",
        "description": "Manage and distribute standard Excel, Word, and PDF templates",
        "read": ("officetemplate",),
        "write": ("officetemplate",),
    },
    "ticketing": {
        "app": "it_ticketing",
        "label": "IT Ticketing",
        "route": "it_ticketing:dashboard",
        "icon": "bi-headset",
        "entry": "Open ticketing",
        "description": "Internal tickets, departments, and support queues",
        "read": ("ticket", "department", "category"),
        "write": ("ticket", "department", "category"),
    },
    "chat_monitoring": {
        "app": "chat_monitoring",
        "label": "Chat Monitoring",
        "route": "chat_monitoring:dashboard",
        "icon": "bi-chat-dots",
        "entry": "Open chat monitoring",
        "description": "Log Facebook chats per CS agent and track concerns by local",
        "read": ("chatreport", "local", "concerntype", "csprofile"),
        "write": ("chatreport", "local", "concerntype", "csprofile"),
    },
}


def module_permissions(key, actions=("view",), models=None):
    module = MODULES[key]
    models = models if models is not None else module["read"]
    return tuple(f"{module['app']}.{action}_{model}" for model in models for action in actions)


def can_access_module(user, key):
    if key == "circuits":
        shared = tuple(model for model in MODULES[key]["read"] if model not in {"corporatecircuit", "transportcircuit"})
        return bool(user.is_authenticated and permitted_circuit_types(user) and user.has_perms(module_permissions(key, models=shared)))
    return bool(user.is_authenticated and user.has_perms(module_permissions(key)))


def permitted_circuit_types(user):
    """Circuit visibility follows model permissions, including direct URL access."""
    if not user.is_authenticated:
        return ()
    return tuple(kind for kind in ("corporate", "transport") if user.has_perm(f"circuits_profiling.view_{kind}circuit"))


def module_for_view(view):
    app = view.__module__.split(".", 1)[0]
    return next((key for key, module in MODULES.items() if module["app"] == app), None)


def module_cards(user, portal_name):
    cards = []
    for key, module in MODULES.items():
        if not can_access_module(user, key):
            continue
        actions = module_permissions(key, ("add", "change", "delete"), module["write"])
        cards.append({
            **module, "key": key, "url": reverse(module["route"]),
            "label": portal_name if key == "records" else module["label"],
            "view_only": not any(user.has_perm(permission) for permission in actions),
        })
    return cards


def standard_roles():
    """CRUD groups use existing model permissions; audit-edit rights are excluded."""
    names = {
        "records": "Records",
        "schedule": "Schedule",
        "inventory": "Inventory",
        "circuits": "Circuits",
        "office_templates": "Office Templates",
        "ticketing": "Ticketing",
        "chat_monitoring": "Chat Monitoring",
    }
    for key, module in MODULES.items():
        read = set(module_permissions(key))
        if key == "ticketing":
            yield f"{names[key]} Viewer", read | {"it_ticketing.add_ticket"}
            yield (
                f"{names[key]} Editor",
                read | set(module_permissions(key, ("add", "change"), ("ticket",))),
            )
            yield (
                f"{names[key]} Manager",
                read | set(module_permissions(key, ("add", "change", "delete"), module["write"])),
            )
            continue
        for level, actions in (("Viewer", ()), ("Editor", ("add", "change")), ("Manager", ("add", "change", "delete"))):
            yield f"{names[key]} {level}", read | set(module_permissions(key, actions, module["write"]))


BUSINESS_ROLE_NAMES = ("Corporate view only", "TSR", "TSR view")


def business_roles():
    """Business roles never include user administration, audit edits or deletion."""
    corporate_models = tuple(model for model in MODULES["circuits"]["read"] if model != "transportcircuit")
    read = set().union(*(set(module_permissions(key)) for key in MODULES))
    edit = set().union(*(set(module_permissions(key, ("add", "change"), module["write"])) for key, module in MODULES.items()))
    yield BUSINESS_ROLE_NAMES[0], set(module_permissions("circuits", models=corporate_models))
    yield BUSINESS_ROLE_NAMES[1], read | edit
    yield BUSINESS_ROLE_NAMES[2], read
