from django import forms
from .models import CircuitProfile

class CircuitProfileForm(forms.ModelForm):
    class Meta:
        model = CircuitProfile
        fields = [
            "company_name",    # Client/Company Name
            "circuit_id",      # ID
            "local",           
            "registration_date",
            "circuit_length",
            "location_link",
            "attachment",
        ]
        widgets = {
            "company_name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., PADECO"}
            ),
            "circuit_id": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., CKT-12345"}
            ),
            "local": forms.Select(
                attrs={"class": "form-select"} 
            ),
            "registration_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "circuit_length": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., 15 km"}
            ),
            "location_link": forms.URLInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "https://maps.google.com/...",
                }
            ),
            "attachment": forms.FileInput(attrs={"class": "form-control"}),
        }