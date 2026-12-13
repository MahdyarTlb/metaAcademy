"""
داده‌ی نمونه‌ی وبینار برای بازبینی کامل (فقط DEBUG):

    python manage.py seed_webinar_demo           # ساخت
    python manage.py seed_webinar_demo --reset   # پاک‌کردن نمونه‌ی قبلی و ساخت دوباره

همه‌ی دانشجوهای نمونه رمز  demo1234  دارند. سناریوها در پایان اجرا چاپ می‌شود.
"""
import datetime
import os
from io import BytesIO

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from core import webinar_certificate
from core.models import (DiscountCode, DiscountRedemption, Student, Webinar, WebinarRegistration,
                         WebinarSpeaker)
from core.utils import draw_centered_text, load_font, prepare_persian_text

PREFIX = 'demo-'
PASSWORD = 'demo1234'

# (phone, نام, کد ملی)
STUDENTS = {
    'ali': ('09120000021', 'علی رضایی', '0012345678'),
    'sara': ('09120000022', 'سارا محمدی', '0023456789'),
    'reza': ('09120000023', 'رضا کریمی', ''),            # کد ملی ندارد → در فرم مدرک پرسیده می‌شود
    'maryam': ('09120000024', 'مریم احمدی', '0045678912'),
    'omid': ('09120000025', 'امید حسینی', '0056789123'),
}

CODES = [
    # (code, scope, kind, value, max_uses, expired)
    ('WEB50', 'webinar', 'percent', 50, 5, False),
    ('WEBFREE', 'webinar', 'percent', 100, 3, False),
    ('WEB30K', 'webinar', 'fixed', 30_000, 5, False),
    ('WEBEXPIRED', 'webinar', 'percent', 20, 5, True),
    ('WEBFULL', 'webinar', 'percent', 10, 1, False),       # ظرفیتش با «امید» پر شده
    ('COURSE10', 'course', 'percent', 10, 5, False),       # کد دوره؛ روی وبینار باید رد شود
]
CODE_NAMES = [c[0] for c in CODES]


def make_template(title):
    """قالب نمونه‌ی مدرک ۱۴۰۳×۹۹۲ (قاب + عنوان)؛ نام/کد ملی/کد رهگیری را سیستم روی آن می‌نویسد."""
    img = Image.new('RGB', (1403, 992), (252, 250, 243))
    d = ImageDraw.Draw(img)
    d.rectangle((24, 24, 1379, 968), outline=(36, 80, 140), width=8)
    d.rectangle((44, 44, 1359, 948), outline=(212, 175, 55), width=3)
    draw_centered_text(d, prepare_persian_text('گواهی شرکت در وبینار'), 701, 190,
                       font=load_font(size=64, weight=800), direction='rtl', fill=(36, 80, 140))
    draw_centered_text(d, prepare_persian_text(title), 701, 330,
                       font=load_font(size=44, weight=600), direction='rtl', fill=(40, 40, 40))
    draw_centered_text(d, prepare_persian_text('به نام'), 1100, 482,
                       font=load_font(size=26, weight=400), direction='rtl', fill=(90, 90, 90))
    draw_centered_text(d, prepare_persian_text('کد ملی'), 1130, 676,
                       font=load_font(size=24, weight=400), direction='rtl', fill=(90, 90, 90))
    buf = BytesIO()
    img.save(buf, 'JPEG', quality=92)
    return ContentFile(buf.getvalue(), name='demo-template.webp')


class Command(BaseCommand):
    help = 'ساخت وبینارها، کدهای تخفیف و ثبت‌نام‌های نمونه (فقط DEBUG)'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true')

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError('این دستور فقط در DEBUG=True اجرا می‌شود.')
        exists = Webinar.objects.filter(slug__startswith=PREFIX).exists()
        if exists and not opts['reset']:
            self.stdout.write(self.style.WARNING('وبینارهای نمونه از قبل هست. برای ساخت دوباره: --reset'))
            return
        with transaction.atomic():
            self.wipe()
            self.build()
        self.report()

    # ── پاک‌کردن ──
    def wipe(self):
        for w in Webinar.objects.filter(slug__startswith=PREFIX):
            if w.certificate_template:
                w.certificate_template.delete(save=False)
            for r in w.registrations.all():
                if r.certificate_file:
                    r.certificate_file.delete(save=False)
        Webinar.objects.filter(slug__startswith=PREFIX).delete()
        DiscountCode.objects.filter(code__in=CODE_NAMES).delete()
        Student.objects.filter(phone_number__in=[s[0] for s in STUDENTS.values()]).delete()

    # ── ساخت ──
    def build(self):
        S = {}
        for key, (phone, name, code) in STUDENTS.items():
            S[key] = Student.objects.create(name=name, age=22, phone_number=phone,
                                            national_code=code or None, reshte='کامپیوتر',
                                            password=make_password(PASSWORD))
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        day = datetime.timedelta(days=1)

        codes = {}
        for code, scope, kind, value, max_uses, expired in CODES:
            codes[code] = DiscountCode.objects.create(
                code=code, scope=scope, kind=kind, value=value, max_uses=max_uses,
                expires_at=now - day if expired else None)

        def webinar(slug, with_template=True, speakers=(), **kw):
            w = Webinar(slug=PREFIX + slug, **kw)
            w.save()
            for order, (sp_name, sp_title, sp_bio) in enumerate(speakers):
                WebinarSpeaker.objects.create(webinar=w, name=sp_name, title=sp_title, bio=sp_bio, order=order)
            if with_template:
                w.certificate_template.save('t.webp', make_template(w.title), save=True)
            return w

        w_ai = webinar(
            'ai-future', title='هوش مصنوعی در آینده‌ی برنامه‌نویسی', kind='online', platform='aparat',
            summary='گفتگو درباره‌ی اینکه ابزارهای هوش مصنوعی شغل برنامه‌نویس را چگونه تغییر می‌دهند.',
            description='در این وبینار بررسی می‌کنیم هوش مصنوعی چه بخش‌هایی از توسعه‌ی نرم‌افزار را تغییر می‌دهد.\n\nبخش پرسش و پاسخ هم داریم.',
            speakers=[
                ('دکتر سارا احمدی', 'مهندس ارشد یادگیری ماشین',
                 'دکترای مهندسی کامپیوتر از دانشگاه تهران؛ ۱۰ سال سابقه‌ی کار در توسعه‌ی سیستم‌های هوشمند.'),
                ('مهندس رضا نجفی', 'مهندس داده', 'مسئول زیرساخت داده در یک شرکت فناوری؛ مدرس دوره‌های تحلیل داده.'),
                ('مهندس الهام رضایی', 'تحلیلگر داده', ''),
            ],
            starts_at=now + 5 * day, duration_minutes=90, live_url='https://www.aparat.com/',
            capacity=3, price=0)
        w_career = webinar(
            'web-career', title='کارگاه حضوری: مسیر شغلی در توسعه‌ی وب', kind='in_person',
            summary='کارگاه حضوری با یک مدیر فنی درباره‌ی ساخت رزومه و مسیر رشد در توسعه‌ی وب.',
            description='این کارگاه حضوری است و ظرفیت محدودی دارد. نمونه‌ی رزومه‌های موفق را با هم بررسی می‌کنیم.',
            speakers=[
                ('مهندس علی کریمی', 'مدیر فنی یک شرکت فناوری',
                 'کارشناسی ارشد نرم‌افزار؛ ۸ سال سابقه‌ی مدیریت تیم‌های توسعه.'),
                ('دکتر مهدی کامیاب', 'مدیر تیم داده', ''),
            ],
            starts_at=now + 12 * day, duration_minutes=120, venue_name='سالن همایش پارس ایکس',
            venue_address='تهران، خیابان انقلاب، نبش خیابان ۱۲ فروردین، پلاک ۱۲۳۴، طبقه سوم',
            neshan_link='https://nshn.ir/65_bvFCTIx15QI',   # تست: کتابخانه‌ی مرکزی
            venue_lat='35.700800', venue_lng='51.391300',
            capacity=30, price=150_000)
        w_full = webinar(
            'python-advanced', title='پایتون پیشرفته (ظرفیت کم)', kind='online', platform='aparat',
            summary='وبینار پولی با ظرفیت دو نفر؛ برای آزمایش «ظرفیت تکمیل».',
            description='ظرفیت این وبینار کم است تا حالت تکمیل‌شدن را ببینید.',
            speakers=[('مهندس نیما صادقی', 'توسعه‌دهنده‌ی ارشد پایتون', '')],
            starts_at=now + 3 * day, duration_minutes=60, live_url='https://www.aparat.com/',
            capacity=2, price=300_000)
        w_past = webinar(
            'databases', title='آشنایی با دیتابیس‌ها', kind='online', platform='aparat',
            summary='وبینار برگزارشده؛ مدرک دارد.', description='نمونه‌ی وبینار برگزارشده با قالب مدرک.',
            speakers=[('مهندس رضا نجفی', 'مهندس داده', '')],
            starts_at=now - 10 * day, duration_minutes=60, recording_url='https://www.aparat.com/',
            capacity=100, price=0)
        w_old = webinar(
            'old-no-template', title='وبینار برگزارشده‌ی بدون قالب مدرک', kind='online', platform='aparat',
            summary='برگزارشده؛ قالب مدرک آپلود نشده.', description='برای آزمایش پیام «مدرکی تعریف نشده».',
            speakers=[('مهندس رضا نجفی', '', '')], starts_at=now - 20 * day, duration_minutes=60,
            capacity=100, price=0, with_template=False)

        def reg(w, who, status='confirmed', amount=None, tracking='', code=None):
            r = WebinarRegistration.objects.create(
                webinar=w, student=S[who], amount_due=w.price if amount is None else amount,
                tracking_code=tracking)
            if code:
                from core import discounts
                res = discounts.redeem(code, r)
                r.amount_due = res['final']
                r.save(update_fields=['amount_due'])
            if status == 'confirmed':
                r.confirm()
            elif status == 'cancelled':
                r.cancel()
            return r

        # رایگان آینده: دو تأییدشده + یک لغوشده
        reg(w_ai, 'ali'); reg(w_ai, 'sara'); reg(w_ai, 'maryam', 'cancelled')
        # حضوری پولی
        reg(w_career, 'sara', 'pending')                                           # پرداخت نکرده
        reg(w_career, 'reza', 'pending', tracking='REF123456')                     # در انتظار تأیید ادمین
        reg(w_career, 'omid', 'pending', tracking='REF777777', code='WEBFULL')    # ظرفیت WEBFULL پر شد
        # ظرفیت دو نفر: پر
        reg(w_full, 'maryam', 'confirmed', tracking='DISCOUNT-WEBFREE', code='WEBFREE')
        reg(w_full, 'ali', 'pending')
        # برگزارشده با مدرک
        reg(w_past, 'ali')                                                          # هنوز مدرک نگرفته
        r_issued = reg(w_past, 'sara')
        webinar_certificate.issue(r_issued, 'سارا محمدی')                           # مدرک صادرشده
        reg(w_past, 'reza')                                                         # کد ملی ندارد → فرم کد ملی
        # برگزارشده بدون قالب
        reg(w_old, 'ali')

    def report(self):
        out = self.stdout.write
        out(self.style.SUCCESS('۵ وبینار، ۶ کد تخفیف و ۵ دانشجوی نمونه ساخته شد.'))
        out('')
        out(f'همه‌ی کاربران رمز {PASSWORD} دارند. صفحه‌ها: /webinars/   ادمین: وبینارها، ثبت‌نام‌های وبینار، کدهای تخفیف وبینارها/دوره‌ها')
        out('')
        out('کاربرها و سناریوها:')
        out('  09120000021 علی    — وبینار رایگان (تأیید)، پایتون پیشرفته (رزرو بدون پرداخت)، databases: مدرک نگرفته → فرم نام')
        out('  09120000022 سارا   — web-career: رزرو بدون پرداخت → صفحه‌ی پرداخت + تخفیف؛ databases: مدرک صادر شده → دانلود/چاپ')
        out('  09120000023 رضا    — web-career: کد پیگیری ثبت شده، در انتظار ادمین؛ databases: بدون کد ملی → فرم کد ملی را می‌پرسد')
        out('  09120000024 مریم   — ai-future: لغوشده (دوباره ثبت‌نام کند)؛ python-advanced: تأیید با ۱۰۰٪ تخفیف')
        out('  09120000025 امید   — web-career: کد WEBFULL را مصرف کرده')
        out('')
        out('کدهای تخفیف برای امتحان در صفحه‌ی پرداخت (با سارا در web-career):')
        out('  WEB50 (۵۰٪)  WEB30K (۳۰ هزار تومان)  WEBFREE (۱۰۰٪ → بدون کد پیگیری، تأیید فوری)')
        out('  WEBEXPIRED (منقضی)  WEBFULL (ظرفیت پر)  COURSE10 (کد دوره؛ باید رد شود)')
        out('')
        out('جاهای دیگر: python-advanced ظرفیتش پر است؛ old-no-template قالب مدرک ندارد.')
