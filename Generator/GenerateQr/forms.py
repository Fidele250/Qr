
from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from .models import QRDesign, QRcode


class QrGeneratorForm(forms.Form):

    name = forms.CharField(
        max_length=200,
        required=False,
        label='QR Code Name'
    )

    content = forms.CharField(
        label='Text or URL',
        widget=forms.Textarea(attrs={
            'placeholder': 'Enter text or URL',
            'rows': 4,
        }),
        max_length=2000,
    )

    qr_mode = forms.ChoiceField(
        choices=QRcode.QRMode.choices,
        initial=QRcode.QRMode.STATIC,
        widget=forms.RadioSelect,
        label='QR Code Type'
    )

    def clean(self):
        cleaned_data = super().clean()

        content = cleaned_data.get('content', '').strip()
        qr_mode = cleaned_data.get('qr_mode')

        if qr_mode == QRcode.QRMode.DYNAMIC and content:
            try:
                URLValidator()(content)
            except ValidationError:
                self.add_error(
                    'content',
                    'Dynamic QR codes require a valid URL.'
                )

        cleaned_data['content'] = content

        return cleaned_data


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
            'foreground': forms.TextInput(
                attrs={'type': 'color'}
            ),
            'background': forms.TextInput(
                attrs={'type': 'color'}
            ),
            'qr_size': forms.NumberInput(attrs={
                'min': 128,
                'max': 1024,
                'step': 1,
            }),
        }
