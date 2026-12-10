"""پاک‌سازی داده‌های نمونه بخش انجمن‌های علمی (فقط DEBUG)."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.models import (
    Association,
    AssociationCollaborationRequest,
    AssociationPost,
    DiscountCode,
)
from core.seeds.association_demo import DEMO_CODES, DEMO_NAMES


class Command(BaseCommand):
    help = "پاک‌سازی داده‌های نمونه انجمن‌های علمی (فقط DEBUG)"

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("این دستور فقط در حالت DEBUG=True قابل اجراست.")

        # رابطه‌ی چندبه‌چند با دوره/وبینار هنگام حذف انجمن خودکار پاک می‌شود.
        AssociationPost.objects.filter(association__name__in=DEMO_NAMES).delete()
        AssociationCollaborationRequest.objects.filter(
            association__name__in=DEMO_NAMES
        ).delete()
        DiscountCode.objects.filter(code__in=DEMO_CODES).delete()
        deleted_count, _ = Association.objects.filter(name__in=DEMO_NAMES).delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"داده‌های نمونه انجمن‌ها پاک‌سازی شدند ({deleted_count} رکورد انجمن حذف شد)."
            )
        )
