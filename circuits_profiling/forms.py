from django import forms

from .models import CircuitTicket, CorporateCircuit, TransportCircuit


class CorporateCircuitForm(forms.ModelForm):
    class Meta:
        model = CorporateCircuit
        fields = [
            "company_name",
            "circuit_id",
            "local",
            "activation_date",
            "status",
            "powermeter_rx",
            "powermeter_tx",
            "bandwidth",
            "location_link",
            "remarks",
        ]
        widgets = {
            "company_name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., PADECO"}
            ),
            "circuit_id": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., CKT-12345"}
            ),
            "local": forms.Select(attrs={"class": "form-select"}),
            "activation_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "status": forms.Select(attrs={"class": "form-select"}),
            "powermeter_tx": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., 21 dBm"}
            ),
            "powermeter_rx": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., -21 dBm"}
            ),
            "bandwidth": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "1 Gbps"}
            ),
            "location_link": forms.URLInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "https://maps.google.com/...",
                }
            ),
            "remarks": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Add any additional remarks or notes about this circuit...",
                }
            ),
        }

    def clean_company_name(self):
        return self.cleaned_data["company_name"].strip()

    def clean_circuit_id(self):
        return self.cleaned_data["circuit_id"].strip()


class TransportCircuitForm(forms.ModelForm):
    class Meta:
        model = TransportCircuit
        fields = [
            "company_name",
            "circuit_id",
            "local",
            "activation_date",
            "status",
            "powermeter_tx",
            "powermeter_rx",
            "bandwidth",
            "location_link",
            "remarks",
        ]
        widgets = {
            "company_name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., PADECO"}
            ),
            "circuit_id": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., CKT-12345"}
            ),
            "local": forms.Select(attrs={"class": "form-select"}),
            "activation_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "status": forms.Select(attrs={"class": "form-select"}),
            "powermeter_tx": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., -21 dBm"}
            ),
            "powermeter_rx": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., -21 dBm"}
            ),
            "bandwidth": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., 1 Gbps"}
            ),
            "location_link": forms.URLInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "https://maps.google.com/...",
                }
            ),
            "remarks": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Add any additional remarks or notes about this circuit...",
                }
            ),
        }

    def clean_company_name(self):
        return self.cleaned_data["company_name"].strip()

    def clean_circuit_id(self):
        return self.cleaned_data["circuit_id"].strip()


class CircuitTicketForm(forms.ModelForm):
    class Meta:
        model = CircuitTicket
        fields = [
            "description",
            "remarks",
        ]
        widgets = {
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Describe the issue or request...",
                }
            ),
            "remarks": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Add any additional remarks or resolution notes...",
                }
            ),
        }

    def __init__(self, *args, readonly=False, **kwargs):
        super().__init__(*args, **kwargs)
        self._readonly = readonly
        if readonly:
            for field in self.fields.values():
                field.disabled = True

    def clean(self):
        cleaned = super().clean()
        return cleaned
