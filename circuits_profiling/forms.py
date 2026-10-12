from django import forms

from .models import CorporateCircuit, TransportCircuit

# Each form below is fully independent: its own fields, widgets and validation.
# Changing one never affects the other. The duplication is intentional.


class CorporateCircuitForm(forms.ModelForm):
    class Meta:
        model = CorporateCircuit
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

    def clean_company_name(self):
        return self.cleaned_data["company_name"].strip()

    def clean_circuit_id(self):
        # Strip stray spaces so "CKT-1 " and "CKT-1" can't both exist
        return self.cleaned_data["circuit_id"].strip()


class TransportCircuitForm(forms.ModelForm):
    class Meta:
        model = TransportCircuit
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

    def clean_company_name(self):
        return self.cleaned_data["company_name"].strip()

    def clean_circuit_id(self):
        # Strip stray spaces so "CKT-1 " and "CKT-1" can't both exist
        return self.cleaned_data["circuit_id"].strip()