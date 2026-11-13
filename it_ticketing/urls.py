from django.urls import path

from . import views

app_name = "it_ticketing"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("tickets/", views.ticket_list, name="ticket_list"),
    path("tickets/new/", views.ticket_create, name="ticket_create"),
    path("tickets/<int:pk>/", views.ticket_detail, name="ticket_detail"),
    path("tickets/<int:pk>/edit/", views.ticket_update, name="ticket_update"),
    path("tickets/<int:pk>/comment/", views.ticket_comment, name="ticket_comment"),
    path("settings/departments/", views.settings_departments, name="settings_departments"),
    path("settings/departments/new/", views.department_create, name="department_create"),
    path("settings/departments/<int:pk>/edit/", views.department_update, name="department_update"),
    path("settings/departments/<int:pk>/delete/", views.department_delete, name="department_delete"),
    path("settings/categories/", views.settings_categories, name="settings_categories"),
    path("settings/categories/new/", views.category_create, name="category_create"),
    path("settings/categories/<int:pk>/edit/", views.category_update, name="category_update"),
    path("settings/categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
]
