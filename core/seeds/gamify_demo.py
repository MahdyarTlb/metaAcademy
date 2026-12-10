"""
ساخت یک دوره‌ی نمونه‌ی گیمیفای‌شده برای بررسی صفحه‌ی جلسه (فقط برای محیط توسعه).

    python manage.py seed_gamify_demo           # ساخت (اگر قبلاً ساخته شده باشد پیام می‌دهد)
    python manage.py seed_gamify_demo --reset   # پاک‌کردن دوره‌ی نمونه و ساخت دوباره

بعد از اجرا:
    آدرس:  /panel/js-demo/sessions/6/
    ورود:  شماره‌ی 09120000000 و رمز demo1234

این دستور فقط دوره‌ی «js-demo» و دانشجوی نمونه را می‌سازد/پاک می‌کند و به داده‌ی دیگر دست نمی‌زند.
"""
import datetime

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core import gamify, sandbox
from core.models import (
    Badge, Bootcamp, Challenge, ChallengeAttempt, ChallengeTest, Concept, Enrollment,
    QuizAttempt, QuizQuestion, Session, Student,
)

SLUG = 'js-demo'
DEMO_PHONE = '09120000000'
DEMO_PASSWORD = 'demo1234'

from core.seeds.js_course import CHALLENGES, CONCEPTS, QUESTIONS, SESSIONS  # noqa: E402


class Command(BaseCommand):
    help = 'ساخت دوره‌ی نمونه‌ی گیمیفای‌شده (js-demo) برای بررسی صفحه‌ی جلسه.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true',
                            help='دوره‌ی نمونه و دانشجوی نمونه را پاک و دوباره بساز.')

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('این دستور فقط برای محیط توسعه است (DEBUG=True).')

        exists = Bootcamp.objects.filter(slug=SLUG).exists()
        if exists and not options['reset']:
            self.stdout.write(self.style.WARNING(
                f'دوره‌ی «{SLUG}» از قبل هست. برای ساخت دوباره: --reset'))
            self.print_help_text()
            return

        with transaction.atomic():
            if exists:
                self.wipe()
            self.build()

        self.verify_solutions()
        self.print_help_text()

    # ─────────────────────────────────────────────
    def wipe(self):
        bootcamp = Bootcamp.objects.get(slug=SLUG)
        # Challenge/QuizQuestion به Concept با PROTECT وصل‌اند؛ اول آن‌ها را پاک می‌کنیم
        Challenge.objects.filter(session__bootcamp=bootcamp).delete()
        QuizQuestion.objects.filter(session__bootcamp=bootcamp).delete()
        Student.objects.filter(phone_number=DEMO_PHONE).delete()   # ثبت‌نام‌ها هم می‌رود
        bootcamp.delete()
        self.stdout.write('دوره‌ی نمونه‌ی قبلی پاک شد.')

    def build(self):
        today = timezone.localdate()
        bootcamp = Bootcamp.objects.create(
            title='جاوااسکریپت از صفر (نمونه)', title_en='JavaScript from Scratch', slug=SLUG, is_gamified=True, is_active=True, price=0,
            subtitle='۱۰ جلسه، ۴۰ مأموریت و ۸۰ سوال کوییز',
            summary='دوره‌ی کامل نمونه‌ی جاوااسکریپت برای بررسی گیمیفیکیشن، همزاد دیجیتال و نشان‌ها.',
            description='این دوره فقط برای تست محلی ساخته شده و در محیط واقعی نباید باشد.',
            teacher='مدرس نمونه')

        concepts = {}
        for order, (slug, name, _) in enumerate(CONCEPTS, start=1):
            concepts[slug] = Concept.objects.create(bootcamp=bootcamp, slug=slug, name=name, order=order)
        for slug, _, prereqs in CONCEPTS:
            for p in prereqs:
                concepts[slug].prerequisites.add(concepts[p])

        sessions = {}
        for number, title, blurb, offset in SESSIONS:
            sessions[number] = Session.objects.create(
                bootcamp=bootcamp, number=number, title=title,
                description=blurb,
                session_type='online',
                date=today + datetime.timedelta(days=offset), quiz_count=6)

        for order, spec in enumerate(CHALLENGES, start=1):
            challenge = Challenge.objects.create(
                session=sessions[spec['session']], concept=concepts[spec['concept']],
                title=spec['title'], description=spec['description'],
                starter_code=spec['starter'], solution_code=spec['solution'],
                hint=spec['hint'], difficulty=spec['difficulty'], xp=spec['xp'], order=order)
            for t_order, (kind, description, hidden, data) in enumerate(spec['tests'], start=1):
                test = ChallengeTest(challenge=challenge, kind=kind, description=description,
                                     is_hidden=hidden, order=t_order)
                if kind == 'code':
                    test.code = data
                else:
                    test.func_name, test.args_json, test.expected_json = data['func'], data['args'], data['expected']
                test.full_clean(exclude=['challenge'])
                test.save()

        for spec in QUESTIONS:
            question = QuizQuestion(
                session=sessions[spec['session']], concept=concepts[spec['concept']],
                qtype=spec['qtype'], prompt=spec['prompt'], payload=spec['payload'],
                explanation=spec['explanation'], difficulty=spec['difficulty'], xp=spec['xp'])
            question.full_clean()
            question.save()

        student = Student.objects.create(
            name='دانشجوی نمونه', age=22, phone_number=DEMO_PHONE, reshte='کامپیوتر',
            password=make_password(DEMO_PASSWORD))
        enrollment = Enrollment.objects.create(student=student, bootcamp=bootcamp, is_active=True)
        gamify.ensure_badge_catalog()
        self.course_badges(bootcamp, concepts)
        gamify.ensure_skills(enrollment)

        # برای اینکه صفحه‌ی جلسه‌ی ۶ در حساب نمایشی باز باشد، پیش‌نیازهای جلسات ۱ تا ۶
        # را به‌صورت پیشرفت نمونه ثبت می‌کنیم؛ خود قفل ترتیبی در سایت دست‌نخورده می‌ماند.
        ChallengeAttempt.objects.bulk_create([
            ChallengeAttempt(enrollment=enrollment, challenge=challenge, passed=True)
            for challenge in Challenge.objects.filter(
                session__bootcamp=bootcamp, session__number__lt=7, is_active=True
            )
        ])
        QuizAttempt.objects.bulk_create([
            QuizAttempt(enrollment=enrollment, question=question, correct=True)
            for question in QuizQuestion.objects.filter(
                session__bootcamp=bootcamp, session__number__lt=7
            )
        ])
        self.stdout.write(self.style.SUCCESS(
            f'ساخته شد: {len(SESSIONS)} جلسه، {len(CONCEPTS)} مفهوم، {len(CHALLENGES)} مأموریت، '
            f'{len(QUESTIONS)} سوال.'))

    def course_badges(self, bootcamp, concepts):
        """برای هر مفهوم یک نشان تسلط مخصوص همین دوره (۸۰٪)."""
        icons = ['📦', '🧭', '🔁', '🏭', '🗃️', '🔐', '🎴', '🧪', '🪞', '🚀']
        for i, (slug, name, _) in enumerate(CONCEPTS):
            Badge.objects.update_or_create(
                code=f'{SLUG}-master-{slug}',
                defaults=dict(title=f'استاد {name}', icon=icons[i % len(icons)],
                              description=f'تسلط ۸۰٪ روی «{name}»', rule=Badge.RULE_MASTERY,
                              threshold=80, concept=concepts[slug], bootcamp=bootcamp, order=300 + i))

    def verify_solutions(self):
        """راه‌حل مرجع هر مأموریت باید همه‌ی تست‌هایش را رد کند (همان کاری که سرور برای دانشجو می‌کند)."""
        for challenge in Challenge.objects.filter(session__bootcamp__slug=SLUG).prefetch_related('tests'):
            try:
                results = sandbox.run_tests(
                    challenge.solution_code, sandbox.tests_from_models(challenge.tests.all()))
            except sandbox.SandboxUnavailable:
                self.stdout.write(self.style.WARNING(
                    'mini-racer نصب نیست؛ راستی‌آزمایی راه‌حل‌ها انجام نشد '
                    '(python -m pip install -r requirements.txt).'))
                return
            ok = all(r['passed'] for r in results)
            style = self.style.SUCCESS if ok else self.style.ERROR
            self.stdout.write(style(f'  {"✓" if ok else "✗"} راه‌حل مرجع «{challenge.title}»'))

    def print_help_text(self):
        self.stdout.write('')
        self.stdout.write('صفحه‌ی جلسه:  /panel/js-demo/sessions/6/   (جلسه‌ی ۱ تا ۶ باز، بعدی‌ها قفل)')
        self.stdout.write(f'ورود دانشجو:  شماره {DEMO_PHONE}   رمز {DEMO_PASSWORD}')
