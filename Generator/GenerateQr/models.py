from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings

# Create your models here.

class CustomUser(AbstractUser):
    email = models.EmailField(unique=True,verbose_name='Email address')
    def __str__(self):
        return self.username


class QRcode(models.Model):
    class QRType(models.TextChoices):
        URL = 'URL','Website URL'
        TEXT ='TEXT','PLain text'
        VCARD = 'VCARD', 'COntact card'
        WIFI = 'WIFI','Wi-Fi'
        EMAIL = 'EMAIL','Email'
        PHONE = 'PHONE','Telephone'
        SMS = 'SMS','SMS'
        LOCATION = 'LOCATION','Location'

    class QRMode(models.TextChoices):
        STATIC = 'STATIC','Static'
        DYNAMIC = 'DYNAMIC','Dynamic'

    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='qr_codes')

    name = models.CharField(max_length=200)
    qr_type = models.CharField(max_length=30,choices=QRType.choices,default=QRType.URL)
    qr_mode = models.CharField(max_length=30,choices=QRMode.choices,default=QRMode.STATIC)
    content = models.TextField()
    short_code = models.CharField(max_length=30,unique=True,null=True,blank=True)
    destination_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['-created_at','name']
        verbose_name = 'QR Code'
        verbose_name_plural = 'QR Codes'



from django.core.validators import (RegexValidator,MinValueValidator,MaxValueValidator)

class QRDesign (models.Model):
    class ModuleStyle(models.TextChoices):
        SQUARE = 'SQUARE','Square'
        DOTS = 'DOTS','Dots'
        ROUNDED = 'CIRCLE','Circle'

    class EyeStyle(models.TextChoices):
        SQUARE = 'SQUARE','square'
        CIRCLE = 'CIRCLE','Circle'

    class ErrorCorrection (models.TextChoices):
        LOW = 'L','Low'
        MEDIUM = 'M','Medium'
        QUARTILE = 'Q','Quartile'
        HIGH = 'H','High'

    qr_code = models.OneToOneField(QRcode,on_delete=models.CASCADE,related_name='design')

    foreground= models.CharField(max_length=7,default='#0000000',validators=[RegexValidator(regex=r'^#[0-9A-Fa-f]{6}$',message='Valid hexadecimal color needed')])

    background = models.CharField(max_length=7,default='#FFFFFFF',validators=[RegexValidator(regex=r'^#[0-9A-Fa-f]{6}$',message='Valid hexadecimal color needed')])

    module_style = models.CharField(max_length=10,choices=ModuleStyle.choices,default=ModuleStyle.SQUARE)

    eye_style = models.CharField(max_length=10, choices=EyeStyle.choices,default=EyeStyle.SQUARE)

    error_correction = models.CharField(max_length=1,choices=ErrorCorrection.choices,default=ErrorCorrection.MEDIUM)

    qr_size = models.PositiveIntegerField(default=300, validators=[MinValueValidator(128),MaxValueValidator(1024)])

    logo = models.ImageField(upload_to='qr_logos',blank=True,null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return F"{self.qr_code.name}'s Design "



class QRScan (models.Model):
    class DeviceType (models.TextChoices):
        MOBILE  = 'MOBILE','Mobile'
        DESKTOP = 'DESKTOP','Desktop'
        TABLET = 'TABLET','Tablet'
        UNKNOWN = 'UNKNOWN','Unknown'

    qr_code = models.ForeignKey(QRcode,on_delete=models.CASCADE,related_name='scans')
    ip_address = models.GenericIPAddressField(null=True,blank=True)
    scanned_at = models.DateTimeField(auto_now_add=True)
    device_type = models.CharField(max_length=20,choices=DeviceType.choices,default=DeviceType.UNKNOWN)
    browser = models.CharField(max_length=130,blank=True)
    country = models.CharField(max_length=150,blank=True)

    class Meta:
        ordering = ['-scanned_at']
        indexes = [
            models.Index(
                fields=['qr_code','scanned_at'],
                name='qr_code_scan_index'
            )
        ]

    def __str__(self):
        return F'Scans of {self.qr_code.name}' 