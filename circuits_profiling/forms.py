from django import forms

from .models import CircuitTicket, CorporateCircuit, TransportCircuit


class MaxLengthCounterMixin:
    """
    Mixin that adds a 'data-maxlength' attribute to every field that has a
    model max_length, so the frontend can render a live character counter.
    Django's CharField.widget_attrs automatically adds the HTML 'maxlength'
    attribute, which hard-stops the browser at the limit — that is kept.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            max_len = getattr(field, "max_length", None)
            if max_len is not None:
                # Add our data attribute for the frontend counter.
                # Django's widget_attrs will still add the HTML 'maxlength'
                # attribute during rendering, hard-stopping the browser.
                field.widget.attrs["data-maxlength"] = str(max_len)


class CircuitLocalHintMixin:
    """Label the optional Local dropdown's empty choice as a hint."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        local = self.fields.get("local")
        if local is not None:
            local.choices = [("", "Select local")] + [
                (value, label) for value, label in local.choices if value != ""
            ]


class CorporateCircuitForm(CircuitLocalHintMixin, MaxLengthCounterMixin, forms.ModelForm):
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


class TransportCircuitForm(CircuitLocalHintMixin, MaxLengthCounterMixin, forms.ModelForm):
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


class CircuitTicketForm(MaxLengthCounterMixin, forms.ModelForm):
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
