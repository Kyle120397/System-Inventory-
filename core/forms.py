"""Account forms shared by every module."""

from django.contrib.auth.forms import PasswordChangeForm


class AccountPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = {
            "old_password": "Current password",
            "new_password1": "New password",
            "new_password2": "Confirm password",
        }
        for name, field in self.fields.items():
            field.label = labels[name]
            field.widget.attrs.update({
                "class": "form-control",
                "placeholder": labels[name],
                "autocomplete": "current-password" if name == "old_password" else "new-password",
            })
