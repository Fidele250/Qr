from django.urls import path
from GenerateQr import views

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
    ]