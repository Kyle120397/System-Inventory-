from django.contrib import admin

from .models import ChatReport, ConcernType, CSProfile, Local

admin.site.register(CSProfile)
admin.site.register(Local)


@admin.register(ConcernType)
class ConcernTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "group", "is_outage", "is_active")
    list_filter = ("group", "is_outage")


@admin.register(ChatReport)
class ChatReportAdmin(admin.ModelAdmin):
    list_display = ("reported_at", "agent_label", "local", "concern", "facebook_name")
    list_filter = ("local", "concern")
    search_fields = ("facebook_name", "agent_label")
    date_hierarchy = "reported_at"
