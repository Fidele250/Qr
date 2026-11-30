
import base64
import uuid
from django.db.models import Count
from django.urls import reverse
import ipaddress
from django.utils import timezone

from django.shortcuts import render,redirect
from django.contrib.auth.decorators import login_required,login_not_required
from django.views.decorators.http import require_POST

from Generator import settings

from .forms import QrGeneratorForm, QRDesignForm, SuperQRcodeUpdateForm, SuperUserCreateForm,SuperUserUpdateForm, SuperQRDesignUpdateForm
from .models import QRcode, QRDesign
from .services.qr_generator import generate_qr, generate_qr_svg
from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from django.contrib.auth import get_user_model, login,logout,authenticate
from django.contrib import messages
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.core.paginator import Paginator
from django.db.models import Q
from django.contrib.gis.geoip2 import GeoIP2



def home(request):
    if request.user.is_authenticated:
        return redirect('home')

    return render(request, 'GenerateQr/home.html')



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
            qr_mode = form.cleaned_data['qr_mode']
            name = form.cleaned_data['name'] or content[:200]

            
            if qr_mode == QRcode.QRMode.DYNAMIC:
                qr_type = QRcode.QRType.URL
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
                    qr_type=qr_type,
                    qr_mode=qr_mode,
                    content=qr_payload,
                    destination_url=content,
                    short_code=short_code,
                )


            else:
                if content.lower().startswith(
                    ('http://', 'https://')
                ):
                    qr_type = QRcode.QRType.URL
                else:
                    qr_type = QRcode.QRType.TEXT

                saved_qr = QRcode.objects.create(
                    user=request.user,
                    name=name,
                    qr_type=qr_type,
                    qr_mode=qr_mode,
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
        {
            'qr_preview': qr_preview,
        }
    )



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


@login_required
def qr_delete(request, pk):
    qr_code = get_object_or_404(
        QRcode,
        pk=pk,
        user=request.user
    )

    if request.method == 'POST':
        qr_code.delete()
        return redirect('Qr_history')

    return render(
        request,
        'GenerateQr/delete.html',
        {'qr_code': qr_code}
    )


@login_required
def qr_edit(request, pk):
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
            content = form.cleaned_data['content'].strip()

            qr_code.content = content
            qr_code.name = content[:200]

            if content.lower().startswith(('http://', 'https://')):
                qr_code.qr_type = QRcode.QRType.URL
            else:
                qr_code.qr_type = QRcode.QRType.TEXT

            qr_code.save()

            updated_design = design_form.save(commit=False)
            updated_design.qr_code = qr_code
            updated_design.save()

            return redirect('Qr_detail', pk=qr_code.pk)

    else:
        form = QrGeneratorForm(initial={
            'content': qr_code.content
        })

        design_form = QRDesignForm(instance=design)

    return render(
        request,
        'GenerateQr/edit.html',
        {
            'qr_code': qr_code,
            'form': form,
            'design_form': design_form,
        }
    )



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
@login_not_required
def qr_redirect(request, short_code):
    qr_code = get_object_or_404(
        QRcode,
        short_code=short_code,
        qr_mode=QRcode.QRMode.DYNAMIC,
        is_active=True
    )

    user_agent = request.META.get('HTTP_USER_AGENT', '')
    ip_address = get_scanner_ip(request)
    country = ''

    if ip_address:
        try:
            geo = GeoIP2()
            country = geo.country_name(ip_address) or ''
        except Exception:
            country = ''

    QRScan.objects.create(
        qr_code=qr_code,
        ip_address=ip_address,
        device_type=get_device_type(user_agent),
        browser=get_browser(user_agent),
        country=country,
    )

    return redirect(qr_code.destination_url)



import ipaddress

from .models import QRcode, QRScan


def get_scanner_ip(request):
    """
    Get the direct connection IP.
    Do not trust forwarded headers unless your proxy is configured.
    """
    ip = request.META.get('REMOTE_ADDR')

    if not ip:
        return None

    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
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


@login_required
def qr_redirect(request, short_code):
    qr_code = get_object_or_404(
        QRcode,
        short_code=short_code,
        qr_mode=QRcode.QRMode.DYNAMIC,
        is_active=True
    )

    user_agent = request.META.get('HTTP_USER_AGENT', '')

    # Detect scanner country from IP address
    ip_address = get_scanner_ip(request)
    country = ''

    if ip_address:
        try:
            geo = GeoIP2()
            country = geo.country_name(ip_address) or ''
        except Exception:
            country = ''

    # Save scan information
    QRScan.objects.create(
        qr_code=qr_code,
        ip_address=ip_address,
        device_type=get_device_type(user_agent),
        browser=get_browser(user_agent),
        country=country,
    )

    return redirect(qr_code.destination_url)




@login_required
def qr_analytics(request):
    user_qrs = QRcode.objects.filter(user=request.user)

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




from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError


def register(request):
    if request.user.is_authenticated:
        return redirect('Qr_generator')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        User = get_user_model()

        if not email or not username or not password:
            messages.error(request, 'All fields should be filled.')

        elif password != confirm_password:
            messages.error(request, 'Passwords did not match.')

        elif User.objects.filter(username__iexact=username).exists():
            messages.error(request, 'Username already exists.')

        elif User.objects.filter(email__iexact=email).exists():
            messages.error(request, 'Email already registered.')

        else:
            user = User(username=username, email=email)

            try:
                validate_password(password, user=user)

                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    is_active=False
                )

                uid = urlsafe_base64_encode(force_bytes(user.pk))
                token = default_token_generator.make_token(user)

                verification_url = request.build_absolute_uri(
                    reverse(
                        'verify_email',
                        kwargs={
                            'uidb64': uid,
                            'token': token,
                        }
                    )
                )

                send_mail(
                    'Verify your QR Generator account',
                    f'Hello {username},\n\n'
                    f'Please verify your email by clicking this link:\n'
                    f'{verification_url}\n\n'
                    'If you did not create this account, ignore this email.',
                    settings.DEFAULT_FROM_EMAIL,
                    [email],
                    fail_silently=False,
                )

                messages.success(
                    request,
                    'Registration successful! Check your email to activate your account.'
                )

                return redirect('login')

            except ValidationError as error:
                for message in error.messages:
                    messages.error(request, message)

    return render(request, 'GenerateQr/register.html')




def verify_email(request, uidb64, token):
    User = get_user_model()

    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)

    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):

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


def resend_verification(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()

        User = get_user_model()

        user = User.objects.filter(
            email__iexact=email,
            is_active=False
        ).first()

        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)

            verification_url = request.build_absolute_uri(
                reverse(
                    'verify_email',
                    kwargs={
                        'uidb64': uid,
                        'token': token,
                    }
                )
            )

            send_mail(
                'Verify your QR Generator account',
                f'Hello {user.username},\n\n'
                f'Please verify your email using this link:\n'
                f'{verification_url}',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False,
            )

        messages.success(
            request,
            'If an unverified account exists with that email, '
            'a verification link has been sent.'
        )

        return redirect('login')

    return redirect('login')



def user_login(request):
    if request.user.is_authenticated:
        return redirect('Qr_generator')

    if request.method == 'POST':
        username_or_email = request.POST.get(
            'username', ''
        ).strip()

        password = request.POST.get('password', '')

        cache_key = f'login_attempts_{username_or_email.lower()}'
        attempts = cache.get(cache_key, 0)

        # Block login after 5 failed attempts
        if attempts >= 5:
            messages.error(
                request,
                'Too many failed login attempts. Please wait 5 minutes.'
            )
            return render(request, 'GenerateQr/login.html')

        User = get_user_model()

        user = authenticate(
            request,
            username=username_or_email,
            password=password
        )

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

        if user is not None:
            cache.delete(cache_key)
            login(request, user)

            messages.success(request, 'Welcome back!')
            return redirect('Qr_generator')

        # Record failed attempt
        attempts += 1
        cache.set(cache_key, attempts, timeout=300)

        messages.error(
            request,
            'Invalid username/email or password.'
        )

    return render(request, 'GenerateQr/login.html')





@require_POST
def user_logout(request):
    logout(request)
    messages.success(request,'Logged out')
    return redirect('login')



from django.core.cache import cache
@require_POST
def resend_verification(request):
    email = request.POST.get('email', '').strip().lower()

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
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        verification_url = request.build_absolute_uri(
            reverse(
                'verify_email',
                kwargs={'uidb64': uid, 'token': token}
            )
        )

        send_mail(
            'Verify your QR Generator account',
            f'Hello {user.username},\n\n'
            f'Please verify your email using this link:\n'
            f'{verification_url}',
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )

    cache.set(cache_key, True, timeout=60)

    messages.success(
        request,
        'If an unverified account exists with that email, '
        'a verification link has been sent.'
    )

    return redirect('login')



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
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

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

    form = SuperUserCreateForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        form.save()

        messages.success(request, 'User created successfully.')
        return redirect('super_users')

    return render(
        request,
        'GenerateQr/super_user_form.html',
        {'form': form, 'page_title': 'Create User'}
    )



@login_required
def super_user_edit(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied

    User = get_user_model()
    account = get_object_or_404(User, pk=pk)

    form = SuperUserUpdateForm(
        request.POST or None,
        instance=account
    )

    if request.method == 'POST' and form.is_valid():
        form.save()

        messages.success(request, 'User updated successfully.')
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
    account = get_object_or_404(User, pk=pk)

    # Prevent deleting the currently logged-in superuser.
    if account.pk == request.user.pk:
        messages.error(request, 'You cannot delete your own account here.')
        return redirect('super_users')

    if request.method == 'POST':
        account.delete()
        messages.success(request, 'User deleted successfully.')
        return redirect('super_users')

    return render(
        request,
        'GenerateQr/super_user_confirm_delete.html',
        {'account': account}
    )



@login_required
def super_qr_codes(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    search_query = request.GET.get('q', '').strip()

    qr_codes = QRcode.objects.select_related('user').all()

    if search_query:
        qr_codes = qr_codes.filter(
            Q(name__icontains=search_query) |
            Q(content__icontains=search_query) |
            Q(user__username__icontains=search_query) |
            Q(short_code__icontains=search_query)
        )

    paginator = Paginator(qr_codes, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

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

    qr = get_object_or_404(QRcode, pk=pk)

    form = SuperQRcodeUpdateForm(
        request.POST or None,
        instance=qr
    )

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'QR Code updated successfully.')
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

    qr = get_object_or_404(QRcode, pk=pk)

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


@login_required
def super_qr_designs(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    search_query = request.GET.get('q', '').strip()

    designs = QRDesign.objects.select_related('qr_code', 'qr_code__user').all()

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
    page_obj = paginator.get_page(request.GET.get('page'))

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

    design = get_object_or_404(QRDesign, pk=pk)

    form = SuperQRDesignUpdateForm(
        request.POST or None,
        request.FILES or None,
        instance=design
    )

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'QR Design updated successfully.')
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

    design = get_object_or_404(QRDesign, pk=pk)

    if request.method == 'POST':
        design.delete()
        messages.success(request, 'QR Design deleted successfully.')
        return redirect('super_qr_designs')

    return render(
        request,
        'GenerateQr/super_qr_design_confirm_delete.html',
        {'design': design}
    )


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
    page_obj = paginator.get_page(request.GET.get('page'))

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

    scan = get_object_or_404(QRScan, pk=pk)

    if request.method == 'POST':
        scan.delete()
        messages.success(request, 'QR scan record deleted successfully.')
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
        QRScan.objects.select_related('qr_code', 'qr_code__user'),
        pk=pk
    )

    return render(
        request,
        'GenerateQr/super_qr_scan_detail.html',
        {'scan': scan}
    )


