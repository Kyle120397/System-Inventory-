from django.contrib import admin

from .models import CollectionRecord, EquipmentRelease, Product, StockUnit


class StockUnitInline(admin.TabularInline):
    model = StockUnit
    extra = 0
    fields = ("serial_number", "mac_address", "gpon", "status", "date_received", "remarks")
    show_change_link = True


@admin.register(StockUnit)
class StockUnitAdmin(admin.ModelAdmin):
    list_display = ("product", "serial_number", "mac_address", "gpon", "status", "date_received")
    list_filter = ("status", "product__category", "date_received")
    search_fields = ("serial_number", "mac_address", "gpon", "remarks", "product__name")
    list_select_related = ("product",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    inlines = [StockUnitInline]
    list_display = (
        "name",
        "serial",
        "category",
        "local",
        "quantity",
        "tracks_units",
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
