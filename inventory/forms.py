from django import forms

from .models import Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "sku",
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
            "sku": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "SKU-001"}
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "local": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(
                attrs={"class": "form-control", "min": 0}
            ),
            "price": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": 0}
            ),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
            "attachment": forms.FileInput(attrs={"class": "form-control"}),
        }

    def clean_name(self):
        return self.cleaned_data["name"].strip()

    def clean_sku(self):
        # Strip stray spaces so "SKU-1 " and "SKU-1" can't both exist
        return self.cleaned_data["sku"].strip()