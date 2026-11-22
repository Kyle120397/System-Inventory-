from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from .models import ConcernType, CSProfile, Local


class ChatReportForm(forms.Form):
    """Validates one grid row. The agent is never a field: it always comes from the session."""

    local = forms.ModelChoiceField(Local.objects.filter(is_active=True), required=False)
    facebook_name = forms.CharField(max_length=200, required=False)
    concern = forms.ModelChoiceField(ConcernType.objects.filter(is_active=True))
    date = forms.DateField()
    time = forms.TimeField(input_formats=["%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p"])
    remarks = forms.CharField(max_length=500, required=False)

    def clean_facebook_name(self):
        return " ".join(self.cleaned_data["facebook_name"].split())


class CSAccountForm(forms.Form):
    display_name = forms.CharField(max_length=100, label="CS name")
    cs_number = forms.IntegerField(min_value=1, max_value=9999, label="CS number")
    username = forms.CharField(max_length=150)
    email = forms.EmailField(required=False)
    password = forms.CharField(widget=forms.PasswordInput(render_value=False))

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile
        if profile is not None:
            self.fields["password"].required = False
            self.fields["password"].label = "New password (leave blank to keep)"
            self.fields["username"].disabled = True
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_cs_number(self):
        number = self.cleaned_data["cs_number"]
        taken = CSProfile.objects.filter(cs_number=number)
        if self.profile is not None:
            taken = taken.exclude(pk=self.profile.pk)
        if taken.exists():
            raise forms.ValidationError("That CS number already belongs to another agent.")
        return number

    def clean_username(self):
        username = self.cleaned_data["username"]
        if self.profile is None and get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("That username is taken.")
        return username

    def clean_password(self):
        password = self.cleaned_data["password"]
        if password:
            validate_password(password)
        return password


class LocalForm(forms.ModelForm):
    class Meta:
        model = Local
        fields = ["name", "is_active"]

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].upper().split())


class ConcernTypeForm(forms.ModelForm):
    class Meta:
        model = ConcernType
        fields = ["name", "group", "is_outage", "is_active"]


class ImportForm(forms.Form):
    workbook = forms.FileField()

    def clean_workbook(self):
        upload = self.cleaned_data["workbook"]
        if not upload.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Upload an .xlsx workbook.")
        if upload.size > 30 * 1024 * 1024:
            raise forms.ValidationError("The workbook is larger than 30 MB.")
        return upload
