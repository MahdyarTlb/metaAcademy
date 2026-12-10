"""
تاریخ پویای مدرک.

فایل مدرک ذخیره‌شده (نام، کد ملی، کد رهگیری…) ثابت می‌ماند، اما «تاریخ صدور» بالا-چپ مدرک
هر بار که کاربر مدرک را می‌بیند، دانلود یا چاپ می‌کند، با تاریخِ همان لحظه بازنویسی می‌شود:
  * مدرک فارسی  → تاریخ شمسی:  تاریخ صدور: ۱۴۰۵/۰۹/۱۲
  * مدرک انگلیسی → تاریخ میلادی: Issue date: 2026-12-03
"""
from io import BytesIO

import jdatetime
from django.utils import timezone
from PIL import Image, ImageDraw

# جعبه‌ی تاریخ در تمپلیت‌های ۱۴۰۳×۹۹۲ (همان جعبه‌ی FULL_ERASE مدرک انگلیسی)
BASE_SIZE = (1403, 992)
DATE_BOX = (90, 46, 320, 80)
DATE_CENTER_X = 205
DATE_Y = 49
FA_LABEL = 'تاریخ صدور: '
EN_LABEL = 'Issue date: '


def today_local(now=None):
    """تاریخ امروز به وقت تهران (settings.TIME_ZONE)."""
    now = now or timezone.now()
    return timezone.localtime(now).date()


def utils_has_raqm():
    from . import utils
    return utils.HAS_RAQM


def format_date(lang, now=None):
    d = today_local(now)
    if lang == 'en':
        return f'{d:%Y-%m-%d}'
    from .utils import to_persian_digits
    return to_persian_digits(jdatetime.date.fromgregorian(date=d).strftime('%Y/%m/%d'))


def stamp_issue_date(img, lang, now=None, erase=True):
    """تاریخ را روی تصویر (PIL.Image) می‌نشاند و همان تصویر را برمی‌گرداند."""
    from .utils import load_font, draw_centered_text, prepare_persian_tr

    w, h = img.size
    sx, sy = w / BASE_SIZE[0], h / BASE_SIZE[1]
    d = ImageDraw.Draw(img)
    if erase:
        x0, y0, x1, y1 = DATE_BOX
        d.rectangle((x0 * sx, y0 * sy, x1 * sx, y1 * sy), fill='white')

    size = max(12, int(20 * sy))
    font = load_font(size=size, weight=500)
    value = format_date(lang, now)
    ink = (20, 20, 20)
    cx, y = DATE_CENTER_X * sx, DATE_Y * sy
    if lang == 'en':
        draw_centered_text(d, EN_LABEL + value, cx, y, font, fill=ink)
        return img

    # فارسی: برچسب (راست) و عدد (چپ) جدا کشیده می‌شوند تا ترتیب ۱۴۰۵/۰۹/۱۱ در هیچ موتور
    # متنی (raqm یا پایه) برعکس نشود.
    label = prepare_persian_tr(FA_LABEL.strip())
    gap = 8 * sx
    wl = d.textlength(label, font=font)
    wv = d.textlength(value, font=font)
    right = cx + (wl + gap + wv) / 2
    d.text((right - wl, y), label, font=font, fill=ink)
    kw = {'direction': 'ltr'} if utils_has_raqm() else {}
    d.text((right - wl - gap - wv, y), value, font=font, fill=ink, **kw)
    return img


def render_with_current_date(stored_file, lang, now=None, erase=True):
    """فایل ذخیره‌شده‌ی مدرک را می‌خواند، تاریخ امروز را رویش می‌زند و JPEG برمی‌گرداند (bytes)."""
    stored_file.open('rb')
    try:
        img = Image.open(stored_file).convert('RGB')
    finally:
        stored_file.close()
    stamp_issue_date(img, lang, now=now, erase=erase)
    out = BytesIO()
    img.save(out, format='JPEG', quality=95, optimize=True, subsampling=0)
    return out.getvalue()
