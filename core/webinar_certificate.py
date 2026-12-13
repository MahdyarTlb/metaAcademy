"""صدور مدرک وبینار (همیشه رایگان) روی قالبی که ادمین برای هر وبینار آپلود کرده."""
from io import BytesIO

from django.core.files.base import ContentFile
from django.utils import timezone
from PIL import Image, ImageDraw

from .utils import (draw_centered_text, generate_unique_tracking_code, load_font,
                    prepare_persian_text, prepare_persian_tr, to_persian_digits)

# همان مختصات قالب مدرک دوره‌ها (۱۴۰۳×۹۹۲)
NAME_POS = (737, 470)
CODE_POS = (935, 672)
TRACK_POS = (210, 87)
BASE_SIZE = (1403, 992)


def render(registration):
    webinar = registration.webinar
    img = Image.open(webinar.certificate_template.path).convert('RGB')
    sx, sy = img.size[0] / BASE_SIZE[0], img.size[1] / BASE_SIZE[1]
    d = ImageDraw.Draw(img)

    draw_centered_text(d, prepare_persian_text(registration.certificate_name),
                       NAME_POS[0] * sx, NAME_POS[1] * sy, direction='rtl',
                       font=load_font(size=int(70 * sy), weight=800))
    draw_centered_text(d, to_persian_digits(registration.student.national_code or ''),
                       CODE_POS[0] * sx, CODE_POS[1] * sy,
                       font=load_font(size=int(25 * sy), weight=400))
    if registration.certificate_tracking_code:
        text = prepare_persian_tr('کدرهگیری: ' + to_persian_digits(registration.certificate_tracking_code))
        draw_centered_text(d, text, TRACK_POS[0] * sx, TRACK_POS[1] * sy,
                           font=load_font(size=int(19 * sy), weight=400))
    out = BytesIO()
    img.save(out, format='JPEG', quality=95, optimize=True, subsampling=0)
    return ContentFile(out.getvalue(), name=f'webinar_cert_{registration.webinar.slug}_{registration.pk}.webp')


def issue(registration, name):
    if not registration.certificate_tracking_code:
        registration.certificate_tracking_code = generate_unique_tracking_code()
    registration.certificate_name = name
    content = render(registration)
    registration.certificate_file.save(content.name, content, save=False)
    registration.certificate_issued_at = timezone.now()
    registration.save(update_fields=['certificate_name', 'certificate_file',
                                     'certificate_tracking_code', 'certificate_issued_at'])
