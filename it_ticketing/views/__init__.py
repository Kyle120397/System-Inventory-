from .dashboard import dashboard
from .settings import (
    category_create,
    category_delete,
    category_update,
    department_create,
    department_delete,
    department_update,
    settings_categories,
    settings_departments,
)
from .tickets import ticket_comment, ticket_create, ticket_detail, ticket_list, ticket_update

__all__ = [
    "dashboard",
    "ticket_list",
    "ticket_create",
    "ticket_detail",
    "ticket_update",
    "ticket_comment",
    "settings_departments",
    "department_create",
    "department_update",
    "department_delete",
    "settings_categories",
    "category_create",
    "category_update",
    "category_delete",
]
