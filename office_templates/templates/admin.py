from django.contrib import admin
from .models import OfficeTemplate

@admin.register(OfficeTemplate)
class OfficeTemplateAdmin(admin.ModelAdmin):
    list_display = ('title', 'file_type', 'size', 'uploaded_at')
    list_filter = ('file_type', 'uploaded_at')
    search_fields = ('title', 'file')