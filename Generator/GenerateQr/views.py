
import base64

from django.shortcuts import render,redirect
from django.contrib.auth.decorators import login_required

from .forms import QrGeneratorForm, QRDesignForm
from .models import QRcode, QRDesign
from .services.qr_generator import generate_qr, generate_qr_svg
from django.shortcuts import get_object_or_404
from django.http import HttpResponse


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

            content = form.cleaned_data['content'].strip()

            # Determine QR type
            if content.lower().startswith(('http://', 'https://')):
                qr_type = QRcode.QRType.URL
            else:
                qr_type = QRcode.QRType.TEXT

            # Save QR code
            saved_qr = QRcode.objects.create(
                user=request.user,
                name=content[:200],
                qr_type=qr_type,
                qr_mode=QRcode.QRMode.STATIC,
                content=content,
            )

            # Save QR design
            design = design_form.save(commit=False)
            design.qr_code = saved_qr
            design.save()

            # Generate customized QR image
            image_buffer = generate_qr(content, design)

            qr_image = base64.b64encode(
                image_buffer.getvalue()
            ).decode('ascii')

    context = {
        'form': form,
        'design_form': design_form,
        'qr_image': qr_image,
        'saved_qr': saved_qr,
    }

    return render(
        request,
        'GenerateQr/generator.html',
        context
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