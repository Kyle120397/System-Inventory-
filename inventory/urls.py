from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    # Module landing (dark dashboard from screenshot)
    path("", views.landing, name="landing"),

    # Product CRUD
    path("products/", views.product_list, name="product_list"),
    path("products/add/", views.product_create, name="product_create"),
    path("products/<int:pk>/edit/", views.product_update, name="product_update"),
    path("products/<int:pk>/delete/", views.product_delete, name="product_delete"),
]