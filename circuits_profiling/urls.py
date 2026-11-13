from django.urls import path
from . import views

app_name = "circuits_profiling"

urlpatterns = [
    path("", views.mainpage, name="mainpage"),
    path("add/<str:circuit_type>/", views.circuit_create, name="circuit_create"),
    path("<str:circuit_type>/<int:pk>/", views.circuit_detail, name="circuit_detail"),
    path("<str:circuit_type>/<int:pk>/field/", views.circuit_field_update, name="circuit_field_update"),
    path("<str:circuit_type>/<int:pk>/attachments/upload/", views.circuit_attachment_upload, name="circuit_attachment_upload"),
    path("<str:circuit_type>/<int:pk>/attachments/<int:attachment_id>/delete/", views.circuit_attachment_delete, name="circuit_attachment_delete"),
    path("<str:circuit_type>/<int:pk>/related/<int:link_id>/delete/", views.circuit_related_link_delete, name="circuit_related_link_delete"),
    path("<str:circuit_type>/<int:pk>/tickets/add/", views.circuit_ticket_create, name="circuit_ticket_create"),
    path("<str:circuit_type>/<int:pk>/tickets/<int:ticket_id>/", views.circuit_ticket_update, name="circuit_ticket_update"),
    path("<str:circuit_type>/<int:pk>/tickets/<int:ticket_id>/view/", views.circuit_ticket_detail, name="circuit_ticket_detail"),
    path("<str:circuit_type>/<int:pk>/tickets/<int:ticket_id>/attachments/<int:attachment_id>/delete/", views.circuit_ticket_attachment_delete, name="circuit_ticket_attachment_delete"),
    path("<str:circuit_type>/<int:pk>/edit/", views.circuit_update, name="circuit_update"),
    path("<str:circuit_type>/<int:pk>/delete/", views.circuit_delete, name="circuit_delete"),
    path("<str:circuit_type>/<int:pk>/status/", views.circuit_toggle_status, name="circuit_toggle_status"),
    path("related-circuits/<str:circuit_type>/search/", views.related_circuit_search, name="related_circuit_search"),
    path("corporate/next-circuit-id/", views.corporate_circuit_id_generate, name="corporate_circuit_id_generate"),
    path("tickets/", views.ticket_list, name="ticket_list"),
    path("tickets/export/", views.ticket_export, name="ticket_export"),
    path("tickets/add/", views.ticket_create, name="ticket_create"),
    path("import/", views.circuit_import, name="circuit_import"),
]
