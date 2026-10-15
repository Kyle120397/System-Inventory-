from django.contrib import admin

from .models import CollectionRecord, EquipmentRelease, Product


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
    list_filter = ("category", "local", "date", "created_at")
    search_fields = ("name", "serial")


@admin.register(EquipmentRelease)
class EquipmentReleaseAdmin(admin.ModelAdmin):
    list_display = (
        "release_date",
        "activity",
        "equipment",
        "mac_address",
        "remarks",
        "status",
        "technical_in_charge",
        "endorsed_to",
    )
    list_filter = ("activity", "status", "release_date")
    search_fields = (
        "equipment",
        "gpon",
        "serial_number",
        "mac_address",
        "remarks",
        "technical_in_charge",
        "endorsed_to",
    )


@admin.register(CollectionRecord)
class CollectionRecordAdmin(admin.ModelAdmin):
    list_display = (
        "collection_date",
        "cash_amount",
        "online_payment",
        "total_amount",
        "prepared_by",
        "approved_by",
        "status",
    )
    list_filter = ("status", "collection_date")
    search_fields = ("prepared_by", "approved_by", "remarks")
