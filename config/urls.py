from django.contrib import admin
from django.urls import include, path
from dbfiles.urls import dbfiles_url 

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("records/", include("records.urls")),
    path("circuits/", include("circuits_profiling.urls")),
    path("schedule/", include("technical_schedule.urls")),
    path("inventory/", include("inventory.urls")),
    dbfiles_url(), 
]
