from django.urls import path
from GenerateQr import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('generator',views.qr_generator,name='Qr_generator'),
    path('history',views.qr_history,name = 'Qr_history'),
    path('histor/<int:pk>',views.qr_detail,name ='Qr_detail'),
    path('history/<int:pk>/delete',views.qr_delete,name = 'Qr_delete'),
    path('histpry/<int:pk>/edit',views.qr_edit,name= 'Qr_edit'),
     path('history/<int:pk>/download/png/', views.download_qr_png, name='download_qr_png'),
    path('history/<int:pk>/download/svg/', views.download_qr_svg, name='download_qr_svg'),
    path('r/<str:short_code>/', views.qr_redirect, name='qr_redirect'),
    path('analytics/', views.qr_analytics, name='qr_analytics'),
    path('register/', views.register, name='register'),
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('verify-email/<uidb64>/<token>/',views.verify_email,name='verify_email'),
    path(
    'resend-verification/',views.resend_verification,name='resend_verification'),

    path(
    'password-reset/',
    auth_views.PasswordResetView.as_view(
        template_name='GenerateQr/password_reset.html',
        email_template_name='GenerateQr/password_reset_email.html',
        subject_template_name='GenerateQr/password_reset_subject.txt',
        success_url='/password-reset/done/'
    ),
    name='password_reset'
),

path(
    'password-reset/done/',
    auth_views.PasswordResetDoneView.as_view(
        template_name='GenerateQr/password_reset_done.html'
    ),
    name='password_reset_done'
),

path(
    'reset/<uidb64>/<token>/',
    auth_views.PasswordResetConfirmView.as_view(
        template_name='GenerateQr/password_reset_confirm.html',
        success_url='/reset/done/'
    ),
    name='password_reset_confirm'
),

path(
    'reset/done/',
    auth_views.PasswordResetCompleteView.as_view(
        template_name='GenerateQr/password_reset_complete.html'
    ),
    name='password_reset_complete'
),

path('', views.home, name='home'),
path(
    'super-dashboard/',
    views.super_dashboard,
    name='super_dashboard'
),

path(
    'super-dashboard/users/',
    views.super_users,
    name='super_users'
),
path(
    'super-dashboard/users/create/',
    views.super_user_create,
    name='super_user_create'
),

path(
    'super-dashboard/users/<int:pk>/edit/',
    views.super_user_edit,
    name='super_user_edit'
),
path(
    'super-dashboard/users/<int:pk>/delete/',
    views.super_user_delete,
    name='super_user_delete'
),

path(
    'super-dashboard/qr-codes/',
    views.super_qr_codes,
    name='super_qr_codes'
),

path(
    'super-dashboard/qr-codes/<int:pk>/edit/',
    views.super_qr_edit,
    name='super_qr_edit'
),
path(
    'super-dashboard/qr-codes/<int:pk>/delete/',
    views.super_qr_delete,
    name='super_qr_delete'
),

path(
    'super-dashboard/qr-designs/',
    views.super_qr_designs,
    name='super_qr_designs'
),
path(
    'super-dashboard/qr-designs/<int:pk>/edit/',
    views.super_qr_design_edit,
    name='super_qr_design_edit'
),

path(
    'super-dashboard/qr-designs/<int:pk>/delete/',
    views.super_qr_design_delete,
    name='super_qr_design_delete'
),

path(
    'super-dashboard/qr-scans/',
    views.super_qr_scans,
    name='super_qr_scans'
),

path(
    'super-dashboard/qr-scans/<int:pk>/delete/',
    views.super_qr_scan_delete,
    name='super_qr_scan_delete'
),


path(
    'super-dashboard/qr-scans/<int:pk>/',
    views.super_qr_scan_detail,
    name='super_qr_scan_detail'
),

    ]