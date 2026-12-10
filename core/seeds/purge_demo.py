"""
پاک‌کردن همه‌ی دوره‌ها و دانشجوهای نمونه (فقط DEBUG).

    python manage.py purge_demo_courses          # فقط نشان می‌دهد چه چیزی پاک می‌شود
    python manage.py purge_demo_courses --yes    # پاک می‌کند

فقط دوره‌های نمونه (js-demo، cert-demo) و دانشجوهای نمونه (شماره‌های 0912000000x و 0912000001x) را پاک می‌کند؛
به دوره‌ها و کاربرهای واقعی دست نمی‌زند. نشان‌های سراسری باقی می‌مانند.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Bootcamp, Challenge, Enrollment, QuizQuestion, Student

DEMO_SLUGS = ['js-demo', 'cert-demo']
DEMO_PHONES = ['09120000000', '09120000011', '09120000012', '09120000013']


class Command(BaseCommand):
    help = 'پاک‌کردن دوره‌ها و دانشجوهای نمونه (فقط DEBUG)'

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='واقعاً پاک کن (بدون آن فقط گزارش می‌دهد)')

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError('این دستور فقط در DEBUG=True اجرا می‌شود.')
        bootcamps = list(Bootcamp.objects.filter(slug__in=DEMO_SLUGS))
        students = Student.objects.filter(phone_number__in=DEMO_PHONES)
        for b in bootcamps:
            self.stdout.write(f'دوره: {b.slug} ({b.title}) — {b.enrollments.count()} ثبت‌نام')
        self.stdout.write(f'دانشجوی نمونه: {students.count()}')
        if not (bootcamps or students.exists()):
            self.stdout.write('چیزی برای پاک‌کردن نیست.')
            return
        if not opts['yes']:
            self.stdout.write(self.style.WARNING('برای پاک‌کردن واقعی: --yes'))
            return
        with transaction.atomic():
            for e in Enrollment.objects.filter(bootcamp__in=bootcamps):
                for f in (e.certificate_file, e.certificate_file_en):
                    if f:
                        f.delete(save=False)
            # Challenge/QuizQuestion با PROTECT به Concept وصل‌اند؛ اول آن‌ها
            Challenge.objects.filter(session__bootcamp__in=bootcamps).delete()
            QuizQuestion.objects.filter(session__bootcamp__in=bootcamps).delete()
            students.delete()
            Bootcamp.objects.filter(pk__in=[b.pk for b in bootcamps]).delete()
        self.stdout.write(self.style.SUCCESS('پاک شد.'))
