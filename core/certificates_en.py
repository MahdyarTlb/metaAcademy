"""
مدرک انگلیسی (دو زبانه).

مدرک فارسی روی یک تمپلیت طراحی‌شده چاپ می‌شود که متن فارسی داخل خود تصویر است؛
برای انگلیسی متن را کامل با Pillow می‌کشیم و فقط عناصر بصری (نوار کناری، نوار پایین،
لوگوها) را از همان تمپلیت برش می‌زنیم تا ظاهر دو مدرک یکی باشد.

اگر ادمین برای دوره «تمپلیت مدرک انگلیسی» بگذارد، فقط نام، کد ملی و کد رهگیری روی آن می‌نشیند.
"""
import os
import re
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from .utils import generate_unique_tracking_code, remove_white_background

FONT_PATH = "static/fonts/YekanBakh-VF.woff2"
BASE_TEMPLATE = "static/img/certificate_template.webp"
SIGNATURE_PATH = "static/img/signature.webp"

# متن‌های ثابت مدرک (قابل‌ویرایش اینجا). نام امضاکنندگان باید با املای رسمی‌شان چک شود.
ORG_NAME = "Meta Academy"
SIGNERS = {
    'left': ("Dr. Javad Akbardoost", "Director, Khwarazmi University Growth Center"),
    'right': ("Mahdyar Talebi", "Instructor, Meta Academy"),
}

BLUE = (15, 91, 176)
PURPLE = (74, 38, 135)
INK = (20, 20, 20)
GREY = (90, 90, 90)

W, H = 1403, 992

# جای کد ملی روی «قالب سفارشی انگلیسی»: وسطِ جای خالی بین «with National ID» و «, has successfully»
# (x از ۴۷۳ تا ۶۴۹؛ خط پایه‌ی متن y=۶۸۹). برای فارسی همان مختصات قبلی (۹۳۵، ۶۷۲) درست است.
EN_CODE_POS = (561, 662)     # (مرکز افقی، y بالای متن)
EN_CODE_FONT = (28, 500)     # (اندازه، وزن)
EN_CODE_MAX_W = 168
LATIN_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]{1,58}$")


def is_valid_latin_name(value):
    return bool(LATIN_NAME_RE.match((value or '').strip()))


# نام فارسی: فقط حروف فارسی/عربی، فاصله و نیم‌فاصله (بدون حروف لاتین و عدد)
PERSIAN_NAME_RE = re.compile(r"^[\u0621-\u063A\u0641-\u064A\u067E\u0686\u0698\u06A9\u06AF\u06CC\u200c ]{2,50}$")


def normalize_persian_name(value):
    """ی/ک عربی را فارسی می‌کند و فاصله‌های اضافه را حذف می‌کند."""
    value = (value or '').replace('\u064a', '\u06cc').replace('\u0643', '\u06a9')
    return ' '.join(value.split())


def is_valid_persian_name(value):
    value = (value or '').strip()
    return bool(PERSIAN_NAME_RE.match(value)) and any(ch not in ' \u200c' for ch in value)


def _font(size, weight=400):
    f = ImageFont.truetype(FONT_PATH, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def _center(draw, text, cx, y, font, fill=INK):
    w = draw.textlength(text, font=font)
    draw.text((cx - w / 2, y), text, font=font, fill=fill)


def _fit(draw, text, max_w, size, weight):
    """اگر متن از عرض مجاز بیشتر بود، فونت را کوچک می‌کند."""
    while size > 20:
        f = _font(size, weight)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(20, weight)


def _wrap(draw, text, font, max_w):
    lines, cur = [], ''
    for word in text.split():
        trial = (cur + ' ' + word).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def english_title(bootcamp):
    return (bootcamp.title_en or '').strip()


def can_issue_english(enrollment):
    """مدرک فارسی صادر شده و عنوان انگلیسی دوره تعریف شده باشد."""
    return bool(enrollment.is_certified and enrollment.certificate_file and english_title(enrollment.bootcamp))


# جعبه‌هایی از تمپلیت فارسی که متن فارسی دارند (مختصات تصویر ۱۴۰۳×۹۹۲)
FULL_ERASE = [
    (100, 46, 312, 80),      # تاریخ صدور
    (655, 26, 820, 58),      # بسم‌الله
    (130, 215, 1345, 322),   # عنوان گواهینامه
    (455, 383, 1015, 432),   # بدینوسیله گواهی می‌شود
    (330, 668, 1135, 772),   # متن اصلی (بخش بالایی؛ پایینش در DARK_ERASE است تا امضای چپ سالم بماند)
]
# جعبه‌های امضاکنندگان: فقط پیکسل‌های تیره و بی‌رنگ (متن) پاک می‌شوند تا امضای رنگی سر جایش بماند
DARK_ERASE = [(330, 772, 1135, 830), (88, 868, 432, 952), (1040, 868, 1390, 952)]


def _erase_dark(img, box):
    from PIL import ImageChops, ImageFilter
    region = img.crop(box)
    px = region.load()
    mask = Image.new('L', region.size, 0)
    mp = mask.load()
    for y in range(region.height):
        for x in range(region.width):
            r, g, b = px[x, y][:3]
            # فقط خاکستری/مشکیِ واقعی (متن)؛ امضا آبی-بنفش است و رنگش حفظ می‌شود
            if max(r, g, b) - min(r, g, b) < 22 and (r + g + b) / 3 < 200:
                mp[x, y] = 255
    grown = mask.filter(ImageFilter.MaxFilter(3))
    # لبه‌های نرم متن را هم بردار، اما فقط روی پیکسل‌های تقریباً بی‌رنگ
    neutral = Image.new('L', region.size, 0)
    npx = neutral.load()
    for y in range(region.height):
        for x in range(region.width):
            r, g, b = px[x, y][:3]
            if max(r, g, b) - min(r, g, b) < 30:
                npx[x, y] = 255
    mask = ImageChops.multiply(grown, neutral)
    region.paste((255, 255, 255), mask=mask)
    img.paste(region, box[:2])


def _course_dates(bootcamp):
    dates = [s.date for s in bootcamp.sessions.all() if s.date]
    if not dates:
        return None, None
    return min(dates), max(dates)


def _body_text(enrollment, title):
    bc = enrollment.bootcamp
    first, last = _course_dates(bc)
    parts = []
    if enrollment.student.national_code:
        parts.append(f"With National ID {enrollment.student.national_code},")
    parts.append(f"has successfully completed the \u201c{title}\u201d course of {ORG_NAME}")
    if first and last:
        parts.append(f"from {first:%Y-%m-%d} to {last:%Y-%m-%d}")
    if bc.certificate_hours:
        parts.append(f"totaling {bc.certificate_hours} hours,")
    parts.append("held online.")
    return ' '.join(parts)


def _compose_default(enrollment, name_en, issued):
    """نسخه‌ی انگلیسیِ مدرک فارسی: همان تصویر پایه (لوگو، نوارها، امضاها) با متن انگلیسی در همان جاها."""
    bootcamp = enrollment.bootcamp
    if bootcamp.certificate_template:
        path = bootcamp.certificate_template.path
    else:
        path = os.path.join(settings.MEDIA_ROOT, 'preview', 'preview_signature.webp')
        if not os.path.exists(path):
            path = BASE_TEMPLATE
    img = Image.open(path).convert('RGB')
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    for box in FULL_ERASE:
        d.rectangle(box, fill='white')
    for box in DARK_ERASE:
        _erase_dark(img, box)
    d = ImageDraw.Draw(img)
    cx = 737
    title = english_title(bootcamp)

    _center(d, f"Issue date: {issued:%Y-%m-%d}", 205, 52, _font(19), fill=INK)
    _center(d, "In the Name of God", cx, 30, _font(17, 700), fill=INK)
    if enrollment.tracking_code:
        _center(d, f"Tracking code: {enrollment.tracking_code}", 210, 87, _font(19), fill=INK)

    # عنوان: «Certificate of Attendance in the <title> Bootcamp» با عنوان دوره به رنگ آبی
    left, right = "Certificate of Attendance in the ", " Bootcamp"
    size = 62
    while size > 26:
        f = _font(size, 800)
        wl, wt, wr = (d.textlength(t, font=f) for t in (left, title, right))
        if wl + wt + wr <= 1170:
            break
        size -= 2
    x = cx - (wl + wt + wr) / 2
    for text, color, wd in ((left, INK, wl), (title, BLUE, wt), (right, INK, wr)):
        d.text((x, 235), text, font=f, fill=color)
        x += wd

    _center(d, "This is to certify that Mr./Ms.", cx, 392, _font(28), fill=INK)
    nf = _fit(d, name_en, 1000, 70, 800)
    _center(d, name_en, cx, 478, nf)

    body = _body_text(enrollment, title)
    size = 27
    while True:
        bf = _font(size, 400)
        lines = _wrap(d, body, bf, 790)
        if len(lines) <= 3 or size <= 18:
            break
        size -= 1
    y = 686
    for line in lines:
        _center(d, line, cx, y, bf)
        y += 50

    (ln, lt), (rn, rt) = SIGNERS['left'], SIGNERS['right']
    for cxs, n, t in ((262, ln, lt), (1215, rn, rt)):
        _center(d, n, cxs, 880, _font(25, 700))
        _center(d, t, cxs, 920, _fit(d, t, 310, 19, 400))
    return img


def draw_en_national_id(d, national_code, sx=1.0, sy=1.0):
    """کد ملی را داخل جای خالیِ «with National ID ______ , has successfully…» می‌نویسد."""
    cf = _fit(d, national_code, EN_CODE_MAX_W * sx, int(EN_CODE_FONT[0] * sy), EN_CODE_FONT[1])
    _center(d, national_code, EN_CODE_POS[0] * sx, EN_CODE_POS[1] * sy, cf)


def _compose_custom(enrollment, name_en, issued, template_path):
    img = Image.open(template_path).convert('RGB')
    d = ImageDraw.Draw(img)
    w, h = img.size
    sx, sy = w / W, h / H
    nf = _fit(d, name_en, 1000 * sx, int(76 * sy), 800)
    _center(d, name_en, 737 * sx, 470 * sy, nf)
    nc = enrollment.student.national_code
    if nc:
        draw_en_national_id(d, nc, sx, sy)
    d.text((110 * sx, 70 * sy), f"Tracking code: {enrollment.tracking_code}",
           font=_font(int(20 * sy)), fill=GREY)
    return img


def generate_certificate_en(enrollment, name_en=None):
    """ساخت مدرک انگلیسی؛ خروجی ContentFile. نام لاتین از student.name_en یا آرگومان می‌آید."""
    student = enrollment.student
    name_en = (name_en or enrollment.cert_name_en or '').strip()
    if not is_valid_latin_name(name_en):
        raise ValueError('نام لاتین معتبر نیست.')
    if not english_title(enrollment.bootcamp):
        raise ValueError('عنوان انگلیسی دوره تعریف نشده است.')

    if not enrollment.tracking_code:
        enrollment.tracking_code = generate_unique_tracking_code()
        enrollment.save(update_fields=['tracking_code'])

    issued = enrollment.certificate_issued_at or timezone.now()
    tpl = enrollment.bootcamp.certificate_template_en
    if tpl:
        img = _compose_custom(enrollment, name_en, issued, tpl.path)
    else:
        img = _compose_default(enrollment, name_en, issued)

    out = BytesIO()
    img.save(out, format='JPEG', quality=95, optimize=True, subsampling=0)
    out.seek(0)
    return ContentFile(out.read(), name=f"cert_en_{enrollment.bootcamp.slug}_{enrollment.pk}.webp")


def issue_english_certificate(enrollment, name_en):
    """نام لاتین را روی دانشجو ذخیره و فایل انگلیسی را می‌سازد/جایگزین می‌کند."""
    student = enrollment.student
    name_en = (name_en or '').strip()
    content = generate_certificate_en(enrollment, name_en)
    if student.name_en != name_en:
        student.name_en = name_en
        student.save(update_fields=['name_en'])
    enrollment.certificate_name_en = name_en
    if enrollment.certificate_file_en:
        enrollment.certificate_file_en.delete(save=False)
    enrollment.certificate_file_en.save(content.name, content, save=False)
    enrollment.save(update_fields=['certificate_file_en', 'certificate_name_en'])
    return enrollment
