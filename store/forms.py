import re

from django import forms

from .models.orders import Orders


class DeliveryForm(forms.ModelForm):
    class Meta:
        model = Orders
        fields = ['delivery_name', 'phone', 'address', 'city', 'pincode']
        labels = {'delivery_name': 'Full name', 'pincode': 'PIN code'}
        widgets = {
            'delivery_name': forms.TextInput(attrs={'autocomplete': 'name'}),
            'phone': forms.TextInput(attrs={'autocomplete': 'tel', 'inputmode': 'tel', 'placeholder': '10-digit mobile number'}),
            'address': forms.Textarea(attrs={'rows': 2, 'autocomplete': 'street-address', 'placeholder': 'House / flat, street, landmark'}),
            'city': forms.TextInput(attrs={'autocomplete': 'address-level2'}),
            'pincode': forms.TextInput(attrs={'autocomplete': 'postal-code', 'inputmode': 'numeric'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = True

    def clean_phone(self):
        phone = re.sub(r'[\s-]', '', self.cleaned_data['phone'])
        phone = re.sub(r'^(\+91|0)', '', phone)
        if not re.fullmatch(r'[6-9]\d{9}', phone):
            raise forms.ValidationError('Enter a valid 10-digit Indian mobile number.')
        return phone

    def clean_pincode(self):
        pincode = self.cleaned_data['pincode'].strip()
        if not re.fullmatch(r'[1-9]\d{5}', pincode):
            raise forms.ValidationError('Enter a valid 6-digit PIN code.')
        return pincode
