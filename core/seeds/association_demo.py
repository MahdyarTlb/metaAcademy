"""داده‌های نمونه برای تست بخش انجمن‌های علمی و پنل انجمن (فقط DEBUG)."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.models import (
    Association,
    AssociationCollaborationRequest,
    AssociationPost,
    DiscountCode,
    Bootcamp,
    Webinar,
)

DEMO_PHONE_1 = "09120001101"
DEMO_PHONE_2 = "09120001102"
DEMO_NAMES = [
    "انجمن علمی مهندسی کامپیوتر دانشگاه خوارزمی",
    "انجمن علمی هوش مصنوعی دانشگاه بهشتی",
]
DEMO_CODES = ["KHU-CRS-20", "KHU-WEB-25", "SBU-CRS-15", "SBU-WEB-30"]


class Command(BaseCommand):
    help = "ساخت داده‌های نمونه برای تست پنل و بخش انجمن‌های علمی (فقط DEBUG)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="پاک‌سازی داده‌های نمونه قبلی انجمن‌ها قبل از ساخت مجدد",
        )

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("این دستور فقط در حالت DEBUG=True قابل اجراست.")

        if opts["reset"]:
            AssociationPost.objects.filter(association__name__in=DEMO_NAMES).delete()
            AssociationCollaborationRequest.objects.filter(
                association__name__in=DEMO_NAMES
            ).delete()
            DiscountCode.objects.filter(code__in=DEMO_CODES).delete()
            # حذف انجمن، ردیف‌های رابطه‌ی چندبه‌چند با دوره/وبینار را هم پاک می‌کند.
            Association.objects.filter(name__in=DEMO_NAMES).delete()

        assoc1, _ = Association.objects.get_or_create(
            name=DEMO_NAMES[0], 
            defaults={
                "organization": "دانشگاه خوارزمی",
                "city": "تهران / کرج",
                "contact_name": "سارا محمدی",
                "contact_phone": DEMO_PHONE_1,
                "contact_email": "ce.khu@example.ir",
                "is_active": True,
                "note": "انجمن نمونه فعال برای تست پنل",
            },
        )

        assoc2, _ = Association.objects.get_or_create(
            name=DEMO_NAMES[1],
            defaults={
                "organization": "دانشگاه شهید بهشتی",
                "city": "تهران",
                "contact_name": "امیرحسین کاظمی",
                "contact_phone": DEMO_PHONE_2,
                "contact_email": "ai.sbu@example.ir",
                "is_active": True,
                "note": "انجمن نمونه دوم برای تست کدهای تخفیف",
            },
        )

        sample_bootcamp = Bootcamp.objects.filter(is_active=True).first()
        if sample_bootcamp and not sample_bootcamp.associations.exists():
            sample_bootcamp.associations.add(assoc1)

        sample_webinar = Webinar.objects.filter(is_active=True).first()
        if sample_webinar and not sample_webinar.associations.exists():
            sample_webinar.associations.add(assoc1)

        expires = timezone.now() + timezone.timedelta(days=60)

        DiscountCode.objects.get_or_create(
            code="KHU-CRS-20",
            defaults={
                "scope": DiscountCode.SCOPE_COURSE,
                "kind": DiscountCode.KIND_PERCENT,
                "value": 20,
                "max_uses": 50,
                "is_active": True,
                "expires_at": expires,
                "association": assoc1,
            },
        )

        DiscountCode.objects.get_or_create(
            code="KHU-WEB-25",
            defaults={
                "scope": DiscountCode.SCOPE_WEBINAR,
                "kind": DiscountCode.KIND_PERCENT,
                "value": 25,
                "max_uses": 100,
                "is_active": True,
                "expires_at": expires,
                "association": assoc1,
            },
        )

        DiscountCode.objects.get_or_create(
            code="SBU-CRS-15",
            defaults={
                "scope": DiscountCode.SCOPE_COURSE,
                "kind": DiscountCode.KIND_FIXED,
                "value": 300_000,
                "max_uses": 30,
                "is_active": True,
                "expires_at": expires,
                "association": assoc2,
            },
        )

        DiscountCode.objects.get_or_create(
            code="SBU-WEB-30",
            defaults={
                "scope": DiscountCode.SCOPE_WEBINAR,
                "kind": DiscountCode.KIND_PERCENT,
                "value": 30,
                "max_uses": 80,
                "is_active": True,
                "expires_at": expires,
                "association": assoc2,
            },
        )

        AssociationPost.objects.get_or_create(
            association=assoc1,
            title="پوستر بوت‌کمپ پایتون و یادگیری بازی‌وار",
            defaults={
                "kind": AssociationPost.KIND_POSTER,
                "body": "ثبت‌نام اعضای انجمن با کد تخفیف اختصاصی دوره در پنل انجمن امکان‌پذیر است.",
                "external_url": "https://example.ir/python-bootcamp",
                "is_published": True,
                "status": AssociationPost.MODERATION_APPROVED,
            },
        )

        AssociationPost.objects.get_or_create(
            association=assoc2,
            title="اطلاعیه کارگاه مشترک گیمیفیکیشن در آموزش",
            defaults={
                "kind": AssociationPost.KIND_ANNOUNCEMENT,
                "body": "نشست هم‌اندیشی و کارگاه عملی طراحی چالش‌های تعاملی ویژه دانشجویان.",
                "external_url": "https://example.ir/gamification-workshop",
                "is_published": True,
                "status": AssociationPost.MODERATION_APPROVED,
            },
        )

        AssociationCollaborationRequest.objects.get_or_create(
            association=assoc1,
            title="برگزاری کارگاه آشنایی با گیمیفیکیشن ویژه اعضای انجمن",
            defaults={
                "topic": AssociationCollaborationRequest.TOPIC_GAMIFICATION_WORKSHOP,
                "description": "درخواست برگزاری یک کارگاه آنلاین دو ساعته برای اعضای انجمن در نیم‌سال جاری.",
                "status": AssociationCollaborationRequest.STATUS_IN_REVIEW,
                "admin_reply": "پیشنهاد بررسی شد؛ هماهنگی زمان‌بندی در حال انجام است.",
            },
        )

        AssociationCollaborationRequest.objects.get_or_create(
            association=assoc2,
            title="تولید محتوای تعاملی پایتون و هوش مصنوعی",
            defaults={
                "topic": AssociationCollaborationRequest.TOPIC_CONTENT_COOP,
                "description": "همکاری در طراحی تمرین‌های پروژه‌محور متناسب با نیاز دانشجویان.",
                "status": AssociationCollaborationRequest.STATUS_PENDING,
            },
        )

        self.stdout.write(
            self.style.SUCCESS("داده‌های نمونه انجمن‌ها با موفقیت ساخته شدند.")
        )
        self.stdout.write(f"شماره ورود انجمن ۱ ({assoc1.name}): {DEMO_PHONE_1}")
        self.stdout.write(f"شماره ورود انجمن ۲ ({assoc2.name}): {DEMO_PHONE_2}")
