"""ریست داده‌های گیمیفیکیشن (پیش‌فرض: فقط نمایش، بدون پاک‌کردن).

    python manage.py reset_gamify --progress              # شمارش (dry-run)
    python manage.py reset_gamify --progress --yes        # پاک‌کردن پیشرفت‌ها
    python manage.py reset_gamify --all --yes             # همه‌چیز
    python manage.py reset_gamify --all --bootcamp js-demo --yes

دامنه‌ها:
    --progress  پیشرفت دانشجوها: تلاش‌های مأموریت و کوییز، همزاد، XP، پروفایل و نشان‌های گرفته‌شده
    --content   محتوای درس: مأموریت‌ها (با تست‌هایشان)، سوال‌های کوییز و مفهوم‌ها (شامل --progress)
    --badges    فهرست نشان‌ها (بعد از پاک‌کردن، نشان‌های پیش‌فرض دوباره ساخته می‌شود)
    --all       هر سه

هرگز پاک نمی‌شود: دانشجو، ثبت‌نام، دوره، جلسه و پرداخت.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core import gamify
from core.models import (
    Badge, Bootcamp, Challenge, ChallengeAttempt, ChallengeTest, Concept, EnrollmentBadge,
    GameProfile, QuizAttempt, QuizQuestion, TwinSkill, XPEvent,
)


class Command(BaseCommand):
    help = 'ریست داده‌های گیمیفیکیشن (پیش‌فرض dry-run؛ برای اجرا --yes).'

    def add_arguments(self, parser):
        parser.add_argument('--progress', action='store_true', help='پیشرفت دانشجوها')
        parser.add_argument('--content', action='store_true', help='مأموریت، کوییز و مفهوم‌ها (شامل --progress)')
        parser.add_argument('--badges', action='store_true', help='فهرست نشان‌ها')
        parser.add_argument('--all', action='store_true', help='هر سه')
        parser.add_argument('--bootcamp', metavar='SLUG', help='فقط یک دوره (با --badges سازگار نیست)')
        parser.add_argument('--yes', action='store_true', help='واقعاً پاک کن (بدون آن فقط شمارش)')
        parser.add_argument('--i-know-this-is-production', action='store_true', dest='force',
                            help='اجازه‌ی اجرا وقتی DEBUG=False است')

    # ─────────────────────────────────────────────
    def plan(self, progress, content, badges, bootcamp):
        """فهرست (عنوان، queryset) به ترتیب امنِ پاک‌کردن."""
        def by_enr(qs):
            return qs.filter(enrollment__bootcamp=bootcamp) if bootcamp else qs

        def by_session(qs):
            return qs.filter(session__bootcamp=bootcamp) if bootcamp else qs

        items = []
        if progress:
            items += [
                ('نشان‌های گرفته‌شده', by_enr(EnrollmentBadge.objects.all())),
                ('رویدادهای XP', by_enr(XPEvent.objects.all())),
                ('تلاش‌های مأموریت', by_enr(ChallengeAttempt.objects.all())),
                ('تلاش‌های کوییز', by_enr(QuizAttempt.objects.all())),
                ('مهارت‌های همزاد', by_enr(TwinSkill.objects.all())),
                ('پروفایل‌های بازی', by_enr(GameProfile.objects.all())),
            ]
        if content:
            concepts = Concept.objects.filter(bootcamp=bootcamp) if bootcamp else Concept.objects.all()
            items += [
                ('تست‌های مأموریت', ChallengeTest.objects.filter(
                    challenge__in=by_session(Challenge.objects.all()))),
                ('مأموریت‌ها', by_session(Challenge.objects.all())),
                ('سوال‌های کوییز', by_session(QuizQuestion.objects.all())),
                ('مفهوم‌ها', concepts),
            ]
        if badges:
            items.append(('فهرست نشان‌ها', Badge.objects.all()))
        return items

    def handle(self, *args, **opts):
        everything = opts['all']
        content = opts['content'] or everything
        badges = opts['badges'] or everything
        progress = opts['progress'] or content or everything

        if not (progress or content or badges):
            raise CommandError('دامنه را مشخص کن: --progress ، --content ، --badges یا --all')
        if not settings.DEBUG and not opts['force']:
            raise CommandError(
                'DEBUG=False است (احتمالاً سرور واقعی). اگر مطمئنی: --i-know-this-is-production')

        bootcamp = None
        if opts['bootcamp']:
            if badges:
                raise CommandError('فهرست نشان‌ها سراسری است؛ با --bootcamp نمی‌شود.')
            try:
                bootcamp = Bootcamp.objects.get(slug=opts['bootcamp'])
            except Bootcamp.DoesNotExist:
                raise CommandError(f'دوره‌ای با شناسه‌ی «{opts["bootcamp"]}» نیست.')

        items = self.plan(progress, content, badges, bootcamp)
        scope = f'دوره «{bootcamp.slug}»' if bootcamp else 'همه‌ی دوره‌ها'
        self.stdout.write(f'دامنه: {scope}')
        total = 0
        for title, qs in items:
            n = qs.count()
            total += n
            self.stdout.write(f'  {title}: {n}')

        if not opts['yes']:
            self.stdout.write(self.style.WARNING(
                f'\nفقط شمارش بود و چیزی پاک نشد ({total} ردیف). برای اجرا همین دستور را با --yes بزن.'))
            return

        with transaction.atomic():
            for title, qs in items:
                qs.delete()
            if badges:
                gamify.ensure_default_badges()

        self.stdout.write(self.style.SUCCESS("\nانجام شد. بعد از پاک‌کردن:"))
        for title, qs in self.plan(progress, content, badges, bootcamp):
            self.stdout.write(f'  {title}: {qs.count()}')
        if content:
            self.stdout.write('محتوا پاک شد؛ برای ساخت دوباره‌ی نمونه: python manage.py seed_gamify_demo --reset')
