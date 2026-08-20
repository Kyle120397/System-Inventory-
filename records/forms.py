from datetime import date

from django import forms

from .models import ActivationRecord, Local


class ActivationForm(forms.ModelForm):

    client_entry = forms.CharField(
        label="Client / Account",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "492880 - NEMIA MARTINEZ PEDROZA",
            }
        ),
    )

    local = forms.ModelChoiceField(
        queryset=Local.objects.none(),
        empty_label="Select Local",
        widget=forms.Select(
            attrs={"class": "form-select"}
        ),
    )

    class Meta:
        model = ActivationRecord

        fields = [
            "client_entry",
            "activation_date",
            "local",
            "status",
            "remarks",
        ]

        widgets = {
            "activation_date": forms.DateInput(
                attrs={
                    "type": "date",
                    "class": "form-control",
                }
            ),

            "status": forms.Select(
                attrs={"class": "form-select"}
            ),

            "remarks": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["local"].queryset = Local.objects.all().order_by("name")

        # New activation
        if not self.is_bound and not self.instance.pk:
            self.fields["activation_date"].initial = date.today()

        # Existing activation being edited
        if not self.is_bound and self.instance.pk:
            self.fields["client_entry"].initial = (
                f"{self.instance.client.account_number} - "
                f"{self.instance.client.client_name}"
            )

            self.fields["local"].initial = self.instance.client.local




    def clean_client_entry(self):
        value = self.cleaned_data["client_entry"].strip()

        if " - " not in value:
            raise forms.ValidationError(
                "Use this format: 492880 - NEMIA MARTINEZ PEDROZA"
            )

        account_number, client_name = value.split(" - ", 1)

        account_number = account_number.strip()
        client_name = client_name.strip()

        if not account_number or not client_name:
            raise forms.ValidationError(
                "Both Account ID and Client Name are required."
            )

        return account_number, client_name