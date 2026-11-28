from django.contrib import admin
from GenerateQr.models import CustomUser
from django.contrib.auth.admin import UserAdmin
from GenerateQr.models import *

@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('username','email','first_name','last_name', 'is_active')
    search_fields = ('username','email')
    ordering = ('username',)

@admin.register(QRcode)
class QRCodeAdmin(admin.ModelAdmin):
    list_display = ('name','user','qr_type','is_active','created_at')
    list_filter = ('qr_type','qr_mode','is_active')
    search_fields = ('name','content','user__username')

@admin.register(QRDesign)
class QRDesignAdmin(admin.ModelAdmin):
    list_display = ('qr_code','foreground','background','error_correction')

@admin.register(QRScan)
class QRScanAdmin(admin.ModelAdmin):
    list_display = ('qr_code','scanned_at','device_type','browser','country','ip_address')
    list_filter = ('device_type','country')
    search_fields = ('ip_address','browser','country')



# Register your models here.
