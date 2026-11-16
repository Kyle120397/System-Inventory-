from django import forms
from django.contrib.auth import get_user_model

from .models import Category, Department, Ticket, TicketComment

User = get_user_model()


def _users():
    return User.objects.filter(is_active=True).order_by("first_name", "username")


# Empty choices read as a hint ("Select department") instead of Django's default
# "Select an option"; the submitted value stays an empty string.
_BLANK_ASSIGNEE = "Select assignee"
_BLANK_DEPARTMENT = "Select department"
_BLANK_CATEGORY = "Select category"


class TicketForm(forms.ModelForm):
    notify_email = forms.BooleanField(
        required=False,
        initial=True,
        label="Send email",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    class Meta:
        model = Ticket
        fields = [
            "subject",
            "description",
            "requester",
            "assignee",
            "department",
            "category",
            "priority",
            "notify_email",
        ]
        widgets = {
            "subject": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 6}),
            "requester": forms.Select(attrs={"class": "form-select"}),
            "assignee": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "priority": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, user=None, can_assign=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["requester"].queryset = _users()
        self.fields["requester"].widget = forms.HiddenInput()
        if user:
            self.fields["requester"].initial = user.pk
        self.fields["assignee"].queryset = _users()
        self.fields["assignee"].required = False
        self.fields["assignee"].empty_label = _BLANK_ASSIGNEE
        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        self.fields["department"].required = False
        self.fields["department"].empty_label = _BLANK_DEPARTMENT
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["category"].required = False
        self.fields["category"].empty_label = _BLANK_CATEGORY
        self.fields["notify_email"].initial = True
        if self.instance.pk:
            self.fields["notify_email"].initial = self.instance.notify_email
        if user and not can_assign:
            self.fields["assignee"].widget = forms.HiddenInput()
            self.fields["assignee"].required = False


class TicketPropertiesForm(forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ["status", "priority", "assignee", "department", "category"]
        widgets = {
            "status": forms.Select(attrs={"class": "form-select"}),
            "priority": forms.Select(attrs={"class": "form-select"}),
            "assignee": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "category": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignee"].queryset = _users()
        self.fields["assignee"].required = False
        self.fields["assignee"].empty_label = _BLANK_ASSIGNEE
        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        self.fields["department"].required = False
        self.fields["department"].empty_label = _BLANK_DEPARTMENT
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["category"].required = False
        self.fields["category"].empty_label = _BLANK_CATEGORY


class TicketCommentForm(forms.Form):
    body = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4, "placeholder": "Write a reply or note"})
    )
    is_public = forms.BooleanField(
        required=False,
        initial=True,
        label="Public reply",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    notify_email = forms.BooleanField(
        required=False,
        initial=True,
        label="Send email",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ["name", "email", "is_active", "members"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "members": forms.SelectMultiple(attrs={"class": "form-select", "size": 8}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["members"].queryset = _users()
        self.fields["members"].required = False
        self.fields["email"].required = False


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "department", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        self.fields["department"].required = False
        self.fields["department"].empty_label = _BLANK_DEPARTMENT
