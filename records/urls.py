from django.urls import path
from . import views


urlpatterns = [

    # Dashboard
    path(
        "",
        views.dashboard,
        name="dashboard"
    ),

    # Requests
    path("requests/new/", views.request_new, name="request_new"),
    path("requests/<int:pk>/", views.request_detail, name="request_detail"),
    path("requests/<int:pk>/complete/confirm/", views.request_complete_confirm,
         name="request_complete_confirm"),
    path(
        "requests/",
        views.request_list,
        name="request_list"
    ),

    path(
        "requests/<int:pk>/edit/",
        views.request_edit,
        name="request_edit"
    ),

    # Record Lists
    path(
        "activation/",
        views.activation_list,
        name="activation_list"
    ),

    path(
        "activation/export/",
        views.activation_export,
        name="activation_export"
    ),

    path(
        "reactivation/",
        views.reactivation_list,
        name="reactivation_list"
    ),
    path(
        "reactivation/export/",
        views.reactivation_export,
        name="reactivation_export"
    ),

    path(
        "reconnection/",
        views.reconnection_list,
        name="reconnection_list"
    ),
    path(
        "reconnection/export/",
        views.reconnection_export,
        name="reconnection_export"
    ),
    path(
        "change-plan/",
        views.change_plan_list,
        name="change_plan_list"
    ),
    path(
        "change-plan/export/",
        views.change_plan_export,
        name="change_plan_export"
    ),
    path(
        "disconnection/",
        views.disconnection_list,
        name="disconnection_list"
    ),
    path(
        "disconnection/export/",
        views.disconnection_export,
        name="disconnection_export"
    ),
    path(
        "settings/",
        views.settings_page,
        name="legacy_settings"
    ),
    path(
        "requests/<int:pk>/complete/",
        views.request_complete,
        name="request_complete"
    ),
]
