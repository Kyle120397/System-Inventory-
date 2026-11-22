"""Per-tab, validated return destinations for account settings."""

from urllib.parse import urlsplit

from django.urls import Resolver404, resolve, reverse

from .modules import MODULES, can_access_module, module_for_view


def settings_return(request, candidate):
    fallback = {"url": reverse("landing_page"), "label": "Operations Portal"}
    if not isinstance(candidate, str):
        return fallback
    try:
        parts = urlsplit(candidate)
        if (not candidate.startswith("/") or candidate.startswith("//")
                or parts.scheme or parts.netloc or "\\" in candidate
                or any(ord(char) < 32 for char in candidate)
                or parts.fragment):
            return fallback
        match = resolve(parts.path)
    except (ValueError, Resolver404, TypeError):
        return fallback
    key = module_for_view(match.func)
    module_pages = {
        "records": {"dashboard", "request_list", "activation_list", "reactivation_list", "reconnection_list", "change_plan_list", "disconnection_list"},
        "schedule": {"schedule"},
        "inventory": {"dashboard", "product_list", "release_list", "collection_list", "reports"},
        "circuits": {"mainpage", "circuit_detail", "ticket_list", "circuit_ticket_detail"},
        "office_templates": {"template_list", "landing"},
        "ticketing": {
            "dashboard",
            "ticket_list",
            "ticket_detail",
            "ticket_create",
            "ticket_update",
            "settings_departments",
            "settings_categories",
        },
        "chat_monitoring": {"dashboard", "log", "report_list", "settings_agents", "settings_locals", "settings_concerns", "import_workbook"},
    }
    if key and can_access_module(request.user, key):
        label = "Technical Schedule" if key == "schedule" else MODULES[key]["label"]
        url = candidate if match.url_name in module_pages[key] else reverse(MODULES[key]["route"])
        return {"url": url, "label": label}
    return fallback


def current_settings_return(request):
    if request.resolver_match and request.resolver_match.func.__name__ == "account_settings":
        return settings_return(request, request.POST.get("return_to") or request.GET.get("return_to", ""))
    return settings_return(request, request.get_full_path())
