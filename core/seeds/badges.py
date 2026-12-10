"""
ساخت فهرست کامل نشان‌ها (سراسری). روی سایت واقعی هم می‌شود اجرا کرد؛ چندبار اجرا بی‌خطر است
و نشان‌هایی را که ادمین ویرایش کرده دست نمی‌زند.

    python manage.py seed_badges
"""
from django.core.management.base import BaseCommand

from core import gamify


class Command(BaseCommand):
    help = 'ساخت فهرست کامل نشان‌ها (idempotent)'

    def handle(self, *args, **opts):
        created = gamify.ensure_badge_catalog()
        self.stdout.write(self.style.SUCCESS(f'{created} نشان جدید ساخته شد.'))
