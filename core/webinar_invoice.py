"""
فاکتور رزرو وبینار (JPG، A4 با ۱۵۰ dpi).

متن فارسی با اعداد/لاتین در یک خط ممکن است در موتورهای مختلف Pillow جابه‌جا شود؛ برای همین هر خط
به «تکه‌های فارسی» و «تکه‌های چپ‌به‌راست (عدد/لاتین)» شکسته و تکه‌ها از راست به چپ کنار هم چیده می‌شوند.
"""
import re
from io import BytesIO

import jdatetime
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from .models import WEEKDAYS_FA
from .utils import FONT_PATH, HAS_RAQM, load_font, prepare_persian_text, to_persian_digits

W, H = 1240, 1754
PAD = 80
INK = (27, 27, 58)
MUTED = (110, 110, 140)
CORAL = (255, 122, 69)
LINE = (228, 228, 238)
SOFT = (247, 247, 252)
MONO_PATH = 'static/fonts/JetBrainsMono-Regular.woff2'

_LTR = re.compile(r'^[A-Za-z0-9۰-۹][A-Za-z0-9۰-۹/:.\-@+,،]*$')


def _runs(text):
    """[(is_ltr, 'متن', بدون_فاصله_قبلی), ...] به ترتیب منطقی. نشانه‌های پایانی (، . :) جدا و چسبیده می‌شوند."""
    runs = []
    for tok in str(text).split():
        trail = ''
        while tok and tok[-1] in '،؛.:,':
            trail = tok[-1] + trail
            tok = tok[:-1]
        if tok:
            ltr = bool(_LTR.match(tok))
            if runs and runs[-1][0] == ltr and not runs[-1][2] == 'p':
                runs[-1] = (ltr, runs[-1][1] + ' ' + tok, runs[-1][2])
            else:
                runs.append((ltr, tok, ''))
        if trail:
            runs.append((False, trail, 'p'))
    return runs


def _piece(draw, font, ltr, s):
    if ltr:
        if not re.search(r'[A-Za-z]', s):
            s = to_persian_digits(s)
        kw = {'direction': 'ltr'} if HAS_RAQM else {}
        return s, kw, draw.textlength(s, font=font, **kw)
    t = prepare_persian_text(s)
    return t, {}, draw.textlength(t, font=font)


def measure(draw, text, font):
    gap = draw.textlength(' ', font=font)
    total = 0
    runs = _runs(text)
    for i, (ltr, s, flag) in enumerate(runs):
        _, _, w = _piece(draw, font, ltr, s)
        total += w
        if i + 1 < len(runs) and runs[i + 1][2] != 'p':
            total += gap
    return total


def draw_rtl(draw, x_right, y, text, font, fill=INK):
    """متن را با لبه‌ی راست در x_right می‌کشد (جهت فارسی)."""
    gap = draw.textlength(' ', font=font)
    x = x_right
    runs = _runs(text)
    for i, (ltr, s, flag) in enumerate(runs):
        t, kw, w = _piece(draw, font, ltr, s)
        draw.text((x - w, y), t, font=font, fill=fill, **kw)
        nxt_punct = i + 1 < len(runs) and runs[i + 1][2] == 'p'
        x -= w + (0 if nxt_punct else gap)


def draw_center(draw, cx, y, text, font, fill=INK):
    w = measure(draw, text, font)
    draw_rtl(draw, cx + w / 2, y, text, font, fill)


def wrap(draw, text, font, max_width):
    lines, cur = [], ''
    for word in str(text).split():
        trial = (cur + ' ' + word).strip()
        if cur and measure(draw, trial, font) > max_width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or ['']


def _mono(size):
    try:
        return ImageFont.truetype(MONO_PATH, size)
    except Exception:
        return load_font(size, 700)


def _jalali(dt):
    d = timezone.localtime(dt)
    j = jdatetime.date.fromgregorian(date=d.date())
    return f'{WEEKDAYS_FA[j.weekday()]} {j.strftime("%Y/%m/%d")}'


def build_rows(reg):
    w, s = reg.webinar, reg.student
    local = w.local_start
    webinar_rows = [
        ('عنوان وبینار', w.title),
        ('استاد', w.speaker_name + (f' — {w.speaker_title}' if w.speaker_title else '')),
        ('نوع برگزاری', 'ترکیبی (حضوری + آنلاین)' if w.is_hybrid else ('آنلاین' if w.is_online else 'حضوری')), 
        ('تاریخ برگزاری', _jalali(w.starts_at)),
        ('ساعت شروع', f'{local.strftime("%H:%M")} — مدت {w.duration_text}'),
        ('مکان / پلتفرم', w.place_text),
    ]
    person_rows = [('نام و نام خانوادگی', s.name), ('شماره موبایل', s.phone_number)]
    if s.national_code:
        person_rows.append(('کد ملی', s.national_code))
    pay_rows = [('مبلغ', 'رایگان' if reg.amount_due == 0 else f'{reg.amount_due:,} تومان'.replace(',', '،'))]
    if reg.tracking_code and reg.amount_due:
        pay_rows.append(('کد پیگیری پرداخت', reg.tracking_code))
    issued = reg.confirmed_at or timezone.now()
    pay_rows.append(('تاریخ صدور فاکتور', _jalali(issued)))
    return [('مشخصات وبینار', webinar_rows), ('مشخصات شرکت‌کننده', person_rows), ('اطلاعات پرداخت', pay_rows)]


def render_invoice(reg):
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)

    # ── هدر ──
    d.rectangle((0, 0, W, 250), fill=INK)
    d.rectangle((0, 250, W, 262), fill=CORAL)
    d.text((PAD, 82), 'Parse-X', font=load_font(70, 800), fill=CORAL)
    draw_rtl(d, W - PAD, 62, 'فاکتور رزرو وبینار', load_font(62, 800), fill='white')
    draw_rtl(d, W - PAD, 150, 'این سند تأییدیه‌ی ثبت‌نام شما در وبینار است', load_font(30, 400), fill=(200, 200, 225))

    # ── کد رزرو ──
    box = (PAD, 310, W - PAD, 450)
    d.rounded_rectangle(box, radius=28, fill=(255, 245, 240), outline=CORAL, width=3)
    draw_center(d, W / 2, 322, 'کد رزرو', load_font(30, 600), fill=MUTED)
    code = reg.reservation_code or '--------'
    f = _mono(70)
    spaced = ' '.join(code)
    cw = d.textlength(spaced, font=f)
    d.text(((W - cw) / 2, 372), spaced, font=f, fill=CORAL)

    # ── بخش‌ها ──
    y = 490
    label_f, value_f, head_f = load_font(28, 600), load_font(30, 500), load_font(34, 800)
    label_x = W - PAD - 24
    value_right = W - PAD - 24 - 300
    value_w = value_right - PAD - 24
    for title, rows in build_rows(reg):
        d.rounded_rectangle((PAD, y, W - PAD, y + 62), radius=14, fill=INK)
        draw_rtl(d, W - PAD - 28, y + 11, title, head_f, fill='white')
        y += 74
        for i, (label, value) in enumerate(rows):
            lines = wrap(d, value, value_f, value_w)
            h = max(56, 20 + 42 * len(lines))
            if i % 2 == 0:
                d.rectangle((PAD, y, W - PAD, y + h), fill=SOFT)
            draw_rtl(d, label_x, y + 13, label, label_f, fill=MUTED)
            for k, line in enumerate(lines):
                draw_rtl(d, value_right, y + 12 + 42 * k, line, value_f, fill=INK)
            y += h
        y += 28

    # ── پاورقی ──
    d.line((PAD, H - 128, W - PAD, H - 128), fill=LINE, width=3)
    note = 'لطفاً این فاکتور و کد رزرو را تا زمان برگزاری وبینار نزد خود نگه دارید.'
    draw_center(d, W / 2, H - 112, note, load_font(28, 400), fill=MUTED)
    d.text((W / 2 - d.textlength('Parse-X', font=load_font(34, 800)) / 2, H - 66), 'Parse-X',
           font=load_font(34, 800), fill=CORAL)

    out = BytesIO()
    img.save(out, format='JPEG', quality=94, optimize=True, subsampling=0)
    return out.getvalue()
