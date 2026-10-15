from django.contrib import admin
from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "serial", "category", "local", "quantity", "created at ", )
    list_filter = ("category", "local" "created at ",)
    search_fields = ("name", "serial")