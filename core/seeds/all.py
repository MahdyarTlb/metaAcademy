"""اجرای همه‌ی seedها پشت‌سرهم (فقط DEBUG):  python manage.py seed_all [--reset]"""

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

SEEDS = [
    "seed_badges",
    "seed_gamify_demo",
    "seed_certificate_demo",
    "seed_association_demo",
]


class Command(BaseCommand):
    help = "اجرای همه‌ی دستورهای seed (فقط DEBUG)"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("این دستور فقط در DEBUG=True اجرا می‌شود.")
        for name in SEEDS:
            self.stdout.write(self.style.MIGRATE_HEADING(name))
            kwargs = {} if name == "seed_badges" else {"reset": opts["reset"]}
            call_command(name, stdout=self.stdout, **kwargs)
