
import qrcode

from io import BytesIO
from PIL import Image

from qrcode.constants import (
    ERROR_CORRECT_L,
    ERROR_CORRECT_M,
    ERROR_CORRECT_Q,
    ERROR_CORRECT_H,
)

from qrcode.image.styledpil import StyledPilImage

from qrcode.image.styles.moduledrawers import (
    SquareModuleDrawer,
    CircleModuleDrawer,
    RoundedModuleDrawer,
)

from qrcode.image.styles.colormasks import SolidFillColorMask
from qrcode.image.svg import SvgPathImage


ERROR_LEVELS = {
    'L': ERROR_CORRECT_L,
    'M': ERROR_CORRECT_M,
    'Q': ERROR_CORRECT_Q,
    'H': ERROR_CORRECT_H,
}


MODULE_STYLES = {
    'SQUARE': SquareModuleDrawer,
    'DOTS': CircleModuleDrawer,
    'CIRCLE': RoundedModuleDrawer,
}


EYE_STYLES = {
    'SQUARE': SquareModuleDrawer,
    'CIRCLE': CircleModuleDrawer,
}


def hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip('#')

    return tuple(
        int(hex_color[i:i + 2], 16)
        for i in (0, 2, 4)
    )


def get_qr_settings(design=None):
    foreground = '#000000'
    background = '#FFFFFF'
    size = 300
    error_correction = ERROR_CORRECT_H

    module_style = SquareModuleDrawer
    eye_style = SquareModuleDrawer
    logo = None

    if design:
        foreground = design.foreground
        background = design.background
        size = design.qr_size

        error_correction = ERROR_LEVELS.get(
            design.error_correction,
            ERROR_CORRECT_H
        )

        module_style = MODULE_STYLES.get(
            design.module_style,
            SquareModuleDrawer
        )

        eye_style = EYE_STYLES.get(
            design.eye_style,
            SquareModuleDrawer
        )

        logo = design.logo

    return (
        foreground,
        background,
        size,
        error_correction,
        module_style,
        eye_style,
        logo,
    )


def generate_qr(data, design=None):
    (
        foreground,
        background,
        size,
        error_correction,
        module_style,
        eye_style,
        logo,
    ) = get_qr_settings(design)

    foreground_rgb = hex_to_rgb(foreground)
    background_rgb = hex_to_rgb(background)

    qr = qrcode.QRCode(
        version=None,
        error_correction=error_correction,
        box_size=10,
        border=4,
    )

    qr.add_data(data)
    qr.make(fit=True)

    embedded_image = None

    if logo:
        with logo.open('rb') as logo_file:
            embedded_image = Image.open(logo_file).convert('RGBA')

    image = qr.make_image(
        image_factory=StyledPilImage,
        module_drawer=module_style(),
        eye_drawer=eye_style(),
        color_mask=SolidFillColorMask(
            front_color=foreground_rgb,
            back_color=background_rgb,
        ),
        embedded_image=embedded_image,
        embedded_image_ratio=0.20,
    ).convert('RGB')

    image = image.resize(
        (size, size),
        Image.Resampling.LANCZOS
    )

    buffer = BytesIO()

    image.save(buffer, format='PNG')

    buffer.seek(0)

    return buffer


def generate_qr_svg(data, design=None):
    (
        foreground,
        background,
        size,
        error_correction,
        module_style,
        eye_style,
        logo,
    ) = get_qr_settings(design)

    qr = qrcode.QRCode(
        version=None,
        error_correction=error_correction,
        box_size=10,
        border=4,
    )

    qr.add_data(data)
    qr.make(fit=True)

    image = qr.make_image(
        image_factory=SvgPathImage,
        fill_color=foreground,
        back_color=background,
    )

    buffer = BytesIO()

    image.save(buffer)

    buffer.seek(0)

    return buffer
