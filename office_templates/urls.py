from django.urls import path
from . import views

app_name = "office_templates"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("list/", views.template_list, name="template_list"),
    path("upload/", views.template_create, name="template_create"),
    
    # ADD THIS LINE RIGHT HERE:
    path("view/<int:pk>/", views.view_template, name="view_template"),
    
    path("download/<int:pk>/", views.download_template, name="download_template"),
    path("delete/<int:pk>/", views.delete_template, name="delete_template"),
]