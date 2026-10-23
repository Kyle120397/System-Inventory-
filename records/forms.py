from django import forms
from django.utils import timezone

from .models import ActivationRecord, ReconnectionRecord, RequestRecord, Local, Client


CLIENT_ENTRY_PLACEHOLDER = "Account ID - Client Name"


class ActivationForm(forms.ModelForm):

    client_entry = forms.CharField(
        label="Client / Account",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": CLIENT_ENTRY_PLACEHOLDER,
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
            self.fields["activation_date"].initial = timezone.localdate()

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
                f"Use this format: {CLIENT_ENTRY_PLACEHOLDER}"
            )

        account_number, client_name = value.split(" - ", 1)

        account_number = account_number.strip()
        client_name = client_name.strip()

        if not account_number or not client_name:
            raise forms.ValidationError(
                "Both Account ID and Client Name are required."
            )

        return account_number, client_name


class ReconnectionForm(forms.ModelForm):

    client_entry = forms.CharField(
        label="Client / Account",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": CLIENT_ENTRY_PLACEHOLDER,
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
        model = ReconnectionRecord

        fields = [
            "client_entry",
            "reconnection_date",
            "local",
            "status",
            "remarks",
        ]

        widgets = {
            "reconnection_date": forms.DateInput(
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

        self.fields["local"].queryset = (
            Local.objects.all().order_by("name")
        )

        # Default date = today
        if not self.is_bound and not self.instance.pk:
            self.fields["reconnection_date"].initial = timezone.localdate()

        # Populate client/local when editing
        if not self.is_bound and self.instance.pk:
            self.fields["client_entry"].initial = (
                f"{self.instance.client.account_number} - "
                f"{self.instance.client.client_name}"
            )

            self.fields["local"].initial = (
                self.instance.client.local
            )

    def clean_client_entry(self):
        value = self.cleaned_data["client_entry"].strip()

        if " - " not in value:
            raise forms.ValidationError(
                f"Use this format: {CLIENT_ENTRY_PLACEHOLDER}"
            )

        account_number, client_name = value.split(" - ", 1)

        account_number = account_number.strip()
        client_name = client_name.strip()

        if not account_number or not client_name:
            raise forms.ValidationError(
                "Both Account ID and Client Name are required."
            )

        return account_number, client_name

class RequestClientEntryField(forms.CharField):
    """Compare the same account/name values that request saving uses."""

    def to_python(self, value):
        value = super().to_python(value)
        account_number, separator, client_name = value.partition("-")
        if separator:
            return f"{account_number.strip()} - {client_name.strip()}"
        return value


class RequestForm(forms.ModelForm):

    client_entry = RequestClientEntryField(
        label="Client / Account",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": CLIENT_ENTRY_PLACEHOLDER,
                "autocomplete": "off",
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
        model = RequestRecord

        fields = [
            "client_entry",
            "request_type",
            "request_date",
            "local",
            "status",
            "remarks",
        ]

        widgets = {
            "request_type": forms.Select(
                attrs={"class": "form-select"}
            ),

            "request_date": forms.DateInput(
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
                    "rows": 2,
                    "placeholder": "Optional remarks...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["local"].queryset = (
            Local.objects.all().order_by("name")
        )

        # New request defaults
        if not self.is_bound and not self.instance.pk:
            self.fields["request_date"].initial = timezone.localdate()
            self.fields["status"].initial = RequestRecord.Status.PROCESSING

        # Keep the persisted snapshot as the baseline on GET and POST, so
        # changed_data does not mistake every submitted account for an edit.
        if self.instance.pk:
            self.initial["client_entry"] = (
                f"{self.instance.account_number} - "
                f"{self.instance.client_name}"
            )

    def clean_client_entry(self):
        value = self.cleaned_data["client_entry"].strip()

        if "-" not in value:
            raise forms.ValidationError(
                f"Use this format: {CLIENT_ENTRY_PLACEHOLDER}"
            )

        account_number, client_name = value.split("-", 1)

        account_number = account_number.strip()
        client_name = client_name.strip()

        if not account_number or not client_name:
            raise forms.ValidationError(
                f"Use this format: {CLIENT_ENTRY_PLACEHOLDER}"
            )

        return account_number, client_name

    def clean(self):
        cleaned_data = super().clean()

        client_entry = cleaned_data.get("client_entry")
        request_type = cleaned_data.get("request_type")
        request_date = cleaned_data.get("request_date")

        if not client_entry or not request_type or not request_date:
            return cleaned_data

        account_number, _client_name = client_entry
        client = Client.objects.filter(
            account_number=account_number
        ).first()

        if client is None:
            return cleaned_data

        duplicate = RequestRecord.objects.filter(
            client=client,
            request_type=request_type,
            request_date=request_date,
        )

        # Editing the current row is allowed; colliding with another row is not.
        if self.instance.pk:
            duplicate = duplicate.exclude(pk=self.instance.pk)

        if duplicate.exists():
            self.add_error(
                "client_entry",
                "This client already has this request type for the selected date."
            )

        return cleaned_data


class RequestCompletionForm(forms.Form):
    completion_note = forms.CharField(
        label="Completion note",
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={
            "class": "form-control", "rows": 3,
            "placeholder": "Optional note, added after the existing remarks…",
        }),
    )

