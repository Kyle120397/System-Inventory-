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
        "read": ("product", "equipmentrelease", "collectionrecord"),
        "write": ("product", "equipmentrelease", "collectionrecord"),
    },
    "circuits": {
        "app": "circuits_profiling", "label": "Circuit Profiling",
        "route": "circuits_profiling:mainpage", "icon": "bi-hdd-network",
        "entry": "Open circuits", "description": "Track corporate circuits, locations, and attachments",
        "read": ("corporatecircuit", "transportcircuit", "circuitticket", "circuitattachment", "circuitticketattachment", "circuitrelatedlink"),
        "write": ("corporatecircuit", "transportcircuit", "circuitticket", "circuitattachment", "circuitticketattachment", "circuitrelatedlink"),
    },
}


def module_permissions(key, actions=("view",), models=None):
    module = MODULES[key]
    models = models if models is not None else module["read"]
    return tuple(f"{module['app']}.{action}_{model}" for model in models for action in actions)


def can_access_module(user, key):
    return bool(user.is_authenticated and user.has_perms(module_permissions(key)))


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
    names = {"records": "Records", "schedule": "Schedule", "inventory": "Inventory", "circuits": "Circuits"}
    for key, module in MODULES.items():
        read = set(module_permissions(key))
        for level, actions in (("Viewer", ()), ("Editor", ("add", "change")), ("Manager", ("add", "change", "delete"))):
            yield f"{names[key]} {level}", read | set(module_permissions(key, actions, module["write"]))
