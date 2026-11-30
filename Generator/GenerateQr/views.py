
import base64
import uuid
from django.db.models import Count
from django.urls import reverse
import ipaddress
from django.utils import timezone

from django.shortcuts import render,redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

from Generator import settings

from .forms import QrGeneratorForm, QRDesignForm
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

def qr_redirect(request, short_code):
    qr_code = get_object_or_404(
        QRcode,
        short_code=short_code,
        qr_mode=QRcode.QRMode.DYNAMIC,
        is_active=True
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


def qr_redirect(request, short_code):
    qr_code = get_object_or_404(
        QRcode,
        short_code=short_code,
        qr_mode=QRcode.QRMode.DYNAMIC,
        is_active=True
    )

    user_agent = request.META.get('HTTP_USER_AGENT', '')

    QRScan.objects.create(
        qr_code=qr_code,
        ip_address=get_scanner_ip(request),
        device_type=get_device_type(user_agent),
        browser=get_browser(user_agent),
        country='',  # Country lookup will be added separately.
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
from django.core.exceptions import ValidationError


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