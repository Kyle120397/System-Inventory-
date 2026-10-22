"""Template tags for rendering the origin module's sidebar inside settings."""

from django import template
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

register = template.Library()


# Maps an app namespace to its sidebar partial. Each module keeps its sidebar
# links in a partial so the settings page can render the same navigation
# without duplicating the link list or leaving the user's module context.
_MODULE_SIDEBAR_TEMPLATES = {
    "records": "records/_sidebar_nav.html",
    "circuits_profiling": "circuits_profiling/_sidebar_nav.html",
    "technical_schedule": "technical_schedule/_sidebar_nav.html",
    "inventory": "inventory/_sidebar_nav.html",
    "office_templates": "office_templates/_sidebar_nav.html",
}


@register.inclusion_tag("core/includes/_module_sidebar.html", takes_context=True)
def render_module_sidebar(context):
    """Render the sidebar of the module the user came from, if any."""
    origin_app = context.get("origin_app")
    template_name = _MODULE_SIDEBAR_TEMPLATES.get(origin_app)
    if not template_name:
        return {"module_links": "", "module_label": context.get("origin_label") or ""}
    # Only known local templates are rendered; their variables are autoescaped.
    module_links = mark_safe(render_to_string(template_name, context.flatten()))
    return {
        "module_links": module_links,
        "module_label": context.get("origin_label") or "",
    }