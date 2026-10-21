import os
from django.db import models
from django.utils import timezone

def template_upload_path(instance, filename):
    today = timezone.now()
    return os.path.join('office_templates', str(today.year), str(today.month), filename)

class OfficeTemplate(models.Model):
    FILE_TYPES = [
        ('excel', 'Excel'),
        ('word', 'Word'),
        ('pdf', 'PDF'),
        ('other', 'Other'),
    ]

    title = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to=template_upload_path)
    file_type = models.CharField(max_length=10, choices=FILE_TYPES, default='other')
    size = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.title or 'Untitled'} ({self.file_type})"

    def save(self, *args, **kwargs):
        ext = os.path.splitext(self.file.name)[1].lower()
        if ext in ['.xlsx', '.xls']:
            self.file_type = 'excel'
        elif ext in ['.doc', '.docx']:
            self.file_type = 'word'
        elif ext == '.pdf':
            self.file_type = 'pdf'
        else:
            self.file_type = 'other'

        if self.file and hasattr(self.file, 'size'):
            self.size = self.file.size

        super().save(*args, **kwargs)