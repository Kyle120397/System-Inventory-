from django.urls import path

from . import views


urlpatterns = [
    path("", views.landing_page, name="landing_page"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("settings/", views.account_settings, name="settings"),
    path("settings/users/new/", views.user_create, name="user_create"),
    path("settings/users/<int:pk>/", views.user_update, name="user_update"),
    path("settings/theme/", views.save_theme, name="save_theme"),
    path("records/login/", views.login_view, name="legacy_login"),
    path("records/logout/", views.logout_view, name="legacy_logout"),
    path("records/settings/theme/", views.save_theme, name="legacy_save_theme"),
    path("media/<path:path>", views.protected_media, name="protected_media"),
]
