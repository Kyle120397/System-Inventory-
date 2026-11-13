from django.contrib import admin

from .models import Category, Department, Ticket, TicketAttachment, TicketComment, TicketEvent


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "is_active")
    search_fields = ("name", "email")
    filter_horizontal = ("members",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "is_active")
    list_filter = ("department", "is_active")


class TicketCommentInline(admin.TabularInline):
    model = TicketComment
    extra = 0


class TicketAttachmentInline(admin.TabularInline):
    model = TicketAttachment
    extra = 0


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = (
        "ticket_number",
        "subject",
        "status",
        "priority",
        "requester",
        "assignee",
        "department",
        "created_at",
    )
    list_filter = ("status", "priority", "department", "category")
    search_fields = ("ticket_number", "subject", "description")
    inlines = [TicketCommentInline, TicketAttachmentInline]
    readonly_fields = ("ticket_number", "created_at", "updated_at")


@admin.register(TicketEvent)
class TicketEventAdmin(admin.ModelAdmin):
    list_display = ("ticket", "field", "old_value", "new_value", "actor", "created_at")
    list_filter = ("field",)
