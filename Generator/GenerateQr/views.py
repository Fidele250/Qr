
import base64
import ipaddress
import re
import uuid
import json

import geoip2.database

from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
)
from django.contrib.auth.decorators import login_required, login_not_required
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.http import JsonResponse
from firebase_admin import exceptions as firebase_exceptions
from GenerateQr.firebase_utils import verify_firebase_token
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_POST

from .forms import (
    QrGeneratorForm,
    QRDesignForm,
    SuperQRcodeUpdateForm,
    SuperUserCreateForm,
    SuperUserUpdateForm,
    SuperQRDesignUpdateForm,
)
from .models import QRcode, QRDesign, QRScan
from .services.qr_generator import generate_qr, generate_qr_svg



# ---------------------------------------------------------
# HOME
# ---------------------------------------------------------

def home(request):
    if request.user.is_authenticated:
        return redirect('Qr_generator')

    preview_content = 'https://example.com'
    image_buffer = generate_qr(preview_content)

    qr_preview = base64.b64encode(
        image_buffer.getvalue()
    ).decode('ascii')

    return render(
        request,
        'GenerateQr/home.html',
        {'qr_preview': qr_preview}
    )


# ---------------------------------------------------------
# QR GENERATOR
# ---------------------------------------------------------

@login_required
def qr_generator(request):
    form = QrGeneratorForm(request.POST or None)

    design_form = QRDesignForm(
        request.POST or None,
        request.FILES or None
    )

    qr_image = None
    saved_qr = None

    if request.method == 'POST':
        if form.is_valid() and design_form.is_valid():

            content = form.cleaned_data['content']
            qr_type = form.cleaned_data['qr_type']
            qr_mode = form.cleaned_data['qr_mode']

            name = (
                form.cleaned_data.get('name') or content[:200]
            )

            short_code = None
            destination_url = ''

            if qr_mode == QRcode.QRMode.DYNAMIC:

                short_code = uuid.uuid4().hex[:10]

                qr_payload = request.build_absolute_uri(
                    reverse(
                        'qr_redirect',
                        kwargs={'short_code': short_code}
                    )
                )

                saved_qr = QRcode.objects.create(
                    user=request.user,
                    name=name,
                    qr_type=QRcode.QRType.URL,
                    qr_mode=QRcode.QRMode.DYNAMIC,
                    content=qr_payload,
                    destination_url=content,
                    short_code=short_code,
                )

            else:
                saved_qr = QRcode.objects.create(
                    user=request.user,
                    name=name,
                    qr_type=qr_type,
                    qr_mode=QRcode.QRMode.STATIC,
                    content=content,
                )

            design = design_form.save(commit=False)
            design.qr_code = saved_qr
            design.save()

            image_buffer = generate_qr(
                saved_qr.content,
                design
            )

            qr_image = base64.b64encode(
                image_buffer.getvalue()
            ).decode('ascii')

    return render(
        request,
        'GenerateQr/generator.html',
        {
            'form': form,
            'design_form': design_form,
            'qr_image': qr_image,
            'saved_qr': saved_qr,
        }
    )


# ---------------------------------------------------------
# QR EDIT HELPERS
# ---------------------------------------------------------

def _unescape_qr_value(value):
    """Restore escaped values used in generated QR payloads."""
    return (
        value.replace('\\n', '\n')
        .replace('\\;', ';')
        .replace('\\,', ',')
        .replace('\\:', ':')
        .replace('\\"', '"')
        .replace('\\\\', '\\')
    )


def _parse_vcard(content):
    data = {}

    for line in content.splitlines():
        if ':' not in line:
            continue

        key, value = line.split(':', 1)
        key = key.split(';', 1)[0].upper()

        if key in ('FN', 'ORG', 'TEL', 'EMAIL', 'URL'):
            data[key] = _unescape_qr_value(value)

    return {
        'full_name': data.get('FN', ''),
        'organization': data.get('ORG', ''),
        'vcard_phone': data.get('TEL', ''),
        'email': data.get('EMAIL', ''),
        'website': data.get('URL', ''),
    }


def _parse_wifi(content):
    data = {}

    parts = re.split(r'(?<!\\);', content)

    for part in parts:
        if ':' not in part:
            continue

        key, value = part.split(':', 1)
        data[key] = _unescape_qr_value(value)

    security = data.get('T', 'WPA')

    if security not in ('WPA', 'WEP', 'nopass'):
        security = 'WPA'

    return {
        'wifi_ssid': data.get('S', ''),
        'wifi_password': data.get('P', ''),
        'wifi_security': security,
        'hidden_ssid': data.get('H', '').lower() == 'true',
    }


def _get_qr_initial_data(qr_code):
    """
    Reconstruct the creation form's fields from an existing QR record.
    """

    initial = {
        'name': qr_code.name,
        'qr_type': qr_code.qr_type,
        'qr_mode': qr_code.qr_mode,
    }

    # Dynamic QR codes store the destination separately.
    if qr_code.qr_mode == QRcode.QRMode.DYNAMIC:
        initial['qr_type'] = QRcode.QRType.URL
        initial['url'] = qr_code.destination_url
        return initial

    content = qr_code.content

    if qr_code.qr_type == QRcode.QRType.URL:
        initial['url'] = content

    elif qr_code.qr_type == QRcode.QRType.TEXT:
        initial['text'] = content

    elif qr_code.qr_type == QRcode.QRType.VCARD:
        initial.update(_parse_vcard(content))

    elif qr_code.qr_type == QRcode.QRType.WIFI:
        initial.update(_parse_wifi(content))

    elif qr_code.qr_type == QRcode.QRType.EMAIL:
        parsed = urlsplit(content)
        params = parse_qs(parsed.query)

        initial['email_recipient'] = parsed.path
        initial['email_subject'] = params.get('subject', [''])[0]
        initial['email_message'] = params.get('body', [''])[0]

    elif qr_code.qr_type == QRcode.QRType.PHONE:
        initial['phone'] = content.removeprefix('tel:')

    elif qr_code.qr_type == QRcode.QRType.SMS:
        sms_content = content.removeprefix('SMSTO:')

        if ':' in sms_content:
            phone, message = sms_content.split(':', 1)
        else:
            phone, message = sms_content, ''

        initial['sms_phone'] = phone
        initial['sms_message'] = message

    elif qr_code.qr_type == QRcode.QRType.LOCATION:
        coordinates = content.removeprefix('geo:').split(',', 1)

        if len(coordinates) == 2:
            try:
                initial['latitude'] = float(coordinates[0])
                initial['longitude'] = float(coordinates[1])
            except ValueError:
                pass

    return initial


# ---------------------------------------------------------
# QR HISTORY
# ---------------------------------------------------------

@login_required
def qr_history(request):
    qr_codes = QRcode.objects.filter(
        user=request.user
    ).order_by('-created_at')

    return render(
        request,
        'GenerateQr/history.html',
        {'qr_codes': qr_codes}
    )


# ---------------------------------------------------------
# QR DETAIL
# ---------------------------------------------------------

@login_required
def qr_detail(request, pk):
    qr_code = get_object_or_404(
        QRcode,
        pk=pk,
        user=request.user
    )

    design = getattr(qr_code, 'design', None)

    image_buffer = generate_qr(
        qr_code.content,
        design
    )

    qr_image = base64.b64encode(
        image_buffer.getvalue()
    ).decode('ascii')

    return render(
        request,
        'GenerateQr/detail.html',
        {
            'qr_code': qr_code,
            'qr_image': qr_image,
        }
    )


# ---------------------------------------------------------
# QR DELETE
# ---------------------------------------------------------

@login_required
def qr_delete(request, pk):
    qr_code = get_object_or_404(
        QRcode,
        pk=pk,
        user=request.user
    )

    if request.method == 'POST':
        qr_code.delete()
        messages.success(request, 'QR code deleted successfully.')
        return redirect('Qr_history')

    return render(
        request,
        'GenerateQr/delete.html',
        {'qr_code': qr_code}
    )


# ---------------------------------------------------------
# QR EDIT
# ---------------------------------------------------------

@login_required
def qr_edit(request, pk):
    print("EDIT VIEW OPENED:", pk)
    qr_code = get_object_or_404(
        QRcode,
        pk=pk,
        user=request.user
    )

    design = getattr(qr_code, 'design', None)

    if request.method == 'POST':

        form = QrGeneratorForm(request.POST)

        design_form = QRDesignForm(
            request.POST,
            request.FILES,
            instance=design
        )

        if form.is_valid() and design_form.is_valid():

            content = form.cleaned_data['content']
            qr_type = form.cleaned_data['qr_type']
            qr_mode = form.cleaned_data['qr_mode']

            qr_code.name = (
                form.cleaned_data.get('name') or content[:200]
            )

            qr_code.qr_mode = qr_mode

            if qr_mode == QRcode.QRMode.DYNAMIC:

                # Keep the existing short code when editing.
                if not qr_code.short_code:
                    qr_code.short_code = uuid.uuid4().hex[:10]

                    qr_code.content = request.build_absolute_uri(
                        reverse(
                            'qr_redirect',
                            kwargs={
                                'short_code': qr_code.short_code
                            }
                        )
                    )

                qr_code.qr_type = QRcode.QRType.URL
                qr_code.destination_url = content

            else:
                qr_code.qr_type = qr_type
                qr_code.content = content
                qr_code.short_code = None
                qr_code.destination_url = ''

            qr_code.save()

            updated_design = design_form.save(commit=False)
            updated_design.qr_code = qr_code
            updated_design.save()

            messages.success(
                request,
                'QR code updated successfully.'
            )

            return redirect(
                'Qr_detail',
                pk=qr_code.pk
            )

    else:
        initial_data = _get_qr_initial_data(qr_code)

        form = QrGeneratorForm(initial=initial_data)

        design_form = QRDesignForm(
            instance=design
        )

    return render(
        request,
        'GenerateQr/edit.html',
        {
            'qr_code': qr_code,
            'form': form,
            'design_form': design_form,
        }
    )


# ---------------------------------------------------------
# DOWNLOAD QR PNG
# ---------------------------------------------------------

@login_required
def download_qr_png(request, pk):
    qr_code = get_object_or_404(
        QRcode,
        pk=pk,
        user=request.user
    )

    design = getattr(qr_code, 'design', None)
    buffer = generate_qr(qr_code.content, design)

    response = HttpResponse(
        buffer.getvalue(),
        content_type='image/png'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="qr-code-{pk}.png"'
    )

    return response


# ---------------------------------------------------------
# DOWNLOAD QR SVG
# ---------------------------------------------------------

@login_required
def download_qr_svg(request, pk):
    qr_code = get_object_or_404(
        QRcode,
        pk=pk,
        user=request.user
    )

    design = getattr(qr_code, 'design', None)
    buffer = generate_qr_svg(qr_code.content, design)

    response = HttpResponse(
        buffer.getvalue(),
        content_type='image/svg+xml'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="qr-code-{pk}.svg"'
    )

    return response


# ---------------------------------------------------------
# SCAN TRACKING HELPERS
# ---------------------------------------------------------
def get_scanner_ip(request):
    """
    Get the visitor IP forwarded by Render.
    """

    forwarded_for = request.META.get(
        'HTTP_X_FORWARDED_FOR',
        ''
    )

    if forwarded_for:
        # Render provides the client address first.
        ip = forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR', '')

    try:
        parsed_ip = ipaddress.ip_address(ip)

        if parsed_ip.is_global:
            return str(parsed_ip)

    except ValueError:
        pass

    return None

def get_device_type(user_agent):
    user_agent = user_agent.lower()

    if 'ipad' in user_agent or 'tablet' in user_agent:
        return QRScan.DeviceType.TABLET

    if any(device in user_agent for device in [
        'mobile', 'android', 'iphone', 'ipod'
    ]):
        return QRScan.DeviceType.MOBILE

    if user_agent:
        return QRScan.DeviceType.DESKTOP

    return QRScan.DeviceType.UNKNOWN


def get_browser(user_agent):
    browsers = [
        ('Edg/', 'Microsoft Edge'),
        ('OPR/', 'Opera'),
        ('Chrome/', 'Google Chrome'),
        ('Firefox/', 'Mozilla Firefox'),
        ('Safari/', 'Safari'),
    ]

    for marker, browser in browsers:
        if marker in user_agent:
            return browser

    return 'Unknown'


def get_country_from_ip(ip_address):
    """
    Look up a country using the installed GeoIP2 package
    and the local GeoLite2-Country database.
    """

    if not ip_address:
        return ''

    try:
        parsed_ip = ipaddress.ip_address(ip_address)

        if not parsed_ip.is_global:
            return ''

        database_path = (
            settings.GEOIP_PATH / 'GeoLite2-Country.mmdb'
        )

        with geoip2.database.Reader(str(database_path)) as reader:
            response = reader.country(ip_address)
            return response.country.name or ''

    except Exception:
        return ''


# ---------------------------------------------------------
# PUBLIC DYNAMIC QR REDIRECT
# ---------------------------------------------------------

@login_not_required
def qr_redirect(request, short_code):

    qr_code = get_object_or_404(
        QRcode,
        short_code=short_code,
        qr_mode=QRcode.QRMode.DYNAMIC,
        is_active=True
    )

    user_agent = request.META.get(
        'HTTP_USER_AGENT',
        ''
    )

    ip_address = get_scanner_ip(request)
    country = get_country_from_ip(ip_address)

    QRScan.objects.create(
        qr_code=qr_code,
        ip_address=ip_address,
        device_type=get_device_type(user_agent),
        browser=get_browser(user_agent),
        country=country,
    )

    return redirect(qr_code.destination_url)


# ---------------------------------------------------------
# QR ANALYTICS
# ---------------------------------------------------------

@login_required
def qr_analytics(request):

    user_qrs = QRcode.objects.filter(
        user=request.user
    )

    scans = QRScan.objects.filter(
        qr_code__user=request.user
    ).select_related('qr_code')

    total_qr_codes = user_qrs.count()
    total_scans = scans.count()

    today_scans = scans.filter(
        scanned_at__date=timezone.localdate()
    ).count()

    top_qr_codes = user_qrs.annotate(
        scan_count=Count('scans')
    ).order_by('-scan_count')[:5]

    device_stats = scans.values(
        'device_type'
    ).annotate(
        total=Count('id')
    ).order_by('-total')

    browser_stats = scans.values(
        'browser'
    ).annotate(
        total=Count('id')
    ).order_by('-total')

    recent_scans = scans.order_by('-scanned_at')[:20]

    context = {
        'total_qr_codes': total_qr_codes,
        'total_scans': total_scans,
        'today_scans': today_scans,
        'top_qr_codes': top_qr_codes,
        'device_stats': device_stats,
        'browser_stats': browser_stats,
        'recent_scans': recent_scans,
    }

    return render(
        request,
        'GenerateQr/analytics.html',
        context
    )



# ---------------------------------------------------------
# EMAIL VERIFICATION
# ---------------------------------------------------------

def verify_email(request, uidb64, token):

    User = get_user_model()

    try:
        uid = force_str(
            urlsafe_base64_decode(uidb64)
        )

        user = User.objects.get(pk=uid)

    except (
        TypeError,
        ValueError,
        OverflowError,
        User.DoesNotExist
    ):
        user = None

    if user is not None and default_token_generator.check_token(
        user,
        token
    ):

        user.is_active = True
        user.save(update_fields=['is_active'])

        messages.success(
            request,
            'Email verified successfully! You can now log in.'
        )

        return redirect('login')

    messages.error(
        request,
        'Verification link is invalid or has expired.'
    )

    return redirect('register')


# ---------------------------------------------------------
# RESEND VERIFICATION EMAIL
# ---------------------------------------------------------

@require_POST
def resend_verification(request):

    email = request.POST.get(
        'email', ''
    ).strip().lower()

    if not email:
        messages.error(
            request,
            'Please enter your registered email address.'
        )
        return redirect('login')

    cache_key = f'verification_resend_{email}'

    if cache.get(cache_key):
        messages.warning(
            request,
            'Please wait 60 seconds before requesting another email.'
        )
        return redirect('login')

    User = get_user_model()

    user = User.objects.filter(
        email__iexact=email,
        is_active=False
    ).first()

    if user:
        request.session['resend_verification_email'] = user.email

    cache.set(
        cache_key,
        True,
        timeout=60
    )

    messages.success(
        request,
        'If an unverified account exists with that email, you can request another verification email.'
    )

    return redirect('login')



@require_POST
def firebase_resend_verification(request):

    email = request.session.get(
        'resend_verification_email'
    )

    if not email:
        return JsonResponse({
            'success': False,
            'message': 'Please request verification again.'
        }, status=400)

    User = get_user_model()

    user = User.objects.filter(
        email__iexact=email,
        is_active=False
    ).first()

    if not user:
        request.session.pop(
            'resend_verification_email',
            None
        )

        return JsonResponse({
            'success': False,
            'message': 'No pending verification was found.'
        }, status=404)

    return JsonResponse({
        'success': True,
        'email': user.email
    })


# ---------------------------------------------------------
# LOGIN
# ---------------------------------------------------------


def user_login(request):

    if request.user.is_authenticated:
        return redirect('Qr_generator')

    if request.method == 'POST':

        username_or_email = request.POST.get(
            'username', ''
        ).strip()

        password = request.POST.get('password', '')

        cache_key = (
            f'login_attempts_{username_or_email.lower()}'
        )

        attempts = cache.get(cache_key, 0)

        if attempts >= 5:
            messages.error(
                request,
                'Too many failed login attempts. Please wait 5 minutes.'
            )

            return render(
                request,
                'GenerateQr/login.html'
            )

        User = get_user_model()

        # Find the account using username or email.
        candidate = User.objects.filter(
            username__iexact=username_or_email
        ).first()

        if candidate is None:
            candidate = User.objects.filter(
                email__iexact=username_or_email
            ).first()

        # Authenticate using the username.
        user = authenticate(
            request,
            username=username_or_email,
            password=password
        )

        # If username authentication fails, try email.
        if user is None:

            try:
                existing_user = User.objects.get(
                    email__iexact=username_or_email
                )

                user = authenticate(
                    request,
                    username=existing_user.get_username(),
                    password=password
                )

            except User.DoesNotExist:
                user = None

        # Handle inactive accounts.
        if user is None and candidate is not None:

            if candidate.check_password(password):

                if not candidate.is_active:

                    try:
                        from firebase_admin import auth

                        firebase_user = auth.get_user_by_email(
                            candidate.email
                        )

                        if firebase_user.email_verified:

                            candidate.is_active = True

                            candidate.save(
                                update_fields=['is_active']
                            )

                            # Authenticate again after activation.
                            user = authenticate(
                                request,
                                username=candidate.get_username(),
                                password=password
                            )

                        else:
                            messages.error(
                                request,
                                'Please verify your email before logging in.'
                            )

                            return render(
                                request,
                                'GenerateQr/login.html'
                            )

                    except auth.UserNotFoundError:

                        messages.error(
                            request,
                            'Your Firebase account could not be found. Please contact support.'
                        )

                        return render(
                            request,
                            'GenerateQr/login.html'
                        )

                    except Exception:

                        messages.error(
                            request,
                            'Email verification could not be checked. Please try again later.'
                        )

                        return render(
                            request,
                            'GenerateQr/login.html'
                        )

        if user is not None:

            cache.delete(cache_key)

            login(request, user)

            messages.success(
                request,
                'Welcome back!'
            )

            return redirect('Qr_generator')

        attempts += 1

        cache.set(
            cache_key,
            attempts,
            timeout=300
        )

        messages.error(
            request,
            'Invalid username/email or password.'
        )

    return render(
        request,
        'GenerateQr/login.html'
    )


# ---------------------------------------------------------
# LOGOUT
# ---------------------------------------------------------

@require_POST
def user_logout(request):

    logout(request)

    messages.success(
        request,
        'Logged out'
    )

    return redirect('login')


# ---------------------------------------------------------
# SUPERUSER DASHBOARD
# ---------------------------------------------------------

@login_required
def super_dashboard(request):

    if not request.user.is_superuser:
        raise PermissionDenied

    User = get_user_model()

    context = {
        'total_users': User.objects.count(),
        'total_qr_codes': QRcode.objects.count(),
        'total_designs': QRDesign.objects.count(),
        'total_scans': QRScan.objects.count(),
    }

    return render(
        request,
        'GenerateQr/super_dashboard.html',
        context
    )


# ---------------------------------------------------------
# SUPERUSER MANAGEMENT
# ---------------------------------------------------------

@login_required
def super_users(request):

    if not request.user.is_superuser:
        raise PermissionDenied

    User = get_user_model()

    search_query = request.GET.get('q', '').strip()

    users = User.objects.all().order_by('-date_joined')

    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query)
        )

    paginator = Paginator(users, 10)

    page_obj = paginator.get_page(
        request.GET.get('page')
    )

    return render(
        request,
        'GenerateQr/super_users.html',
        {
            'page_obj': page_obj,
            'search_query': search_query,
        }
    )


@login_required
def super_user_create(request):

    if not request.user.is_superuser:
        raise PermissionDenied

    form = SuperUserCreateForm(
        request.POST or None
    )

    if request.method == 'POST' and form.is_valid():

        form.save()

        messages.success(
            request,
            'User created successfully.'
        )

        return redirect('super_users')

    return render(
        request,
        'GenerateQr/super_user_form.html',
        {
            'form': form,
            'page_title': 'Create User',
        }
    )


@login_required
def super_user_edit(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    User = get_user_model()

    account = get_object_or_404(
        User,
        pk=pk
    )

    form = SuperUserUpdateForm(
        request.POST or None,
        instance=account
    )

    if request.method == 'POST' and form.is_valid():

        form.save()

        messages.success(
            request,
            'User updated successfully.'
        )

        return redirect('super_users')

    return render(
        request,
        'GenerateQr/super_user_form.html',
        {
            'form': form,
            'page_title': 'Edit User',
            'account': account,
        }
    )


@login_required
def super_user_delete(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    User = get_user_model()

    account = get_object_or_404(
        User,
        pk=pk
    )

    if account.pk == request.user.pk:
        messages.error(
            request,
            'You cannot delete your own account here.'
        )
        return redirect('super_users')

    if request.method == 'POST':

        account.delete()

        messages.success(
            request,
            'User deleted successfully.'
        )

        return redirect('super_users')

    return render(
        request,
        'GenerateQr/super_user_confirm_delete.html',
        {'account': account}
    )


# ---------------------------------------------------------
# SUPERUSER QR CODE MANAGEMENT
# ---------------------------------------------------------

@login_required
def super_qr_codes(request):

    if not request.user.is_superuser:
        raise PermissionDenied

    search_query = request.GET.get('q', '').strip()

    qr_codes = QRcode.objects.select_related(
        'user'
    ).all()

    if search_query:
        qr_codes = qr_codes.filter(
            Q(name__icontains=search_query) |
            Q(content__icontains=search_query) |
            Q(user__username__icontains=search_query) |
            Q(short_code__icontains=search_query)
        )

    paginator = Paginator(qr_codes, 10)

    page_obj = paginator.get_page(
        request.GET.get('page')
    )

    return render(
        request,
        'GenerateQr/super_qr_codes.html',
        {
            'page_obj': page_obj,
            'search_query': search_query,
        }
    )


@login_required
def super_qr_edit(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    qr = get_object_or_404(
        QRcode,
        pk=pk
    )

    form = SuperQRcodeUpdateForm(
        request.POST or None,
        instance=qr
    )

    if request.method == 'POST' and form.is_valid():

        form.save()

        messages.success(
            request,
            'QR Code updated successfully.'
        )

        return redirect('super_qr_codes')

    return render(
        request,
        'GenerateQr/super_qr_form.html',
        {
            'form': form,
            'qr': qr,
            'page_title': 'Edit QR Code',
        }
    )


@login_required
def super_qr_delete(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    qr = get_object_or_404(
        QRcode,
        pk=pk
    )

    if request.method == 'POST':

        qr.delete()

        messages.success(
            request,
            'QR Code and its related records deleted successfully.'
        )

        return redirect('super_qr_codes')

    return render(
        request,
        'GenerateQr/super_qr_confirm_delete.html',
        {'qr': qr}
    )


# ---------------------------------------------------------
# SUPERUSER QR DESIGN MANAGEMENT
# ---------------------------------------------------------

@login_required
def super_qr_designs(request):

    if not request.user.is_superuser:
        raise PermissionDenied

    search_query = request.GET.get('q', '').strip()

    designs = QRDesign.objects.select_related(
        'qr_code',
        'qr_code__user'
    ).all()

    if search_query:
        designs = designs.filter(
            Q(qr_code__name__icontains=search_query) |
            Q(qr_code__user__username__icontains=search_query) |
            Q(foreground__icontains=search_query) |
            Q(background__icontains=search_query) |
            Q(module_style__icontains=search_query) |
            Q(eye_style__icontains=search_query)
        )

    paginator = Paginator(designs, 10)

    page_obj = paginator.get_page(
        request.GET.get('page')
    )

    return render(
        request,
        'GenerateQr/super_qr_designs.html',
        {
            'page_obj': page_obj,
            'search_query': search_query,
        }
    )


@login_required
def super_qr_design_edit(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    design = get_object_or_404(
        QRDesign,
        pk=pk
    )

    form = SuperQRDesignUpdateForm(
        request.POST or None,
        request.FILES or None,
        instance=design
    )

    if request.method == 'POST' and form.is_valid():

        form.save()

        messages.success(
            request,
            'QR Design updated successfully.'
        )

        return redirect('super_qr_designs')

    return render(
        request,
        'GenerateQr/super_qr_design_form.html',
        {
            'form': form,
            'design': design,
            'page_title': 'Edit QR Design',
        }
    )


@login_required
def super_qr_design_delete(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    design = get_object_or_404(
        QRDesign,
        pk=pk
    )

    if request.method == 'POST':

        design.delete()

        messages.success(
            request,
            'QR Design deleted successfully.'
        )

        return redirect('super_qr_designs')

    return render(
        request,
        'GenerateQr/super_qr_design_confirm_delete.html',
        {'design': design}
    )


# ---------------------------------------------------------
# SUPERUSER QR SCAN MANAGEMENT
# ---------------------------------------------------------

@login_required
def super_qr_scans(request):

    if not request.user.is_superuser:
        raise PermissionDenied

    search_query = request.GET.get('q', '').strip()

    scans = QRScan.objects.select_related(
        'qr_code',
        'qr_code__user'
    ).all()

    if search_query:
        scans = scans.filter(
            Q(qr_code__name__icontains=search_query) |
            Q(qr_code__user__username__icontains=search_query) |
            Q(ip_address__icontains=search_query) |
            Q(country__icontains=search_query) |
            Q(device_type__icontains=search_query) |
            Q(browser__icontains=search_query)
        )

    paginator = Paginator(scans, 15)

    page_obj = paginator.get_page(
        request.GET.get('page')
    )

    return render(
        request,
        'GenerateQr/super_qr_scans.html',
        {
            'page_obj': page_obj,
            'search_query': search_query,
        }
    )


@login_required
def super_qr_scan_delete(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    scan = get_object_or_404(
        QRScan,
        pk=pk
    )

    if request.method == 'POST':

        scan.delete()

        messages.success(
            request,
            'QR scan record deleted successfully.'
        )

        return redirect('super_qr_scans')

    return render(
        request,
        'GenerateQr/super_qr_scan_confirm_delete.html',
        {'scan': scan}
    )


@login_required
def super_qr_scan_detail(request, pk):

    if not request.user.is_superuser:
        raise PermissionDenied

    scan = get_object_or_404(
        QRScan.objects.select_related(
            'qr_code',
            'qr_code__user'
        ),
        pk=pk
    )

    return render(
        request,
        'GenerateQr/super_qr_scan_detail.html',
        {'scan': scan}
    )




# ---------------------------------------------------------
# REGISTRATION
# ---------------------------------------------------------
# FIREBASE


def register(request):

    if request.user.is_authenticated:
        return redirect('Qr_generator')

    return render(
        request,
        'GenerateQr/register.html'
    )


@require_POST
def firebase_register(request):

    if request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'message': 'You are already logged in.'
        }, status=400)

    try:
        data = json.loads(request.body)

        username = data.get('username', '').strip()
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        id_token = data.get('id_token', '')

        if not all([username, email, password, id_token]):
            return JsonResponse({
                'success': False,
                'message': 'All fields are required.'
            }, status=400)

        # Verify that the request came from Firebase.
        decoded_token = verify_firebase_token(id_token)

        firebase_email = decoded_token.get('email', '').lower()

        if firebase_email != email:
            return JsonResponse({
                'success': False,
                'message': 'Firebase email does not match.'
            }, status=400)

        User = get_user_model()

        if User.objects.filter(
            username__iexact=username
        ).exists():
            return JsonResponse({
                'success': False,
                'message': 'Username already exists.'
            }, status=400)

        if User.objects.filter(
            email__iexact=email
        ).exists():
            return JsonResponse({
                'success': False,
                'message': 'Email already registered.'
            }, status=400)

        user = User(
            username=username,
            email=email
        )

        validate_password(password, user=user)

        User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_active=False
        )

        messages.success(
            request,
            'Registration successful! Check your email and verify your account before logging in.'
        )

        return JsonResponse({
            'success': True,
            'redirect_url': reverse('login')
        })

    except ValidationError as error:
        return JsonResponse({
            'success': False,
            'message': ' '.join(error.messages)
        }, status=400)

    except (ValueError, KeyError, json.JSONDecodeError):
        return JsonResponse({
            'success': False,
            'message': 'Invalid registration information.'
        }, status=400)

    except Exception:
        return JsonResponse({
            'success': False,
            'message': 'Registration could not be completed. Please try again.'
        }, status=400)

    

def password_reset_request(request):

    return render(
        request,
        'GenerateQr/password_reset.html'
    )

def firebase_password_reset_complete(request):

    return render(
        request,
        'GenerateQr/firebase_password_reset_complete.html'
    )

def password_reset_done(request):

    return render(
        request,
        'GenerateQr/password_reset_done.html'
    )

@require_POST
def firebase_sync_password(request):

    try:
        data = json.loads(request.body)

        id_token = data.get('id_token', '')
        new_password = data.get('new_password', '')

        if not id_token or not new_password:
            return JsonResponse({
                'success': False,
                'message': 'All fields are required.'
            }, status=400)

        decoded_token = verify_firebase_token(id_token)

        email = decoded_token.get('email', '').lower()

        if not email or not decoded_token.get('email_verified'):
            return JsonResponse({
                'success': False,
                'message': 'Verified Firebase authentication is required.'
            }, status=403)

        User = get_user_model()

        user = User.objects.filter(
            email__iexact=email,
            is_active=True
        ).first()

        if not user:
            return JsonResponse({
                'success': False,
                'message': 'No active Django account was found.'
            }, status=404)

        validate_password(new_password, user=user)

        user.set_password(new_password)

        user.save(update_fields=['password'])

        return JsonResponse({
            'success': True,
            'message': 'Password updated successfully.'
        })

    except ValidationError as error:
        return JsonResponse({
            'success': False,
            'message': ' '.join(error.messages)
        }, status=400)

    except (ValueError, KeyError, json.JSONDecodeError):
        return JsonResponse({
            'success': False,
            'message': 'Invalid request.'
        }, status=400)

    except Exception:
        return JsonResponse({
            'success': False,
            'message': 'Password synchronization failed. Please try again.'
        }, status=400)