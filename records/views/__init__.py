"""Public view names are retained for the existing URL configuration."""

from .dashboard import dashboard, settings_page
from .exports import (
    activation_export,
    change_plan_export,
    disconnection_export,
    reactivation_export,
    reconnection_export,
)
from .lists import (
    activation_list,
    change_plan_list,
    disconnection_list,
    reactivation_list,
    reconnection_list,
)
from .requests import (
    request_complete,
    request_complete_confirm,
    request_detail,
    request_edit,
    request_list,
    request_new,
)

__all__ = [
    "activation_export",
    "activation_list",
    "change_plan_export",
    "change_plan_list",
    "dashboard",
    "disconnection_export",
    "disconnection_list",
    "reactivation_export",
    "reactivation_list",
    "reconnection_export",
    "reconnection_list",
    "request_complete",
    "request_complete_confirm",
    "request_detail",
    "request_edit",
    "request_list",
    "request_new",
    "settings_page",
]
