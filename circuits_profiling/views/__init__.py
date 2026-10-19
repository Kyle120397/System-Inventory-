"""Public views: URL names and callable names stay unchanged."""

from .circuits import (
    mainpage,
    circuit_create,
    circuit_update,
    circuit_detail,
    circuit_field_update,
    related_circuit_search,
    circuit_related_link_delete,
    circuit_delete,
    circuit_toggle_status,
    corporate_circuit_id_generate,
    circuit_tickets_json,
)
from .attachments import (
    circuit_attachment_upload,
    circuit_attachment_delete,
    circuit_ticket_attachment_delete,
)
from .tickets import circuit_ticket_create, circuit_ticket_update, ticket_list, ticket_create
from .imports import circuit_import

__all__ = [
    "mainpage",
    "circuit_create",
    "circuit_update",
    "circuit_detail",
    "circuit_field_update",
    "related_circuit_search",
    "circuit_related_link_delete",
    "circuit_delete",
    "circuit_toggle_status",
    "corporate_circuit_id_generate",
    "circuit_attachment_upload",
    "circuit_attachment_delete",
    "circuit_ticket_attachment_delete",
    "circuit_ticket_create",
    "circuit_ticket_update",
    "ticket_list",
    "ticket_create",
    "circuit_import",
    "circuit_tickets_json",
]