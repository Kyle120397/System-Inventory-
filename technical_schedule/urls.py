from django.urls import path

from . import views


app_name = "technical_schedule"

urlpatterns = [
    path("", views.schedule_view, name="schedule"),
    path("save/", views.save_schedule, name="save_schedule"),
    path("staff/add/", views.add_staff_row, name="add_staff_row"),
    path("staff/<int:member_id>/remove/", views.remove_staff_row, name="remove_staff_row"),
    path("staff/<int:member_id>/move/<str:direction>/", views.move_staff_row, name="move_staff_row"),
    path("export/", views.export_schedule, name="export_schedule"),
]
