from django.contrib import admin

from .models import ShiftAssignment, ShiftType, StaffMember, Team


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "display_order")
    ordering = ("display_order", "name")


@admin.register(StaffMember)
class StaffMemberAdmin(admin.ModelAdmin):
    list_display = ("name", "team", "display_order", "is_active")
    list_filter = ("team", "is_active")
    search_fields = ("name",)
    ordering = ("team__display_order", "display_order", "name")


@admin.register(ShiftType)
class ShiftTypeAdmin(admin.ModelAdmin):
    list_display = (
        "label",
        "code",
        "category",
        "start_time",
        "end_time",
        "display_order",
        "is_active",
    )
    list_filter = ("category", "is_active")
    ordering = ("display_order", "label")


@admin.register(ShiftAssignment)
class ShiftAssignmentAdmin(admin.ModelAdmin):
    list_display = ("date", "staff_member", "shift_type", "updated_by", "updated_at")
    list_filter = ("date", "shift_type", "staff_member__team")
    search_fields = ("staff_member__name", "notes")
    date_hierarchy = "date"
    ordering = ("-date", "staff_member__display_order")
