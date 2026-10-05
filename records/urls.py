from django.urls import path
from django.contrib.auth import views as auth_views
from . import views


urlpatterns = [

    # Authentication
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="records/login.html"
        ),
        name="login"
    ),

    path(
        "logout/",
        auth_views.LogoutView.as_view(),
        name="logout"
    ),

    # Dashboard
    path(
        "",
        views.dashboard,
        name="dashboard"
    ),

    # Requests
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
        name="settings"
    ),
    path(
        "settings/theme/",
        views.save_theme,
        name="save_theme"
    ),
    path(
        "requests/<int:pk>/complete/",
        views.request_complete,
        name="request_complete"
    ),
]