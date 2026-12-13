"""
داده‌ی نمونه برای آزمایش مدرک فارسی/انگلیسی (فقط DEBUG).

    python manage.py seed_certificate_demo           # ساخت
    python manage.py seed_certificate_demo --reset   # پاک‌کردن نمونه‌ی قبلی و ساخت دوباره

دوره‌ی «cert-demo» (رایگان، مدرک رایگان، همه‌ی جلسات برگزار شده) با سه دانشجو، رمز همه demo1234:
    09120000011  مدرک فارسی و انگلیسی هر دو صادر شده
    09120000012  فقط فارسی صادر شده  → فرم نام لاتین را در تب English ببینید
    09120000013  هنوز مدرک نگرفته     → فرم مدرک فارسی
"""
import datetime

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core import certificates_en
from core.models import Bootcamp, Enrollment, Session, Student
import os

from core.utils import generate_certificate_for_student, preview_signature_on_template

SLUG = 'cert-demo'
PASSWORD = 'demo1234'
STUDENTS = [
    # (phone, نام فارسی, نام لاتین, کد ملی, وضعیت)
    ('09120000011', 'علی رضایی', 'Ali Rezaei', '0012345678', 'both'),
    ('09120000012', 'سارا محمدی', '', '0023456789', 'fa'),
    ('09120000013', 'رضا کریمی', '', '0034567891', 'none'),
]


class Command(BaseCommand):
    help = 'ساخت داده‌ی نمونه برای مدرک فارسی/انگلیسی (فقط DEBUG)'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='نمونه‌ی قبلی را پاک و دوباره بساز')

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError('این دستور فقط در DEBUG=True اجرا می‌شود.')
        exists = Bootcamp.objects.filter(slug=SLUG).exists()
        if exists and not opts['reset']:
            self.stdout.write(self.style.WARNING(f'دوره‌ی «{SLUG}» از قبل هست. برای ساخت دوباره: --reset'))
            self.help_text()
            return
        with transaction.atomic():
            if exists:
                self.wipe()
            self.build()
        self.help_text()

    def wipe(self):
        for e in Enrollment.objects.filter(bootcamp__slug=SLUG):
            for f in (e.certificate_file, e.certificate_file_en):
                if f:
                    f.delete(save=False)
        Student.objects.filter(phone_number__in=[s[0] for s in STUDENTS]).delete()
        Bootcamp.objects.filter(slug=SLUG).delete()
        self.stdout.write('نمونه‌ی قبلی پاک شد.')

    def build(self):
        # مدرک فارسی بدون تمپلیت اختصاصی از preview_signature.webp می‌سازد؛ اگر نیست، همین‌جا ساخته شود
        if not os.path.exists(os.path.join(settings.MEDIA_ROOT, 'preview', 'preview_signature.webp')):
            preview_signature_on_template('static/img/signature.webp')
        today = timezone.localdate()
        bootcamp = Bootcamp.objects.create(
            title='پایتون مقدماتی (نمونه)', title_en='Introductory Python', slug=SLUG,
            is_active=True, price=0, certificate_fee=0, sessions_count=3, certificate_hours=10,
            subtitle='دوره‌ی نمونه برای آزمایش مدرک', summary='فقط برای تست محلی.',
            description='این دوره فقط برای تست محلی ساخته شده و در محیط واقعی نباید باشد.',
            teacher='مدرس نمونه', start_date=today - datetime.timedelta(days=30))
        for n in (1, 2, 3):
            Session.objects.create(bootcamp=bootcamp, number=n, title=f'جلسه {n}',
                                   description='نمونه', session_type='online',
                                   date=today - datetime.timedelta(days=30 - n * 7))
        for phone, name, name_en, code, state in STUDENTS:
            student = Student.objects.create(
                name=name, name_en=name_en, age=22, phone_number=phone, national_code=code,
                reshte='کامپیوتر', password=make_password(PASSWORD))
            enrollment = Enrollment.objects.create(student=student, bootcamp=bootcamp,
                                                   is_active=True, with_certificate=True)
            if state == 'none':
                continue
            content = generate_certificate_for_student(enrollment)
            enrollment.certificate_file.save(content.name, content, save=False)
            enrollment.is_certified = True
            enrollment.certificate_issued_at = timezone.now()
            enrollment.save()
            if state == 'both':
                certificates_en.issue_english_certificate(enrollment, name_en)
        self.stdout.write(self.style.SUCCESS(f'ساخته شد: دوره‌ی {SLUG} و {len(STUDENTS)} دانشجو.'))

    def help_text(self):
        self.stdout.write('')
        self.stdout.write(f'صفحه‌ی مدرک:  /panel/{SLUG}/certificate/')
        for phone, name, _, _, state in STUDENTS:
            self.stdout.write(f'  {phone}  رمز {PASSWORD}   {name}  [{state}]')
