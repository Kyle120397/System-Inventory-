from django.contrib import admin
from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "serial",
        "category",
        "local",
        "quantity",
        "price",
        "date",
        "created_at",
    )

    list_filter = (
        "category",
        "local",
        "date",
        "created_at",
    )

    search_fields = (
        "name",
        "serial",
    )