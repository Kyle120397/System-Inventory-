from django.urls import path
from django.contrib.auth import views as auth_views
from . import views


urlpatterns = [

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
    
    path("", views.dashboard, name="dashboard"),

    path(
        "activation/",
        views.activation_list,
        name="activation_list"
    ),

    path(
        "activation/add/",
        views.activation_create,
        name="activation_create"
    ),

    path(
    "activation/<int:pk>/edit/",
    views.activation_edit,
    name="activation_edit"
    ),

    path(
    "reconnection/",
    views.reconnection_list,
    name="reconnection_list"
    ),

    path(
        "reconnection/add/",
        views.reconnection_create,
        name="reconnection_create"
    ),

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

]
