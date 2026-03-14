from django import forms
from .models import Payment

class PaymentForm(forms.ModelForm):
    months = forms.ChoiceField(
        choices=[(i, f"{i} Month{'s' if i > 1 else ''}") for i in range(1, 13)],
        initial=1,
        label="Duration"
    )

    class Meta:
        model = Payment
        fields = ['months', 'amount', 'phone_number']
        widgets = {
            'amount': forms.HiddenInput(),
        }
