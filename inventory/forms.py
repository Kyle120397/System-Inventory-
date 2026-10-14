from django import forms
from .models import Product

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "serial",
            "category",
            "local",
            "quantity",
            "price",
            "description",
            "attachment",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Product name"}
            ),
            "serial": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "serial-001"}
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "local": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(
                attrs={"class": "form-control", "min": 0}
            ),
            "price": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": 0}
            ),
            # The "date" widget that used to be here has been removed.
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
            "attachment": forms.FileInput(attrs={"class": "form-control"}),
        }

    def clean_name(self):
        return self.cleaned_data["name"].strip()

    def clean_serial(self):
        # Strip stray spaces so "SERIAL-1 " and "SERIAL-1" can't both exist
        return self.cleaned_data["serial"].strip()