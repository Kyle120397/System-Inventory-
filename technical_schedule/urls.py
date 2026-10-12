from django.urls import path

from . import views


app_name = "technical_schedule"

urlpatterns = [
    path("", views.schedule_view, name="schedule"),
    path("save/", views.save_schedule, name="save_schedule"),
    path("staff/add/", views.add_staff_row, name="add_staff_row"),
    path("export/", views.export_schedule, name="export_schedule"),
]
