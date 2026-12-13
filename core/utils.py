from PIL import Image, ImageDraw, ImageFont, ImageMath
from django.conf import settings
from io import BytesIO
from django.core.files.base import ContentFile
from .models import Enrollment, WebinarRegistration
import os
import secrets
from io import BytesIO
import arabic_reshaper
from bidi.algorithm import get_display
try:
    from PIL.features import check as _pil_check
    HAS_RAQM = _pil_check('raqm')
except Exception:
    HAS_RAQM = False

FONT_PATH = "static/fonts/YekanBakh-VF.woff2"

def generate_unique_tracking_code():
    """کد ۷ رقمی یکتا. با حداکثر ۲۰ تلاش."""
    for _ in range(20):
        code = ''.join(secrets.choice('0123456789') for _ in range(7))
        if (not Enrollment.objects.filter(tracking_code=code).exists()
                and not WebinarRegistration.objects.filter(certificate_tracking_code=code).exists()):
            return code
    raise RuntimeError('نتونستم کد رهگیری یکتا پیدا کنم')

def to_persian_digits(text):
    return str(text).translate(
        str.maketrans(
            '0123456789',
            '۰۱۲۳۴۵۶۷۸۹'
        )
    )
    
def prepare_persian_text(text):
    """آماده‌سازی متن فارسی برای Pillow"""
    reshaped = arabic_reshaper.reshape(str(text))
    displayed = get_display(reshaped)
    if HAS_RAQM:
        return displayed[::-1]
    return displayed

def prepare_persian_tr(text):
    """آماده‌سازی متن فارسی برای Pillow"""
    reshaped = arabic_reshaper.reshape(str(text))
    displayed = get_display(reshaped)

    if HAS_RAQM:
        # اعداد را قبل از reverse دوباره reverse می‌کنیم
        import re
        displayed = re.sub(
            r'[۰-۹]+',
            lambda m: m.group(0)[::-1],
            displayed
        )

        return displayed[::-1]

    return displayed


def load_font(size, weight=400):
    """
    لود Yekan Bakh Variable Font
    weight:
        100 = Thin
        200 = ExtraLight
        300 = Light
        400 = Regular
        500 = Medium
        600 = SemiBold
        700 = Bold
        800 = ExtraBold
        900 = Black
    """

    font = ImageFont.truetype(
        FONT_PATH,
        size
    )

    # انتخاب وزن Variable Font
    try:
        font.set_variation_by_axes([weight])
    except Exception:
        pass

    return font


def draw_centered_text(draw, text, center_x, y, font, fill='black', direction=None):
    """
    متن را حول یک نقطه X مشخص، به صورت وسط‌چین قرار می‌دهد.
    """

    bbox = draw.textbbox(
        (0, 0),
        text,
        font=font
    )

    text_width = bbox[2] - bbox[0]

    x = center_x - (text_width / 2)

    kwargs = {'fill': fill, 'font': font}
    
    if direction and HAS_RAQM:
        kwargs['direction'] = direction

    draw.text((x, y), text, **kwargs)

def generate_certificate_for_student(enrollment, base_template_path=None):
    """
    ساخت مدرک دانشجو.
    نام و کد ملی با فونت، سایز و وزن متفاوت نوشته می‌شوند.
    """
    student = enrollment.student
    bootcamp = enrollment.bootcamp
    
    if not enrollment.tracking_code:
        enrollment.tracking_code = generate_unique_tracking_code()
        enrollment.save(update_fields=['tracking_code'])

    
    if base_template_path is None:
        if bootcamp.certificate_template:
            base_template_path = bootcamp.certificate_template.path
        else:
            base_template_path = os.path.join(
                settings.MEDIA_ROOT, 'preview', 'preview_signature.webp'
            )
            
    from .certificate_render import render_certificate

    # نام/کد ملی/کد رهگیری با همان رندر مشترکِ وبینارها نوشته می‌شود (certificate_render.py)
    return render_certificate(
        base_template_path,
        enrollment.cert_name_fa,
        student.national_code,
        enrollment.tracking_code,
        f"cert_{enrollment.bootcamp.slug}_{enrollment.pk}.webp",
    )


def remove_white_background(image, threshold=240, opacity=0.5):
    """
    پسزمینه سفید (یا نزدیک به سفید) را شفاف میکند - روش جایگزین
    """
    if image.mode != 'RGBA':
        image = image.convert('RGBA')
    
    # دریافت دادهها
    datas = image.getdata()
    new_data = []
    
    for item in datas:
        # اگر رنگ نزدیک به سفید بود، شفاف کن
        if item[0] > threshold and item[1] > threshold and item[2] > threshold:
            new_data.append((255, 255, 255, 0))  # شفاف کامل
        else:
            new_alpha = int(item[3] * opacity)  # کاهش opacity
            new_data.append((item[0], item[1], item[2], new_alpha))
    
    image.putdata(new_data)
    return image

def preview_signature_on_template(signature_image_path, template_path='static/img/certificate_template.webp'):
    """
    فقط امضا را روی قالب خالی مدرک می‌چسباند (بدون نام و کد ملی)
    برای پیشنمایش در پنل مدیریت
    """
    # باز کردن قالب
    template = Image.open(template_path).convert('RGBA')
    
    # باز کردن امضا
    sig = Image.open(signature_image_path).convert('RGBA')
    sig = remove_white_background(sig)
    
    # تغییر اندازه امضا (همان اندازه‌ای که در مدرک نهایی استفاده میشود)
    target_width = 220
    aspect_ratio = sig.width / sig.height
    target_height = int(target_width / aspect_ratio)
    sig = sig.resize((target_width, target_height), Image.LANCZOS)
    
    # موقعیت چپ پایین (با فاصله ۵۰ پیکسل از لبهها)
    margin_x = 180
    margin_y = 35
    position = (margin_x, template.height - sig.height - margin_y)
    
    # چسباندن امضا روی قالب
    template.paste(sig, position, sig)
    
    preview_dir = os.path.join(settings.MEDIA_ROOT, 'preview')
    os.makedirs(preview_dir, exist_ok=True)
    preview_path = os.path.join(preview_dir, 'preview_signature.webp')
    template.convert('RGB').save(preview_path, 'JPEG', quality=90)
    
    return os.path.join(settings.MEDIA_URL, 'preview', 'preview_signature.webp')
