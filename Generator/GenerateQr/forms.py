
from django import forms
from urllib.parse import urlencode
from django.contrib.auth.forms import UserCreationForm,UserChangeForm
from django.contrib.auth import get_user_model

from .models import QRDesign, QRcode


class QrGeneratorForm(forms.Form):

    name = forms.CharField(
        max_length=200,
        required=False,
        label='QR Code Name'
    )

    qr_type = forms.ChoiceField(
        choices=QRcode.QRType.choices,
        initial=QRcode.QRType.URL,
        label='QR Code Type'
    )

    qr_mode = forms.ChoiceField(
        choices=QRcode.QRMode.choices,
        initial=QRcode.QRMode.STATIC,
        widget=forms.RadioSelect,
        label='QR Mode'
    )

    # URL
    url = forms.URLField(
        required=False,
        label='Website URL'
    )

    # Plain text
    text = forms.CharField(
        required=False,
        max_length=2000,
        label='Your Text',
        widget=forms.Textarea(attrs={'rows': 4})
    )

    # Contact card (vCard)
    full_name = forms.CharField(
        required=False,
        max_length=150
    )

    vcard_phone = forms.CharField(
        required=False,
        max_length=30
    )

    phone = forms.CharField(
        required=False,
        max_length=30
    )

    email = forms.EmailField(required=False)

    organization = forms.CharField(
        required=False,
        max_length=150
    )

    website = forms.URLField(required=False)

    # Wi-Fi
    wifi_ssid = forms.CharField(
        required=False,
        max_length=100
    )

    wifi_password = forms.CharField(
        required=False,
        max_length=100
    )

    wifi_security = forms.ChoiceField(
        required=False,
        choices=[
            ('WPA', 'WPA/WPA2'),
            ('WEP', 'WEP'),
            ('nopass', 'No Password'),
        ],
        initial='WPA'
    )

    hidden_ssid = forms.BooleanField(required=False)

    # Email QR
    email_recipient = forms.EmailField(required=False)

    email_subject = forms.CharField(
        required=False,
        max_length=200
    )

    email_message = forms.CharField(
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={'rows': 4})
    )

    # SMS QR
    sms_phone = forms.CharField(
        required=False,
        max_length=30
    )

    sms_message = forms.CharField(
        required=False,
        max_length=1000
    )

    # Location QR
    latitude = forms.FloatField(
        required=False,
        min_value=-90,
        max_value=90
    )

    longitude = forms.FloatField(
        required=False,
        min_value=-180,
        max_value=180
    )

    def clean(self):

        cleaned_data = super().clean()

        qr_type = cleaned_data.get('qr_type')
        qr_mode = cleaned_data.get('qr_mode')

        content = ''

        def require_fields(*fields):
            for field in fields:
                value = cleaned_data.get(field)

                if value is None or value == '':
                    self.add_error(
                        field,
                        'This field is required.'
                    )

        def escape_vcard(value):
            return (
                (value or '')
                .replace('\\', '\\\\')
                .replace(';', '\\;')
                .replace(',', '\\,')
                .replace('\n', '\\n')
            )

        def escape_wifi(value):
            return (
                (value or '')
                .replace('\\', '\\\\')
                .replace(';', '\\;')
                .replace(',', '\\,')
                .replace(':', '\\:')
                .replace('"', '\\"')
            )

        # DYNAMIC QR CODE
        if qr_mode == QRcode.QRMode.DYNAMIC:

            if qr_type != QRcode.QRType.URL:
                self.add_error(
                    'qr_type',
                    'Dynamic QR codes currently support website URLs only.'
                )

            require_fields('url')

            if cleaned_data.get('url'):
                content = cleaned_data['url']

        # STATIC QR CODES
        elif qr_type == QRcode.QRType.URL:

            require_fields('url')
            content = cleaned_data.get('url') or ''

        elif qr_type == QRcode.QRType.TEXT:

            require_fields('text')
            content = cleaned_data.get('text') or ''

        elif qr_type == QRcode.QRType.VCARD:

            require_fields('full_name')

            if cleaned_data.get('full_name'):

                content = '\n'.join([
                    'BEGIN:VCARD',
                    'VERSION:3.0',
                    f"FN:{escape_vcard(cleaned_data['full_name'])}",
                    f"ORG:{escape_vcard(cleaned_data.get('organization'))}",
                    f"TEL:{escape_vcard(cleaned_data.get('vcard_phone'))}",
                    f"EMAIL:{escape_vcard(cleaned_data.get('email'))}",
                    f"URL:{escape_vcard(cleaned_data.get('website'))}",
                    'END:VCARD',
                ])

        elif qr_type == QRcode.QRType.WIFI:

            require_fields('wifi_ssid', 'wifi_security')

            security = cleaned_data.get('wifi_security')
            password = cleaned_data.get('wifi_password') or ''

            if security in ('WPA', 'WEP') and not password:
                self.add_error(
                    'wifi_password',
                    'A password is required for this security type.'
                )

            if security == 'nopass':
                password = ''

            if cleaned_data.get('wifi_ssid') and security:

                content = (
                    f"WIFI:T:{security};"
                    f"S:{escape_wifi(cleaned_data['wifi_ssid'])};"
                    f"P:{escape_wifi(password)};"
                    f"H:{str(cleaned_data.get('hidden_ssid', False)).lower()};;"
                )

        elif qr_type == QRcode.QRType.EMAIL:

            require_fields('email_recipient')

            if cleaned_data.get('email_recipient'):

                params = {}

                if cleaned_data.get('email_subject'):
                    params['subject'] = cleaned_data['email_subject']

                if cleaned_data.get('email_message'):
                    params['body'] = cleaned_data['email_message']

                query_string = urlencode(params)

                content = (
                    f"mailto:{cleaned_data['email_recipient']}"
                )

                if query_string:
                    content += f"?{query_string}"

        elif qr_type == QRcode.QRType.PHONE:

            require_fields('phone')

            if cleaned_data.get('phone'):
                content = f"tel:{cleaned_data['phone']}"

        elif qr_type == QRcode.QRType.SMS:

            require_fields('sms_phone')

            if cleaned_data.get('sms_phone'):

                content = (
                    f"SMSTO:{cleaned_data['sms_phone']}:"
                    f"{cleaned_data.get('sms_message') or ''}"
                )

        elif qr_type == QRcode.QRType.LOCATION:

            require_fields('latitude', 'longitude')

            latitude = cleaned_data.get('latitude')
            longitude = cleaned_data.get('longitude')

            if latitude is not None and longitude is not None:
                content = f"geo:{latitude},{longitude}"

        # Save generated content after successful validation
        if not self.errors:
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

            'qr_size': forms.NumberInput(
                attrs={
                    'min': 128,
                    'max': 1024,
                    'step': 1
                }
            ),
        }




class SuperUserCreateForm(UserCreationForm):

    class Meta:
        model = get_user_model()
        fields = [
            'username',
            'email',
            'first_name',
            'last_name',
        ]



class SuperUserUpdateForm(UserChangeForm):

    password = None

    class Meta:
        model = get_user_model()
        fields = [
            'username',
            'email',
            'first_name',
            'last_name',
            'is_active',
            'is_staff',
            'is_superuser',
        ]


class SuperQRcodeUpdateForm(forms.ModelForm):
    class Meta:
        model = QRcode
        fields = [
            'user',
            'name',
            'qr_type',
            'qr_mode',
            'content',
            'short_code',
            'destination_url',
            'is_active',
        ]




class SuperQRDesignUpdateForm(forms.ModelForm):
    class Meta:
        model = QRDesign

        fields = [
            'qr_code',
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
                'class': 'h-12 w-full cursor-pointer rounded-lg border border-slate-300 bg-white p-1',
            }),

            'background': forms.TextInput(attrs={
                'type': 'color',
                'class': 'h-12 w-full cursor-pointer rounded-lg border border-slate-300 bg-white p-1',
            }),

            'qr_size': forms.NumberInput(attrs={
                'min': 128,
                'max': 1024,
                'step': 1,
                'class': 'w-full rounded-lg border border-slate-300 px-4 py-3',
            }),
        }
