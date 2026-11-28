
from django import forms
from .models import QRDesign


class QrGeneratorForm(forms.Form):
    content = forms.CharField(
        label='Text or URL',
        widget=forms.Textarea(attrs={
            'placeholder': 'Enter text or URL',
            'rows': 4,
        }),
        max_length=2000,
    )


class QRDesignForm(forms.ModelForm):
    class Meta:
        model = QRDesign
        fields = [
            'foreground',
            'background',
            'module_style',
            'eye_style',
            'error_correction',
            'qr_size',
            'logo',
        ]

        widgets = {
            'foreground': forms.TextInput(attrs={
                'type': 'color',
            }),
            'background': forms.TextInput(attrs={
                'type': 'color',
            }),
            'qr_size': forms.NumberInput(attrs={
                'min': 128,
                'max': 1024,
                'step': 1,
            }),
        }
