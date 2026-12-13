"""
رندر مشترک «هویت» روی مدرک فارسی (نام، کد ملی، کد رهگیری) — برای دوره‌ها و وبینارها.

تنها جایی که مختصات و فونت‌های مدرک تعریف شده همین فایل است؛ هر تغییری اینجا، روی مدرک دوره‌ها و
مدرک وبینارها هم‌زمان اثر می‌گذارد. (تاریخ صدور جداست: certificate_dates.py و هنگام نمایش/دانلود زده می‌شود.)

مختصات برای قالب ۱۴۰۳×۹۹۲ است؛ اگر قالب آپلودشده اندازه‌ی دیگری داشته باشد، مختصات و فونت‌ها متناسب
مقیاس می‌شوند (برای ۱۴۰۳×۹۹۲ ضریب دقیقاً ۱ است و خروجی با قبل یکسان).
"""
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw

from .utils import (draw_centered_text, load_font, prepare_persian_text,
                    prepare_persian_tr, to_persian_digits)

BASE_SIZE = (1403, 992)
NAME_POS = (737, 470)       # مرکز افقی، y بالای متن
NAME_FONT = (70, 800)       # (اندازه، وزن)
CODE_POS = (935, 672)
CODE_FONT = (25, 400)
TRACK_POS = (210, 87)
TRACK_FONT = (19, 400)
TRACK_LABEL = 'کدرهگیری: '


def draw_identity(img, name, national_code, tracking_code):
    """نام، کد ملی و کد رهگیری را روی تصویر (PIL.Image با حالت RGB/RGBA) می‌نویسد."""
    sx, sy = img.size[0] / BASE_SIZE[0], img.size[1] / BASE_SIZE[1]
    d = ImageDraw.Draw(img)

    draw_centered_text(d, prepare_persian_text(name or ''), NAME_POS[0] * sx, NAME_POS[1] * sy,
                       direction='rtl', font=load_font(size=int(NAME_FONT[0] * sy), weight=NAME_FONT[1]))
    draw_centered_text(d, to_persian_digits(national_code or ''), CODE_POS[0] * sx, CODE_POS[1] * sy,
                       font=load_font(size=int(CODE_FONT[0] * sy), weight=CODE_FONT[1]))
    if tracking_code:
        text = prepare_persian_tr(TRACK_LABEL + to_persian_digits(tracking_code))
        draw_centered_text(d, text, TRACK_POS[0] * sx, TRACK_POS[1] * sy,
                           font=load_font(size=int(TRACK_FONT[0] * sy), weight=TRACK_FONT[1]))
    return img


def render_certificate(template_path, name, national_code, tracking_code, filename):
    """قالب را باز می‌کند، هویت را می‌نویسد و ContentFile (JPEG با کیفیت بالا) برمی‌گرداند."""
    img = Image.open(template_path).convert('RGBA')
    draw_identity(img, name, national_code, tracking_code)
    out = BytesIO()
    img.convert('RGB').save(out, format='JPEG', quality=95, optimize=True, subsampling=0)
    return ContentFile(out.getvalue(), name=filename)
