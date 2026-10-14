from django.contrib import admin

from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "serial", "category", "local", "quantity", )
    list_filter = ("category", "local")
    search_fields = ("name", "serial")