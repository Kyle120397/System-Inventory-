from django.contrib import admin
from .models import Product

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "serial", "category", "local", "quantity", "price", "date")
    list_filter = ("category", "local", "date")
    search_fields = ("name", "serial")