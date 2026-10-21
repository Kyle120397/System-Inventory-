import os
from django import forms
from .models import OfficeTemplate

class OfficeTemplateForm(forms.ModelForm):
    class Meta:
        model = OfficeTemplate
        fields = ['title', 'file']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Q3 Financial Report Template',
            }),
            'file': forms.FileInput(attrs={
                'class': 'file-input',
                'accept': '.xlsx,.xls,.doc,.docx,.pdf',
            }),
        }

    def clean_file(self):
        file = self.cleaned_data.get('file')
        if not file:
            raise forms.ValidationError("No file was uploaded.")

        ext = os.path.splitext(file.name)[1].lower()
        allowed = ['.xlsx', '.xls', '.doc', '.docx', '.pdf']

        if ext not in allowed:
            raise forms.ValidationError(
                f"Unsupported file type: {ext}. Allowed: {', '.join(allowed)}"
            )

        if file.size > 50 * 1024 * 1024: 
            raise forms.ValidationError("File size exceeds 50 MB limit.")

        return file