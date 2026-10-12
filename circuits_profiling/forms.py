from django import forms
from .models import CorporateCircuit, TransportCircuit


class BaseCircuitForm(forms.ModelForm):
    """Shared widget configuration for both forms."""
    class Meta:
        fields = [
            "company_name",
            "circuit_id",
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
            "local": forms.Select(attrs={"class": "form-select"}),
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


class CorporateCircuitForm(BaseCircuitForm):
    class Meta(BaseCircuitForm.Meta):
        model = CorporateCircuit


class TransportCircuitForm(BaseCircuitForm):
    class Meta(BaseCircuitForm.Meta):
        model = TransportCircuit