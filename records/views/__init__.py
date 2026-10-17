"""Public view names are retained for the existing URL configuration."""

from .dashboard import dashboard, settings_page
from .requests import request_list, request_edit, request_complete
from .lists import (
    activation_list,
    reactivation_list,
    reconnection_list,
    change_plan_list,
    disconnection_list,
)
from .exports import (
    activation_export,
    reactivation_export,
    reconnection_export,
    change_plan_export,
    disconnection_export,
)

__all__ = [
    "dashboard",
    "settings_page",
    "request_list",
    "request_edit",
    "request_complete",
    "activation_list",
    "reactivation_list",
    "reconnection_list",
    "change_plan_list",
    "disconnection_list",
    "activation_export",
    "reactivation_export",
    "reconnection_export",
    "change_plan_export",
    "disconnection_export",
]
