from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("records/", include("records.urls")),
    path("circuits/", include("circuits_profiling.urls")),
    path("schedule/", include("technical_schedule.urls")),
    path("inventory/", include("inventory.urls")),
    path("templates/", include("office_templates.urls")),
    path("ticketing/", include("it_ticketing.urls")),
    path("chat-monitoring/", include("chat_monitoring.urls")),
]
