from django.urls import path

from . import views


urlpatterns = [
    path("", views.landing_page, name="landing_page"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("settings/", views.account_settings, name="settings"),
    path("settings/theme/", views.save_theme, name="save_theme"),
    # Existing bookmarks and clients continue to work after auth moves to core.
    path("records/login/", views.login_view, name="legacy_login"),
    path("records/logout/", views.logout_view, name="legacy_logout"),
    path("records/settings/theme/", views.save_theme, name="legacy_save_theme"),
    path("media/<path:path>", views.protected_media, name="protected_media"),
]
