from django.urls import path

from . import views

app_name = "chat_monitoring"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("log/", views.log, name="log"),
    path("log/save/", views.row_save, name="row_save"),
    path("log/paste/", views.row_paste, name="row_paste"),
    path("log/<int:pk>/delete/", views.row_delete, name="row_delete"),
    path("reports/", views.report_list, name="report_list"),
    path("reports/<int:pk>/edit/", views.report_edit, name="report_edit"),
    path("reports/export/", views.report_export, name="report_export"),
    path("settings/agents/", views.settings_agents, name="settings_agents"),
    path("settings/locals/", views.settings_locals, name="settings_locals"),
    path("settings/concerns/", views.settings_concerns, name="settings_concerns"),
    path("import/", views.import_workbook_view, name="import_workbook"),
]
