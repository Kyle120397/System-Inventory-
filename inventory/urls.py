from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    # Main page (product list) — this is the module's landing page
    path("", views.product_list, name="product_list"),

    # Product CRUD
    path("products/add/", views.product_create, name="product_create"),
    path("products/<int:pk>/edit/", views.product_update, name="product_update"),
    path("products/<int:pk>/delete/", views.product_delete, name="product_delete"),
]