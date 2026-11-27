from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("trace/", views.trace, name="trace"),

    path("products/", views.product_catalog, name="product_catalog"),
    path("products/add/", views.product_create, name="product_create"),
    path("products/<int:pk>/edit/", views.product_update, name="product_update"),
    path("products/<int:pk>/delete/", views.product_delete, name="product_delete"),

    path("stockroom/", views.product_list, name="product_list"),
    path("stockroom/add/", views.stock_add, name="stock_add"),
    path("stockroom/<int:pk>/", views.product_detail, name="product_detail"),
    path("stockroom/<int:pk>/finish-count/", views.product_finish_count, name="product_finish_count"),
    path("stockroom/<int:pk>/units/add/", views.unit_bulk_add, name="unit_bulk_add"),
    path("stockroom/units/<int:pk>/", views.unit_detail, name="unit_detail"),
    path("stockroom/units/<int:pk>/edit/", views.unit_update, name="unit_update"),

    path("releases/", views.release_list, name="release_list"),
    path("releases/add/", views.release_create, name="release_create"),
    path("releases/<int:pk>/edit/", views.release_update, name="release_update"),
    path("releases/<int:pk>/return/", views.release_return, name="release_return"),
    path("releases/<int:pk>/status/", views.release_set_status, name="release_set_status"),
    path("stockroom/units/search/", views.unit_search, name="unit_search"),

    path("collections/", views.collection_list, name="collection_list"),
    path("collections/add/", views.collection_create, name="collection_create"),
    path("collections/<int:pk>/edit/", views.collection_update, name="collection_update"),

    path("reports/", views.reports, name="reports"),
    path("reports/releases.csv", views.release_export_csv, name="release_export_csv"),
    path("reports/collections.csv", views.collection_export_csv, name="collection_export_csv"),
]
