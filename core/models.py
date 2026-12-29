from django.db import models
from django.core.validators import (
    MinValueValidator,
    MaxValueValidator,
    RegexValidator,
    EmailValidator,
)
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
import datetime
import json
import re
import secrets
from types import SimpleNamespace
from urllib.parse import urlencode

from .quiz_schemas import (
    QUIZ_TYPE_CHOICES,
    validate_quiz_payload,
)


class ReferralSource(models.Model):
    """منبع معرفی — مثلاً «علی احمدی» یا «کمپین اینستاگرام»"""

    name = models.CharField(max_length=100, verbose_name="نام")
    code = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="کد",
        help_text="فقط حروف انگلیسی و عدد. مثلاً: ali یا insta-campaign",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")

    class Meta:
        verbose_name = "منبع معرفی"
        verbose_name_plural = "منابع معرفی"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    @property
    def register_link(self):
        return f"/register/?ref={self.code}"

    def bootcamp_link(self, slug):
        """لینک اختصاصی برای یه دوره — کاربر تصمیم می‌گیره."""
        return f"/bootcamps/{slug}/?ref={self.code}"

    @property
    def students_count(self):
        return self.students.count()

    @property
    def enrollments_count(self):
        return self.enrollments.count()


class VideoLink(models.Model):
    session_id = models.IntegerField(unique=True)
    video_url = models.URLField(blank=True, null=True)
    chat_url = models.URLField(blank=True, null=True, default="")
    is_live = models.BooleanField(default=True)


class Bootcamp(models.Model):
    title = models.CharField(max_length=150, verbose_name="عنوان دوره")

    title_en = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="عنوان انگلیسی دوره",
        help_text="روی مدرک انگلیسی چاپ می‌شود. مثلاً: Introductory Python",
    )

    slug = models.SlugField(
        max_length=160,
        unique=True,
        verbose_name="آدرس صفحه (Slug)",
        help_text="فقط حروف انگلیسی، عدد و خط تیره. مثال: python-summer",
    )

    syllabus = models.TextField(blank=True, verbose_name="سرفصل‌ها")

    subtitle = models.CharField(
        max_length=250, blank=True, verbose_name="زیرعنوان کوتاه"
    )

    summary = models.TextField(
        max_length=400,
        verbose_name="توضیح کوتاه",
        help_text="برای کارت دوره در صفحه‌ی لیست دوره‌ها استفاده می‌شود.",
    )

    description = models.TextField(
        verbose_name="توضیح کامل", help_text="برای صفحه‌ی اختصاصی دوره استفاده می‌شود."
    )

    teacher = models.CharField(max_length=50, verbose_name="نام مدرس")

    cover_image = models.ImageField(
        upload_to="bootcamps/covers/", blank=True, null=True, verbose_name="تصویر کاور"
    )

    price = models.PositiveIntegerField(
        default=0,
        verbose_name="قیمت (تومان)",
        help_text="برای دوره‌ی رایگان، صفر بگذارید.",
    )

    certificate_fee = models.PositiveIntegerField(
        default=0,
        verbose_name="هزینه صدور مدرک (تومان)",
        help_text="صفر یعنی مدرک رایگان. اگه پر باشه، کاربر می‌تونه بعداً مدرک بخره.",
    )

    certificate_template = models.ImageField(
        upload_to="certificate_templates/",
        blank=True,
        null=True,
        verbose_name="تمپلیت مدرک",
        help_text="اگه خالی بمونه، از تمپلیت پیش‌فرض استفاده می‌شه.",
    )

    certificate_hours = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name="مدت دوره (ساعت)",
        help_text="فقط روی مدرک انگلیسی چاپ می‌شود (مثلاً 10). خالی = چاپ نمی‌شود.",
    )

    certificate_template_en = models.ImageField(
        upload_to="certificate_templates/",
        blank=True,
        null=True,
        verbose_name="تمپلیت مدرک انگلیسی",
        help_text="اختیاری. اگر خالی بماند، مدرک انگلیسی با طرح پیش‌فرض ساخته می‌شود. "
        "اگر بگذاری، فقط نام و کد رهگیری روی آن چاپ می‌شود (بقیه‌ی متن باید داخل تصویر باشد).",
    )

    duration_weeks = models.PositiveSmallIntegerField(
        blank=True, null=True, verbose_name="مدت دوره (هفته)"
    )

    sessions_count = models.PositiveSmallIntegerField(
        blank=True, null=True, verbose_name="تعداد جلسات"
    )

    start_date = models.DateField(blank=True, null=True, verbose_name="تاریخ شروع")

    capacity = models.PositiveIntegerField(
        blank=True, null=True, verbose_name="ظرفیت ثبت‌نام"
    )

    remaining_capacity = models.PositiveIntegerField(
        blank=True, null=True, verbose_name="ظرفیت ثبت‌نام باقیمانده"
    )

    telegram_group_url = models.URLField(
        blank=True,
        null=True,
        verbose_name="لینک گروه تلگرام",
        help_text="لینک دعوت گروه پشتیبانی تلگرام این دوره",
    )
    bale_group_url = models.URLField(
        blank=True,
        null=True,
        verbose_name="لینک گروه بله",
        help_text="لینک دعوت گروه پشتیبانی بله این دوره",
    )

    is_active = models.BooleanField(default=True, verbose_name="نمایش در سایت")

    is_registration_open = models.BooleanField(
        default=True, verbose_name="ثبت‌نام باز است"
    )

    is_gamified = models.BooleanField(
        default=False,
        verbose_name="گیمیفیکیشن و همزاد دیجیتال فعال",
        help_text="اگه فعال باشه، صفحه‌ی جلسات این دوره تب‌های مأموریت، کوییز و دوقلوی دیجیتالرو نشون می‌ده.",
    )

    order = models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب نمایش")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")

    associations = models.ManyToManyField(
        "Association",
        blank=True,
        related_name="bootcamps",
        verbose_name="انجمن‌های همکار",
    )

    class Meta:
        verbose_name = "بوت‌کمپ"
        verbose_name_plural = "بوت‌کمپ‌ها"
        ordering = ["order", "-created_at"]

    def partner_associations(self):
        """انجمن‌های فعالِ همکار (اگر prefetch_related('associations') زده شده باشد کوئری اضافه نمی‌زند)."""
        return [a for a in self.associations.all() if a.is_active]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("core:bootcamp_detail", kwargs={"slug": self.slug})

    @property
    def is_free(self):
        return self.price == 0

    @property
    def is_full(self):
        return self.capacity is not None and (self.remaining_capacity or 0) <= 0

    @property
    def can_register(self):
        return self.is_registration_open and not self.is_full

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._original_capacity = self.capacity

    def save(self, *args, **kwargs):
        if self.remaining_capacity is None:
            self.remaining_capacity = self.capacity
        else:
            old_cap = self._original_capacity or 0
            new_cap = self.capacity or 0
            if old_cap != new_cap:
                diff = new_cap - old_cap
                self.remaining_capacity = max(0, (self.remaining_capacity or 0) + diff)

        super().save(*args, **kwargs)
        self._original_capacity = self.capacity


class Student(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام و نام خانوادگی")

    name_en = models.CharField(
        max_length=60,
        blank=True,
        verbose_name="نام لاتین (روی مدرک انگلیسی)",
        help_text="با حروف انگلیسی، مثلاً: Ali Rezaei",
    )

    age = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(99)],
        verbose_name="سن",
    )

    referred_by = models.ForeignKey(
        ReferralSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="students",
        verbose_name="معرف",
    )

    phone_number = models.CharField(
        max_length=11,
        validators=[
            RegexValidator(
                regex=r"^09\d{9}$",
                message="شماره تلفن صحیح نیست، حتما با اعداد انگلیسی وارد کنید.",
            )
        ],
        unique=True,
        null=True,
        blank=True,
        verbose_name="شماره تلفن",
    )

    national_code = models.CharField(
        null=True, blank=True, verbose_name="کدملی", max_length=10
    )

    email = models.EmailField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="ایمیل",
        validators=[EmailValidator(message="ایمیل وارد شده صحیح نیست")],
    )

    password = models.CharField(
        max_length=128, blank=True, null=True, verbose_name="رمز عبور"
    )

    reshte = models.CharField(
        max_length=50, verbose_name="رشته تحصیلی دانشگاه/پایه مدرسه"
    )

    school = models.CharField(max_length=200, verbose_name="دانشگاه/مدرسه")

    city = models.CharField(max_length=100, verbose_name="شهر")

    moaref = models.CharField(
        max_length=100, blank=True, null=True, verbose_name="نحوه آشنایی با بوتکمپ"
    )

    bootcamps = models.ManyToManyField(
        Bootcamp,
        through="Enrollment",
        related_name="students",
        blank=True,
        verbose_name="دوره‌های ثبت‌نام‌شده",
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین ویرایش")

    class Meta:
        verbose_name = "دانشجو"
        verbose_name_plural = "دانشجویان"
        ordering = ["-created_at"]
        # constraints = [
        #     models.UniqueConstraint(
        #         fields=['national_code'],
        #         condition=models.Q(national_code__isnull=False),
        #         name='unique_national_code_when_set',
        #     ),
        # ]

    def __str__(self):
        return self.name


class Signature(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="signature"
    )
    image = models.ImageField(upload_to="signatures/", verbose_name="عکس امضا")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.user.username


class PaymentRequest(models.Model):
    enrollment = models.OneToOneField(
        "Enrollment",
        on_delete=models.CASCADE,
        related_name="payment_request",
        verbose_name="ثبت‌نام",
        null=True,
        blank=True,
    )
    tracking_code = models.CharField(max_length=50, verbose_name="کد پیگیری")
    amount_due = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="مبلغ پرداخت‌شده (تومان)",
        help_text="مبلغ نهایی بعد از کد تخفیف.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # این مدل فقط «پرداخت پول مدرک» است (پرداخت پول دوره روی خودِ ثبت‌نام ذخیره می‌شود)
        verbose_name = "پرداخت مدرک"
        verbose_name_plural = "پرداخت‌های مدرک"

    def __str__(self):
        if not self.enrollment_id:
            return f"پرداخت مدرک ({self.tracking_code})"
        return f"{self.enrollment.student.name} - {self.enrollment.bootcamp.title}"


class Session(models.Model):
    TYPE_CHOICES = [
        ("online", "آنلاین"),
        ("offline", "آفلاین"),
        ("in_person", "حضوری"),
    ]

    bootcamp = models.ForeignKey(
        Bootcamp, on_delete=models.CASCADE, related_name="sessions", verbose_name="دوره"
    )
    number = models.PositiveSmallIntegerField(verbose_name="شماره جلسه")
    title = models.CharField(max_length=200, verbose_name="عنوان جلسه")
    description = models.TextField(blank=True, verbose_name="توضیحات")

    session_type = models.CharField(
        max_length=12, choices=TYPE_CHOICES, default="online", verbose_name="نوع جلسه"
    )
    date = models.DateField(verbose_name="تاریخ برگزاری")

    video_url = models.URLField(blank=True, null=True, verbose_name="لینک ویدیو/پخش")
    chat_url = models.URLField(blank=True, null=True, verbose_name="لینک چت")
    location = models.CharField(
        max_length=200, blank=True, verbose_name="آدرس (برای حضوری)"
    )
    is_live = models.BooleanField(default=False, verbose_name="در حال پخش زنده")

    quiz_count = models.PositiveSmallIntegerField(
        default=3,
        validators=[MaxValueValidator(20)],
        verbose_name="تعداد سوال کوییز",
        help_text="از بانک سوال‌های این جلسه، همین تعداد سوال به دانشجو نشون داده می‌شه. "
        "صفر = کوییز غیرفعال.",
    )

    class Meta:
        verbose_name = "جلسه"
        verbose_name_plural = "جلسات"
        unique_together = [("bootcamp", "number")]
        ordering = ["number"]

    def __str__(self):
        return f"{self.bootcamp.title} — جلسه {self.number}: {self.title}"

    @property
    def is_passed(self):
        """خودکار بر اساس تاریخ چک می‌شه — نیازی به cron نیست."""
        return self.date < timezone.now().date()

    @property
    def status(self):
        today = timezone.now().date()
        if self.date < today:
            return "passed"
        if self.date == today:
            return "today"
        return "upcoming"

    @property
    def status_label(self):
        return {
            "passed": "برگزار شد",
            "today": "امروز",
            "upcoming": "به زودی",
        }[self.status]


class Enrollment(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="enrollments",
        verbose_name="دانشجو",
    )
    bootcamp = models.ForeignKey(
        Bootcamp,
        on_delete=models.CASCADE,
        related_name="enrollments",
        verbose_name="دوره",
    )
    tracking_code = models.CharField(
        max_length=7,
        unique=True,
        null=True,
        blank=True,
        verbose_name="کد رهگیری مدرک",
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت‌نام")
    with_certificate = models.BooleanField(
        default=False, verbose_name="ثبت‌نام با مدرک"
    )
    certificate_fee_paid = models.PositiveIntegerField(
        default=0, verbose_name="هزینه‌ی پرداخت‌شده مدرک"
    )
    is_certified = models.BooleanField(default=False, verbose_name="مدرک صادر شد")
    certificate_file = models.ImageField(
        upload_to="certificates/", blank=True, null=True, verbose_name="فایل مدرک"
    )
    certificate_file_en = models.ImageField(
        upload_to="certificates/en/",
        blank=True,
        null=True,
        verbose_name="فایل مدرک انگلیسی",
    )
    certificate_issued_at = models.DateTimeField(
        blank=True, null=True, verbose_name="تاریخ صدور"
    )
    certificate_name = models.CharField(
        max_length=50,
        blank=True,
        default="",
        verbose_name="نام روی مدرک فارسی",
        help_text="نامی که دانشجو هنگام صدور مدرک وارد کرده (مستقل از نام پروفایل).",
    )
    certificate_name_en = models.CharField(
        max_length=60,
        blank=True,
        default="",
        verbose_name="نام روی مدرک انگلیسی",
    )
    referral_source = models.ForeignKey(
        ReferralSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="enrollments",
        verbose_name="منبع معرفی",
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="ثبت‌نام فعال",
        help_text="برای دوره‌های پولی تا تأیید پرداخت False می‌مونه.",
    )
    registration_tracking_code = models.CharField(
        max_length=50, blank=True, null=True, verbose_name="کد پیگیری پرداخت ثبت‌نام"
    )
    registration_paid_at = models.DateTimeField(
        blank=True, null=True, verbose_name="تاریخ تأیید پرداخت ثبت‌نام"
    )
    registration_payment_submitted = models.BooleanField(
        default=False, verbose_name="کد پیگیری پرداخت ارسال شد"
    )
    registration_amount_due = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="مبلغ پرداخت‌شده‌ی ثبت‌نام (تومان)",
        help_text="مبلغ نهایی بعد از کد تخفیف؛ هنگام ارسال کد پیگیری ثبت می‌شود.",
    )
    certificate_in_registration = models.BooleanField(
        default=False,
        verbose_name="هزینه‌ی مدرک همراه ثبت‌نام پرداخت شد",
        help_text="اگر روشن باشد، مرحله‌ی جدا برای پرداخت مدرک نمایش داده نمی‌شود.",
    )

    class Meta:
        verbose_name = "ثبت‌نام"
        verbose_name_plural = "ثبت‌نام‌ها"
        unique_together = [("student", "bootcamp")]  # ← جلوگیری از ثبت‌نام تکراری
        ordering = ["-created_at"]

    @property
    def cert_name_fa(self):
        """نام چاپ‌شده روی مدرک فارسی (اگر خالی بود، نام پروفایل)."""
        return self.certificate_name or self.student.name

    @property
    def cert_name_en(self):
        """نام چاپ‌شده روی مدرک انگلیسی (اگر خالی بود، نام لاتین قدیمیِ پروفایل)."""
        return self.certificate_name_en or self.student.name_en or ""

    def __str__(self):
        return f"{self.student.name} → {self.bootcamp.title}"

    @property
    def is_completed(self):
        """همه‌ی جلسات دوره برگزار شده."""
        sessions = self.bootcamp.sessions.all()
        if not sessions.exists():
            return False
        return all(s.is_passed for s in sessions)

    @property
    def passed_sessions_count(self):
        return sum(1 for s in self.bootcamp.sessions.all() if s.is_passed)

    # ── وضعیت «پرداخت پول مدرک» ─────────────────────────────────────────
    # صدور مدرک تا پایان دوره قفل است، ولی «پرداخت پول مدرک» هر زمان باز است
    # (به‌جز وقتی ثبت‌نام دوره بسته شده باشد).

    @property
    def certificate_paid(self):
        """هزینه‌ی مدرک تأیید/تسویه شده (تأیید ادمین، همراه ثبت‌نام، یا تخفیف کامل)."""
        return bool(self.is_certified or self.certificate_in_registration)

    @property
    def certificate_state(self):
        """
        یکی از:
          issued   → مدرک صادر و آماده‌ی دانلود
          ready    → پرداخت تسویه + دوره تمام → دانشجو می‌تواند مدرک را صادر کند
          waiting  → پرداخت تسویه (یا مدرک پولی نیست) ولی دوره هنوز تمام نشده
          pending  → کد پیگیری ثبت شده و منتظر تأیید پشتیبانی است
          pay      → مدرک پولی است و هنوز پرداخت نشده → پرداخت باز است
          closed   → مثل pay، ولی ثبت‌نام دوره بسته شده → پرداخت ممکن نیست
        """
        fee = self.bootcamp.certificate_fee or 0
        if self.is_certified and self.certificate_file:
            return "issued"
        if fee > 0 and not self.certificate_paid:
            if PaymentRequest.objects.filter(enrollment=self).exists():
                return "pending"
            return "pay" if self.bootcamp.is_registration_open else "closed"
        if self.is_completed and (self.with_certificate or self.certificate_paid):
            return "ready"
        return "waiting"


@transaction.atomic
def enroll_student(student, bootcamp, *, with_certificate=False, silent=False):
    bootcamp = Bootcamp.objects.select_for_update().get(pk=bootcamp.pk)

    if Enrollment.objects.filter(student=student, bootcamp=bootcamp).exists():
        if silent:
            return None
        raise ValidationError("شما قبلاً در این دوره ثبت‌نام کرده‌اید.")

    if not bootcamp.can_register:
        if silent:
            return None
        raise ValidationError("ثبت‌نام این دوره بسته است.")

    enrollment = Enrollment.objects.create(
        student=student,
        bootcamp=bootcamp,
        with_certificate=with_certificate,
        certificate_fee_paid=bootcamp.certificate_fee if with_certificate else 0,
    )

    if bootcamp.remaining_capacity is not None:
        bootcamp.remaining_capacity -= 1
        bootcamp.save(update_fields=["remaining_capacity"])

    return enrollment


# ═══════════════════════════════════════════════════════════════
#  گیمیفیکیشن و همزاد دیجیتال (Learning Twin)
#  - Concept:        مفهوم درسی (مثلاً Closure)
#  - Challenge:      مأموریت کدنویسی + ChallengeTest (تست‌های آن)
#  - QuizQuestion:   بانک سوال‌های کوییز سریع
#  - *Attempt:       ثبت هر تلاش دانشجو
#  - TwinSkill:      تسلط هر دانشجو در هر مفهوم (قلب همزاد)
#  - GameProfile / XPEvent / Badge: XP، سطح، streak و نشان‌ها
# ═══════════════════════════════════════════════════════════════


class Concept(models.Model):
    bootcamp = models.ForeignKey(
        Bootcamp, on_delete=models.CASCADE, related_name="concepts", verbose_name="دوره"
    )
    name = models.CharField(max_length=100, verbose_name="نام مفهوم")
    slug = models.SlugField(
        max_length=100,
        verbose_name="شناسه",
        help_text="انگلیسی و بدون فاصله. مثلاً: closure",
    )
    description = models.TextField(blank=True, verbose_name="توضیح کوتاه")
    prerequisites = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        related_name="unlocks",
        verbose_name="پیش‌نیازها",
        help_text="مفهوم‌هایی که باید قبل از این مفهوم یاد گرفته شوند.",
    )
    order = models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب")
    group = models.CharField(
        max_length=40,
        blank=True,
        verbose_name="دسته",
        help_text="برای خلاصه‌کردن نقشه‌ی مهارت‌ها وقتی مفهوم‌ها زیادند. مثلاً: توابع",
    )

    class Meta:
        verbose_name = "مفهوم درسی"
        verbose_name_plural = "مفاهیم درسی"
        ordering = ["bootcamp", "order", "id"]
        unique_together = [("bootcamp", "slug")]

    def __str__(self):
        return f"{self.name} ({self.bootcamp.title})"


class Challenge(models.Model):
    DIFFICULTY_CHOICES = [(1, "آسان"), (2, "متوسط"), (3, "سخت")]

    session = models.ForeignKey(
        Session,
        on_delete=models.CASCADE,
        related_name="challenges",
        verbose_name="جلسه",
    )
    concept = models.ForeignKey(
        Concept,
        on_delete=models.PROTECT,
        related_name="challenges",
        verbose_name="مفهوم",
    )
    title = models.CharField(max_length=200, verbose_name="عنوان مأموریت")
    description = models.TextField(verbose_name="توضیح مأموریت")
    starter_code = models.TextField(
        blank=True,
        verbose_name="کد اولیه",
        help_text="کدی که اول توی ادیتور دانشجو نمایش داده می‌شه.",
    )
    solution_code = models.TextField(
        blank=True,
        verbose_name="راه‌حل مرجع (فقط ادمین)",
        help_text="دانشجو نمی‌بینه. برای تست خود تست‌ها استفاده می‌شه.",
    )
    sample_calls = models.TextField(
        blank=True,
        verbose_name="ورودی‌های نمونه‌ی تابع",
        help_text="فقط برای مأموریت‌های تابع. هر خط یک فراخوانی، مثلاً sum(2, 3)",
    )
    hint = models.TextField(blank=True, verbose_name="راهنما")
    difficulty = models.PositiveSmallIntegerField(
        choices=DIFFICULTY_CHOICES, default=1, verbose_name="سختی"
    )
    xp = models.PositiveSmallIntegerField(
        default=30, validators=[MaxValueValidator(500)], verbose_name="XP"
    )
    order = models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب")
    is_active = models.BooleanField(default=True, verbose_name="فعال")

    class Meta:
        verbose_name = "مأموریت"
        verbose_name_plural = "مأموریت‌ها"
        ordering = ["session", "order", "id"]

    def __str__(self):
        return f"{self.title} (جلسه {self.session.number})"

    def clean(self):
        super().clean()
        if self.session_id and self.concept_id:
            if self.concept.bootcamp_id != self.session.bootcamp_id:
                raise ValidationError(
                    {"concept": "مفهوم باید متعلق به همین دوره باشد."}
                )


def challenge_solutions(challenge):
    codes = [challenge.solution_code] + [s.code for s in challenge.extra_solutions.all()]
    return [c for c in codes if c.strip()]


def challenge_public_text(challenge):
    """متن‌هایی که دانشجو می‌بیند؛ اسم متغیر/تابعِ اجباری از همین‌ها فهمیده می‌شود."""
    return '\n'.join([challenge.title, challenge.description,
                      challenge.starter_code, challenge.sample_calls])


def uses_comparison(challenge):
    """
    تصحیح با مقایسه. تنها استثنا: مأموریت تابعیِ قدیمی که هنوز «ورودی نمونه»
    ندارد، چیزی هم چاپ نمی‌کند ولی تست دارد؛ تا آن موقع با همان تست‌ها تصحیح می‌شود.
    """
    from .sandbox import defines_function

    solutions = challenge_solutions(challenge)
    if not solutions:
        return not challenge.tests.all()
    if challenge.sample_calls.strip() or not challenge.tests.all():
        return True
    if any('console.log' in code for code in solutions):
        return True
    return not any(defines_function(code) for code in solutions)


class ChallengeSolution(models.Model):
    """راه‌حل‌های دیگرِ درست؛ کد دانشجو اگر با هرکدام یکی شود قبول است."""

    challenge = models.ForeignKey(
        Challenge, on_delete=models.CASCADE, related_name="extra_solutions",
        verbose_name="مأموریت",
    )
    code = models.TextField(verbose_name="راه‌حل")
    order = models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب")

    class Meta:
        verbose_name = "راه‌حل مرجع دیگر"
        verbose_name_plural = "راه‌حل‌های مرجع دیگر"
        ordering = ["order", "id"]

    def __str__(self):
        return f"راه‌حل {self.pk}"


_JS_IDENTIFIER = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")


class ChallengeTest(models.Model):
    KIND_CODE = "code"
    KIND_SIMPLE = "simple"
    KIND_CHOICES = [
        ("log_line", "console.log: خط شماره‌ی N برابر باشد با"),
        ("log_has", "console.log: یکی از خط‌ها برابر باشد با"),
        ("log_count", "console.log: تعداد خط‌ها"),
        ("var", "متغیر: مقدار"),
        ("var_type", "متغیر: نوع"),
        ("prop", "آبجکت: مقدار یک ویژگی"),
        ("length", "آرایه یا رشته: طول"),
        ("includes", "آرایه یا رشته: شامل باشد"),
        (KIND_SIMPLE, "تابع: خروجی"),
        ("func_type", "تابع: نوع خروجی"),
        ("func_exists", "تابع: تعریف شده باشد"),
        ("throws", "تابع: خطا بدهد (throw)"),
        ("uses", "ساختار کد: باید استفاده شود"),
        ("not_uses", "ساختار کد: نباید استفاده شود"),
        (KIND_CODE, "پیشرفته: کد تست (JavaScript)"),
    ]
    VALUE_TYPE_CHOICES = [
        ("auto", "تشخیص خودکار"),
        ("text", "متن"),
        ("number", "عدد"),
        ("bool", "درست / غلط"),
        ("json", "آرایه یا آبجکت (JSON)"),
        ("null", "null"),
        ("undefined", "undefined"),
    ]
    TYPE_NAME_CHOICES = [
        ("number", "عدد (number)"),
        ("string", "رشته (string)"),
        ("boolean", "بولین (boolean)"),
        ("array", "آرایه (array)"),
        ("object", "آبجکت (object)"),
        ("function", "تابع (function)"),
        ("undefined", "undefined"),
        ("null", "null"),
    ]
    KEYWORD_CHOICES = [
        ("const", "const"), ("let", "let"), ("var", "var"),
        ("if", "if"), ("else", "else"), ("switch", "switch"),
        ("for", "for"), ("while", "while"),
        ("function", "function"), ("arrow", "تابع پیکانی =>"), ("return", "return"),
        ("template", "template literal (بک‌تیک)"),
        ("map", ".map()"), ("filter", ".filter()"), ("reduce", ".reduce()"),
        ("forEach", ".forEach()"),
    ]

    challenge = models.ForeignKey(
        Challenge,
        on_delete=models.CASCADE,
        related_name="tests",
        verbose_name="مأموریت",
    )
    kind = models.CharField(
        max_length=20, choices=KIND_CHOICES, default=KIND_CODE, verbose_name="نوع تست"
    )
    description = models.CharField(
        max_length=200,
        verbose_name="توضیح برای دانشجو",
        help_text="مثلاً: اولین فراخوانی ۱ برمی‌گرداند",
    )
    code = models.TextField(
        blank=True,
        verbose_name="کد تست",
        help_text="با تابع expect(واقعی, مورد‌انتظار) بنویس. مثال: "
        "const c = makeCounter(); expect(c(), 1);",
    )
    func_name = models.CharField(
        max_length=60, blank=True, verbose_name="نام متغیر یا تابع"
    )
    prop_name = models.CharField(
        max_length=60, blank=True, verbose_name="نام ویژگی",
        help_text="مثلاً name یا address.city",
    )
    position = models.PositiveSmallIntegerField(default=1, verbose_name="شماره‌ی خط console.log")
    value_type = models.CharField(
        max_length=10, choices=VALUE_TYPE_CHOICES, default="auto", verbose_name="نوع مقدار"
    )
    type_name = models.CharField(
        max_length=10, choices=TYPE_NAME_CHOICES, blank=True, verbose_name="نوع مورد انتظار"
    )
    keyword = models.CharField(
        max_length=10, choices=KEYWORD_CHOICES, blank=True, verbose_name="دستور"
    )
    args_json = models.CharField(
        max_length=300,
        blank=True,
        default="[]",
        verbose_name="ورودی‌های تابع",
        help_text='با ویرگول جدا کن: 2, 3 یا "علی". برای یک ورودیِ آرایه: [[1, 2]]',
    )
    expected_json = models.CharField(
        max_length=300,
        blank=True,
        verbose_name="مقدار مورد انتظار",
        help_text="متن را بدون کوتیشن بنویس (نوع مقدار: متن).",
    )
    is_hidden = models.BooleanField(
        default=False,
        verbose_name="مخفی",
        help_text="کد تست به دانشجو نشون داده نمی‌شه، فقط توضیحش.",
    )
    order = models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب")

    class Meta:
        verbose_name = "تست"
        verbose_name_plural = "تست‌ها"
        ordering = ["challenge", "order", "id"]

    def __str__(self):
        return self.description

    # نوع‌هایی که اسم متغیر/تابع لازم دارند و نوع‌هایی که مقدار مورد انتظار دارند
    NEEDS_NAME = {"var", "var_type", "prop", "length", "includes", "simple",
                  "func_type", "func_exists", "throws"}
    NEEDS_VALUE = {"log_line", "log_has", "log_count", "var", "prop", "length",
                   "includes", "simple"}

    def _value(self):
        """مقدار مورد انتظار به صورت مقدار پایتونی (برای undefined استفاده نمی‌شود)."""
        raw = self.expected_json or ""
        digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
        kind = self.value_type
        if kind == "text":
            return raw
        if kind == "null":
            return None
        if kind == "bool":
            word = raw.strip().lower()
            if word in ("true", "درست"):
                return True
            if word in ("false", "غلط"):
                return False
            raise ValueError("یکی از true یا false (درست / غلط) را بنویس.")
        if kind == "number":
            value = json.loads(raw.strip().translate(digits))
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("عدد معتبر بنویس.")
            return value
        if kind == "json":
            return json.loads(raw)
        try:  # auto
            return json.loads(raw)
        except ValueError:
            return raw

    def _value_js(self):
        if self.value_type == "undefined":
            return "undefined"
        return json.dumps(self._value(), ensure_ascii=False)

    def _count(self):
        text = (self.expected_json or "").strip()
        if not text.isdigit():
            raise ValueError("یک عدد صحیح (۰ یا بیشتر) بنویس.")
        return int(text)

    def _args(self):
        text = (self.args_json or "").strip()
        if not text.startswith("["):
            text = f"[{text}]"
        args = json.loads(text)
        if not isinstance(args, list):
            raise ValueError("ورودی‌ها معتبر نیستند.")
        return args

    def clean(self):
        super().clean()
        if self.kind == self.KIND_CODE:
            if not self.code.strip():
                raise ValidationError({"code": "برای نوع «کد تست» باید کد بنویسید."})
            return

        errors = {}
        if self.kind in self.NEEDS_NAME and not _JS_IDENTIFIER.match(self.func_name or ""):
            errors["func_name"] = "نام معتبر متغیر یا تابع را بنویسید."
        if self.kind == "prop" and not all(
                _JS_IDENTIFIER.match(part) for part in (self.prop_name or "").split(".")):
            errors["prop_name"] = "نام ویژگی معتبر نیست."
        if self.kind == "log_line" and not self.position:
            errors["position"] = "شماره‌ی خط از ۱ شروع می‌شود."
        if self.kind in ("var_type", "func_type") and not self.type_name:
            errors["type_name"] = "نوع را انتخاب کنید."
        if self.kind in ("uses", "not_uses") and not self.keyword:
            errors["keyword"] = "دستور را انتخاب کنید."
        if self.kind in ("simple", "func_type", "throws"):
            try:
                self._args()
            except ValueError:
                errors["args_json"] = 'ورودی‌ها معتبر نیستند. مثال: 2, 3 یا "علی"'
        if self.kind in self.NEEDS_VALUE:
            try:
                if self.kind in ("log_count", "length"):
                    self._count()
                elif self.value_type != "undefined":
                    if self.value_type not in ("text", "null") and not self.expected_json.strip():
                        raise ValueError("مقدار مورد انتظار را بنویسید.")
                    self._value()
            except ValueError as error:
                message = str(error)
                if isinstance(error, json.JSONDecodeError):
                    message = "مقدار با نوع انتخاب‌شده سازگار نیست."
                errors["expected_json"] = message
        if errors:
            raise ValidationError(errors)

    def build_js(self):
        """کد JavaScript نهایی تست (برای اجرا توی رانر مرورگر و سرور)."""
        kind = self.kind
        name = self.func_name
        if kind == self.KIND_CODE:
            return self.code
        if kind == "log_line":
            return f"expect(logs[{self.position - 1}], {self._value_js()});"
        if kind == "log_has":
            return (f"if (!logs.some(function (l) {{ try {{ expect(l, {self._value_js()}); return true; }} "
                    "catch (e) { return false; } })) "
                    'throw new Error("این خروجی در console.log پیدا نشد");')
        if kind == "log_count":
            return f"expect(logs.length, {self._count()});"
        if kind == "var":
            return f"expect({name}, {self._value_js()});"
        if kind == "var_type":
            return f'expect({self._type_js(name)}, "{self.type_name}");'
        if kind == "prop":
            return f"expect({name}.{self.prop_name}, {self._value_js()});"
        if kind == "length":
            return f"expect({name}.length, {self._count()});"
        if kind == "includes":
            return f"expect({name}.includes({self._value_js()}), true);"
        if kind == "func_exists":
            return f'expect(typeof {name}, "function");'

        if kind in ("uses", "not_uses"):
            word = self.keyword
            if word == "arrow":
                pattern = "=>"
            elif word == "template":
                pattern = "`"
            elif word in ("map", "filter", "reduce", "forEach"):
                pattern = rf"\.{word}\s*\("
            else:
                pattern = rf"\b{word}\b"
            label = dict(self.KEYWORD_CHOICES)[word]
            if kind == "uses":
                condition, message = f"!/{pattern}/.test(source)", f"باید از {label} استفاده کنی"
            else:
                condition, message = f"/{pattern}/.test(source)", f"نباید از {label} استفاده کنی"
            return f"if ({condition}) throw new Error({json.dumps(message, ensure_ascii=False)});"

        args = json.dumps(self._args(), ensure_ascii=False)
        call = f"{name}(...{args})"
        if kind == "func_type":
            return f'const r = {call}; expect({self._type_js("r")}, "{self.type_name}");'
        if kind == "throws":
            return (f'expect(typeof {name}, "function"); let threw = false; '
                    f"try {{ {call}; }} catch (e) {{ threw = true; }} "
                    'if (!threw) throw new Error("انتظار می‌رفت تابع خطا بدهد");')
        return f"expect({call}, {self._value_js()});"

    @staticmethod
    def _type_js(name):
        return f'Array.isArray({name}) ? "array" : {name} === null ? "null" : typeof {name}'


class QuizQuestion(models.Model):
    DIFFICULTY_CHOICES = Challenge.DIFFICULTY_CHOICES

    session = models.ForeignKey(
        Session,
        on_delete=models.CASCADE,
        related_name="quiz_questions",
        verbose_name="جلسه",
    )
    concept = models.ForeignKey(
        Concept,
        on_delete=models.PROTECT,
        related_name="quiz_questions",
        verbose_name="مفهوم",
    )
    qtype = models.CharField(
        max_length=20, choices=QUIZ_TYPE_CHOICES, verbose_name="نوع سوال"
    )
    prompt = models.CharField(max_length=300, verbose_name="صورت سوال")
    payload = models.JSONField(
        default=dict,
        verbose_name="محتوای سوال (JSON)",
        help_text="ساختار بسته به نوع سوال فرق می‌کنه؛ مثال‌ها زیر فرم هست.",
    )
    explanation = models.TextField(
        blank=True,
        verbose_name="توضیح جواب",
        help_text="بعد از پاسخ‌دادن به دانشجو نشون داده می‌شه.",
    )
    difficulty = models.PositiveSmallIntegerField(
        choices=DIFFICULTY_CHOICES, default=1, verbose_name="سختی"
    )
    xp = models.PositiveSmallIntegerField(
        default=20, validators=[MaxValueValidator(500)], verbose_name="XP"
    )
    is_active = models.BooleanField(default=True, verbose_name="فعال")

    class Meta:
        verbose_name = "سوال کوییز"
        verbose_name_plural = "بانک سوال کوییز"
        ordering = ["session", "id"]

    def __str__(self):
        return f"[{self.get_qtype_display()}] {self.prompt[:50]}"

    def clean(self):
        super().clean()
        if self.qtype:
            validate_quiz_payload(self.qtype, self.payload)
        if self.session_id and self.concept_id:
            if self.concept.bootcamp_id != self.session.bootcamp_id:
                raise ValidationError(
                    {"concept": "مفهوم باید متعلق به همین دوره باشد."}
                )


class ChallengeAttempt(models.Model):
    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        related_name="challenge_attempts",
        verbose_name="ثبت‌نام",
    )
    challenge = models.ForeignKey(
        Challenge,
        on_delete=models.CASCADE,
        related_name="attempts",
        verbose_name="مأموریت",
    )
    code = models.TextField(blank=True, verbose_name="کد ارسالی")
    passed = models.BooleanField(default=False, verbose_name="موفق")
    tests_passed = models.PositiveSmallIntegerField(
        default=0, verbose_name="تست‌های پاس‌شده"
    )
    tests_total = models.PositiveSmallIntegerField(default=0, verbose_name="کل تست‌ها")
    hints_used = models.PositiveSmallIntegerField(
        default=0, verbose_name="راهنمای استفاده‌شده"
    )
    attempt_no = models.PositiveSmallIntegerField(default=1, verbose_name="تلاش چندم")
    duration_sec = models.PositiveIntegerField(default=0, verbose_name="مدت (ثانیه)")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان")

    class Meta:
        verbose_name = "تلاش مأموریت"
        verbose_name_plural = "تلاش‌های مأموریت"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["enrollment", "challenge"])]

    def __str__(self):
        return f"{self.enrollment.student.name} · {self.challenge.title} · {'✓' if self.passed else '✗'}"


class QuizAttempt(models.Model):
    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        related_name="quiz_attempts",
        verbose_name="ثبت‌نام",
    )
    question = models.ForeignKey(
        QuizQuestion,
        on_delete=models.CASCADE,
        related_name="attempts",
        verbose_name="سوال",
    )
    answer = models.JSONField(default=dict, blank=True, verbose_name="پاسخ دانشجو")
    correct = models.BooleanField(default=False, verbose_name="درست")
    attempt_no = models.PositiveSmallIntegerField(default=1, verbose_name="تلاش چندم")
    duration_sec = models.PositiveIntegerField(default=0, verbose_name="مدت (ثانیه)")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان")

    class Meta:
        verbose_name = "تلاش کوییز"
        verbose_name_plural = "تلاش‌های کوییز"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["enrollment", "question"])]

    def __str__(self):
        return f"{self.enrollment.student.name} · {'✓' if self.correct else '✗'}"


class TwinSkill(models.Model):
    """تسلط یک دانشجو (در یک دوره) در یک مفهوم — قلب همزاد."""

    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        related_name="twin_skills",
        verbose_name="ثبت‌نام",
    )
    concept = models.ForeignKey(
        Concept,
        on_delete=models.CASCADE,
        related_name="twin_skills",
        verbose_name="مفهوم",
    )
    mastery = models.FloatField(
        default=0.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
        verbose_name="تسلط (۰ تا ۱)",
    )
    attempts_count = models.PositiveIntegerField(
        default=0, verbose_name="تعداد تلاش‌ها"
    )
    last_practiced = models.DateTimeField(
        null=True, blank=True, verbose_name="آخرین تمرین"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "مهارت همزاد"
        verbose_name_plural = "مهارت‌های همزاد"
        unique_together = [("enrollment", "concept")]
        ordering = ["enrollment", "concept__order"]

    def __str__(self):
        return (
            f"{self.enrollment.student.name} · {self.concept.name} · {self.mastery:.2f}"
        )


class GameProfile(models.Model):
    """وضعیت گیمیفیکیشن یک ثبت‌نام: XP کل و streak (سطح از XP محاسبه می‌شه)."""

    enrollment = models.OneToOneField(
        Enrollment,
        on_delete=models.CASCADE,
        related_name="game_profile",
        verbose_name="ثبت‌نام",
    )
    xp_total = models.IntegerField(default=0, verbose_name="XP کل")
    streak_days = models.PositiveSmallIntegerField(
        default=0, verbose_name="streak فعلی"
    )
    best_streak = models.PositiveSmallIntegerField(
        default=0, verbose_name="بهترین streak"
    )
    last_active_date = models.DateField(
        null=True, blank=True, verbose_name="آخرین روز فعالیت"
    )

    class Meta:
        verbose_name = "پروفایل بازی"
        verbose_name_plural = "پروفایل‌های بازی"

    def __str__(self):
        return f"{self.enrollment.student.name} · {self.xp_total} XP"


class XPEvent(models.Model):
    REASON_CHOICES = [
        ("challenge", "حل مأموریت"),
        ("quiz", "پاسخ درست کوییز"),
        ("quiz_bonus", "جایزه تکمیل کوییز"),
        ("hint", "کسر بابت راهنما"),
        ("badge", "نشان"),
        ("manual", "دستی (ادمین)"),
    ]

    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        related_name="xp_events",
        verbose_name="ثبت‌نام",
    )
    amount = models.IntegerField(verbose_name="مقدار XP")
    reason = models.CharField(
        max_length=12, choices=REASON_CHOICES, verbose_name="دلیل"
    )
    challenge = models.ForeignKey(
        Challenge,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name="مأموریت",
    )
    question = models.ForeignKey(
        QuizQuestion,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name="سوال",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان")

    class Meta:
        verbose_name = "رویداد XP"
        verbose_name_plural = "رویدادهای XP"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.enrollment.student.name} {self.amount:+d} ({self.get_reason_display()})"


class Badge(models.Model):
    # ─── قاعده‌ی گرفتن نشان (از ادمین انتخاب می‌شود) ───
    RULE_CHALLENGES = "challenges_solved"
    RULE_NO_HINT = "challenges_no_hint"
    RULE_QUIZ_CORRECT = "quiz_correct"
    RULE_QUIZ_COMPLETED = "quiz_completed"
    RULE_STREAK = "streak"
    RULE_TOTAL_XP = "total_xp"
    RULE_LEVEL = "level"
    RULE_MASTERY = "mastery"
    RULE_FAST = "fast_solves"
    RULE_FIRST_TRY = "first_try"
    RULE_HARD = "hard_solved"
    RULE_PERSIST = "persistence"
    RULE_CONCEPTS = "concepts_mastered"
    RULE_CHOICES = [
        (RULE_CHALLENGES, "تعداد مأموریت‌های حل‌شده (مختلف)"),
        (RULE_NO_HINT, "تعداد مأموریت‌های حل‌شده بدون راهنما (مختلف)"),
        (RULE_QUIZ_CORRECT, "تعداد سوال‌های کوییزِ درست‌جواب‌داده‌شده (مختلف)"),
        (RULE_QUIZ_COMPLETED, "تعداد دفعاتی که یک کوییز را کامل درست زده"),
        (RULE_STREAK, "تعداد روزهای پیاپی تمرین (بهترین streak)"),
        (RULE_TOTAL_XP, "مجموع XP (سراسری)"),
        (RULE_LEVEL, "رسیدن به سطح (سراسری)"),
        (RULE_MASTERY, "درصد تسلط روی یک مفهوم"),
        (RULE_FAST, "تعداد پاسخ‌های سریع (امتیاز سرعت «عالی»)"),
        (RULE_FIRST_TRY, "تعداد مأموریت‌های حل‌شده در اولین تلاش"),
        (RULE_HARD, "تعداد مأموریت‌های «سخت» حل‌شده"),
        (RULE_PERSIST, "تعداد مأموریت‌هایی که بعد از ۳ تلاش یا بیشتر حل شده"),
        (RULE_CONCEPTS, "تعداد مفهوم‌های مسلط‌شده (تسلط ۷۰٪ به بالا)"),
    ]

    code = models.SlugField(
        max_length=50,
        unique=True,
        blank=True,
        verbose_name="کد",
        help_text="اختیاری؛ اگر خالی بماند خودکار ساخته می‌شود. فقط یک شناسه است و روی شرط اثری ندارد.",
    )
    title = models.CharField(max_length=100, verbose_name="عنوان")
    description = models.CharField(max_length=200, blank=True, verbose_name="توضیح")
    icon = models.CharField(max_length=8, default="🏅", verbose_name="آیکن (ایموجی)")
    order = models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب")
    is_active = models.BooleanField(default=True, verbose_name="فعال")

    rule = models.CharField(
        max_length=20,
        choices=RULE_CHOICES,
        default=RULE_CHALLENGES,
        verbose_name="شرط دریافت",
    )
    threshold = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name="مقدار",
        help_text="عددی که باید به آن برسد (تعداد، روز، XP، سطح یا درصد تسلط).",
    )
    bootcamp = models.ForeignKey(
        "Bootcamp",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="badges",
        verbose_name="فقط برای دوره",
        help_text="خالی = برای همه‌ی دوره‌های بازی‌وار. شمارش‌ها (مأموریت، کوییز، streak) در هر حال برای همان دوره است.",
    )
    qtype = models.CharField(
        max_length=20,
        choices=QUIZ_TYPE_CHOICES,
        blank=True,
        verbose_name="نوع سوال (اختیاری)",
        help_text="فقط برای شرط «سوال‌های کوییز»؛ مثلاً فقط باگ‌یاب. خالی = همه‌ی نوع‌ها.",
    )
    concept = models.ForeignKey(
        "Concept",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="badges",
        verbose_name="مفهوم",
        help_text="فقط برای شرط «درصد تسلط روی یک مفهوم».",
    )

    class Meta:
        verbose_name = "نشان"
        verbose_name_plural = "نشان‌ها"
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.icon} {self.title}"

    def clean(self):
        super().clean()
        errors = {}
        if self.rule == self.RULE_MASTERY:
            if not self.concept_id:
                errors["concept"] = "برای شرط تسلط، مفهوم را انتخاب کن."
            if (self.threshold or 0) > 100:
                errors["threshold"] = "درصد تسلط حداکثر ۱۰۰ است."
        if (
            self.rule == self.RULE_MASTERY
            and self.concept_id
            and self.bootcamp_id
            and self.concept.bootcamp_id != self.bootcamp_id
        ):
            errors["concept"] = "این مفهوم مال دوره‌ی دیگری است."
        if self.qtype and self.rule != self.RULE_QUIZ_CORRECT:
            errors["qtype"] = "نوع سوال فقط برای شرط «سوال‌های کوییز» معنی دارد."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.code:
            import secrets

            self.code = f"badge-{secrets.token_hex(4)}"
        super().save(*args, **kwargs)

    def rule_summary(self):
        """شرط نشان به زبان ساده (برای ادمین)."""
        n = self.threshold
        if self.rule == self.RULE_CHALLENGES:
            text = f"حل {n} مأموریت"
        elif self.rule == self.RULE_NO_HINT:
            text = f"حل {n} مأموریت بدون راهنما"
        elif self.rule == self.RULE_QUIZ_CORRECT:
            kind = f" از نوع «{self.get_qtype_display()}»" if self.qtype else ""
            text = f"پاسخ درست به {n} سوال کوییز{kind}"
        elif self.rule == self.RULE_QUIZ_COMPLETED:
            text = f"کامل درست‌زدن یک کوییز، {n} بار"
        elif self.rule == self.RULE_STREAK:
            text = f"{n} روز پیاپی تمرین"
        elif self.rule == self.RULE_TOTAL_XP:
            text = f"رسیدن به {n} XP"
        elif self.rule == self.RULE_LEVEL:
            text = f"رسیدن به سطح {n}"
        elif self.rule == self.RULE_MASTERY:
            name = self.concept.name if self.concept_id else "؟ (مفهوم انتخاب نشده)"
            text = f"تسلط {n}٪ روی مفهوم «{name}»"
        elif self.rule == self.RULE_FAST:
            text = f"{n} پاسخ درست و سریع (سرعت «عالی»)"
        elif self.rule == self.RULE_FIRST_TRY:
            text = f"حل {n} مأموریت در اولین تلاش"
        elif self.rule == self.RULE_HARD:
            text = f"حل {n} مأموریت سخت"
        elif self.rule == self.RULE_PERSIST:
            text = f"حل {n} مأموریت بعد از ۳ تلاش یا بیشتر (پشتکار)"
        elif self.rule == self.RULE_CONCEPTS:
            text = f"تسلط ۷۰٪ یا بیشتر روی {n} مفهوم"
        else:
            text = self.rule
        if self.bootcamp_id:
            text += f" — فقط دوره‌ی «{self.bootcamp.title}»"
        return text


class EnrollmentBadge(models.Model):
    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        related_name="earned_badges",
        verbose_name="ثبت‌نام",
    )
    badge = models.ForeignKey(
        Badge, on_delete=models.CASCADE, related_name="earned_by", verbose_name="نشان"
    )
    earned_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان کسب")

    class Meta:
        verbose_name = "نشان کسب‌شده"
        verbose_name_plural = "نشان‌های کسب‌شده"
        unique_together = [("enrollment", "badge")]
        ordering = ["-earned_at"]

    def __str__(self):
        return f"{self.enrollment.student.name} · {self.badge.title}"


# ═══════════════════════════════════════════════════════════════
#  انجمن‌ها (همکاری با انجمن‌های دانشجویی سراسر کشور)
# ═══════════════════════════════════════════════════════════════


class Association(models.Model):
    """یک انجمن همکار؛ ادمین می‌سازد و کد تخفیف اختصاصی (دوره و/یا وبینار) به آن اختصاص می‌دهد."""

    RESERVED_SLUGS = {"login", "logout", "panel", "join"}

    name = models.CharField(max_length=150, unique=True, verbose_name="نام انجمن")
    slug = models.SlugField(
        max_length=80,
        unique=True,
        null=True,
        blank=True,
        allow_unicode=True,
        verbose_name="نشانی صفحه (slug)",
        help_text="خودکار از نام ساخته می‌شود؛ در صورت نیاز می‌توانید تغییر دهید.",
    )
    organization = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="دانشگاه / سازمان",
        help_text="مثلاً: دانشگاه خوارزمی",
    )
    city = models.CharField(max_length=100, blank=True, verbose_name="شهر")
    contact_name = models.CharField(
        max_length=100, blank=True, verbose_name="نام نماینده"
    )
    contact_phone = models.CharField(
        max_length=11,
        unique=True,
        null=True,
        blank=True,
        validators=[
            RegexValidator(
                regex=r"^09\d{9}$",
                message="شماره تلفن صحیح نیست، حتما با اعداد انگلیسی وارد کنید.",
            )
        ],
        verbose_name="موبایل نماینده",
        help_text="شماره‌ی نماینده؛ برای ورود به پنل انجمن.",
    )
    contact_email = models.EmailField(blank=True, verbose_name="ایمیل نماینده")
    description = models.TextField(
        blank=True,
        verbose_name="معرفی کوتاه انجمن",
        help_text="در فهرست عمومی انجمن‌ها نمایش داده می‌شود (فقط ادمین ویرایش می‌کند).",
    )
    logo = models.ImageField(
        upload_to="association_logos/",
        blank=True,
        null=True,
        verbose_name="لوگو",
    )
    telegram_url = models.URLField(blank=True, verbose_name="لینک تلگرام")
    bale_url = models.URLField(blank=True, verbose_name="لینک بله")
    instagram_url = models.URLField(blank=True, verbose_name="لینک اینستاگرام")
    website_url = models.URLField(blank=True, verbose_name="وب‌سایت")
    is_active = models.BooleanField(
        default=True,
        verbose_name="فعال",
        help_text="انجمن غیرفعال به پنل خودش دسترسی ندارد.",
    )
    note = models.TextField(
        blank=True,
        verbose_name="یادداشت داخلی",
        help_text="فقط برای تیم؛ به انجمن نمایش داده نمی‌شود.",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")

    class Meta:
        verbose_name = "انجمن"
        verbose_name_plural = "انجمن‌ها"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @classmethod
    def generate_slug(cls, name, exclude_pk=None):
        """اسلاگ یکتا از نام (فارسی هم پشتیبانی می‌شود)؛ در صورت تکرار پسوند -2، -3 ..."""
        base = slugify(name or "", allow_unicode=True)[:70].strip("-") or "association"
        if base in cls.RESERVED_SLUGS:
            base = f"{base}-assoc"
        qs = cls.objects.all()
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        slug, n = base, 2
        while qs.filter(slug=slug).exists():
            slug = f"{base}-{n}"
            n += 1
        return slug

    def clean(self):
        super().clean()
        if self.slug and self.slug in self.RESERVED_SLUGS:
            raise ValidationError(
                {"slug": "این نشانی رزرو شده است؛ نشانی دیگری انتخاب کنید."}
            )

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self.generate_slug(self.name, exclude_pk=self.pk)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        if self.slug:
            return reverse("core:association_detail", args=[self.slug])
        return reverse("core:association_list")

    def code_for(self, scope):
        """کد تخفیف اختصاصی این انجمن برای «دوره» یا «وبینار» (یا None)."""
        return self.discount_codes.filter(scope=scope).first()

    @property
    def course_code(self):
        return self.code_for(DiscountCode.SCOPE_COURSE)

    @property
    def webinar_code(self):
        return self.code_for(DiscountCode.SCOPE_WEBINAR)

    @property
    def total_uses(self):
        """مجموع دفعاتی که از کدهای این انجمن استفاده شده."""
        return DiscountRedemption.objects.filter(code__association=self).count()


# ═══════════════════════════════════════════════════════════════
#  کد تخفیف ثبت‌نام
# ═══════════════════════════════════════════════════════════════


class DiscountCode(models.Model):
    KIND_PERCENT = "percent"
    KIND_FIXED = "fixed"
    KIND_CHOICES = [
        (KIND_PERCENT, "درصد"),
        (KIND_FIXED, "مبلغ ثابت (تومان)"),
    ]

    SCOPE_COURSE = "course"
    SCOPE_WEBINAR = "webinar"
    SCOPE_CHOICES = [(SCOPE_COURSE, "دوره"), (SCOPE_WEBINAR, "وبینار")]

    scope = models.CharField(
        max_length=10,
        choices=SCOPE_CHOICES,
        default=SCOPE_COURSE,
        db_index=True,
        verbose_name="مخصوص",
        help_text="کد فقط برای همین بخش کار می‌کند (کد دوره برای وبینار قابل استفاده نیست و برعکس).",
    )
    code = models.CharField(
        max_length=40,
        unique=True,
        verbose_name="کد تخفیف",
        help_text="حروف انگلیسی و عدد؛ بزرگ و کوچک بودن فرقی ندارد. مثلاً: NOWRUZ1405",
    )
    kind = models.CharField(
        max_length=8,
        choices=KIND_CHOICES,
        default=KIND_PERCENT,
        verbose_name="نوع تخفیف",
    )
    value = models.PositiveIntegerField(
        verbose_name="مقدار",
        help_text="برای «درصد» عدد ۱ تا ۱۰۰؛ برای «مبلغ ثابت» تومان.",
    )
    max_uses = models.PositiveIntegerField(
        default=10,
        validators=[MinValueValidator(1)],
        verbose_name="حداکثر تعداد استفاده‌کننده",
        help_text="کلاً چند نفر می‌توانند از این کد استفاده کنند. هر نفر فقط یک بار.",
    )
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="تاریخ انقضا",
        help_text="اختیاری. خالی یعنی بدون انقضا.",
    )
    association = models.ForeignKey(
        "Association",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="discount_codes",
        verbose_name="انجمن",
        help_text="اگر این کد اختصاصی یک انجمن است انتخاب کنید؛ در پنل همان انجمن نمایش داده می‌شود. "
        "هر انجمن حداکثر یک کد دوره و یک کد وبینار دارد.",
    )
    allowed_bootcamps = models.ManyToManyField(
        "Bootcamp",
        blank=True,
        related_name="restricted_discount_codes",
        verbose_name="فقط برای این دوره‌ها",
        help_text="خالی = همه‌ی دوره‌ها. فقط برای «کد دوره» معنی دارد.",
    )
    allowed_webinars = models.ManyToManyField(
        "Webinar",
        blank=True,
        related_name="restricted_discount_codes",
        verbose_name="فقط برای این وبینارها / رویدادها",
        help_text="خالی = همه‌ی وبینارها. فقط برای «کد وبینار» معنی دارد.",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="ساخته شد")

    class Meta:
        verbose_name = "کد تخفیف"
        verbose_name_plural = "کدهای تخفیف"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["association", "scope"],
                condition=models.Q(association__isnull=False),
                name="uniq_association_scope_code",
                violation_error_message="این انجمن برای این بخش (دوره/وبینار) از قبل کد تخفیف دارد.",
            ),
        ]

    def __str__(self):
        return self.code

    @staticmethod
    def normalize(raw):
        """حروف بزرگ، بدون فاصله، ارقام فارسی/عربی → انگلیسی."""
        table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
        return (raw or "").translate(table).strip().replace(" ", "").upper()

    def clean(self):
        super().clean()
        self.code = self.normalize(self.code)
        if self.kind == self.KIND_PERCENT and not (1 <= (self.value or 0) <= 100):
            raise ValidationError(
                {"value": "برای تخفیف درصدی، مقدار باید بین ۱ تا ۱۰۰ باشد."}
            )
        if self.kind == self.KIND_FIXED and (self.value or 0) < 1:
            raise ValidationError({"value": "مبلغ تخفیف باید حداقل ۱ تومان باشد."})

    def save(self, *args, **kwargs):
        self.code = self.normalize(self.code)
        super().save(*args, **kwargs)

    @property
    def used_count(self):
        # اگر کوئری با annotate(redemptions_total=Count("redemptions")) ساخته شده باشد کوئری اضافه نمی‌زند.
        annotated = getattr(self, "redemptions_total", None)
        if annotated is not None:
            return annotated
        return self.redemptions.count()

    def restriction_titles(self):
        """عنوان دوره‌ها/وبینارهایی که کد به آن‌ها محدود شده (لیست خالی = بدون محدودیت)."""
        if self.scope == self.SCOPE_WEBINAR:
            return [w.title for w in self.allowed_webinars.all()]
        return [b.title for b in self.allowed_bootcamps.all()]

    def discount_for(self, total):
        """مبلغ تخفیف برای یک مبلغ کل؛ هیچ‌وقت بیشتر از کل نیست."""
        total = max(0, int(total))
        if self.kind == self.KIND_PERCENT:
            amount = total * self.value // 100
        else:
            amount = self.value
        return min(total, amount)


class DiscountRedemption(models.Model):
    """هر ردیف = یک نفر که از یک کد تخفیف استفاده کرده (برای یک ثبت‌نام)."""

    code = models.ForeignKey(
        DiscountCode,
        on_delete=models.PROTECT,
        related_name="redemptions",
        verbose_name="کد تخفیف",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="discount_redemptions",
        verbose_name="دانشجو",
    )
    enrollment = models.OneToOneField(
        Enrollment,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="discount_redemption",
        verbose_name="ثبت‌نام دوره",
    )
    webinar_registration = models.OneToOneField(
        "WebinarRegistration",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="discount_redemption",
        verbose_name="ثبت‌نام وبینار",
    )
    original_amount = models.PositiveIntegerField(verbose_name="مبلغ قبل از تخفیف")
    discount_amount = models.PositiveIntegerField(verbose_name="مبلغ تخفیف")
    final_amount = models.PositiveIntegerField(verbose_name="مبلغ نهایی")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان استفاده")

    class Meta:
        verbose_name = "استفاده از کد تخفیف"
        verbose_name_plural = "استفاده‌های کد تخفیف"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["code", "student"], name="uniq_discount_per_student"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        enrollment__isnull=False, webinar_registration__isnull=True
                    )
                    | models.Q(
                        enrollment__isnull=True, webinar_registration__isnull=False
                    )
                ),
                name="discount_redemption_one_target",
            ),
        ]

    def __str__(self):
        return f"{self.code.code} · {self.student.name}"


class _ScopedManager(models.Manager):
    def __init__(self, scope):
        super().__init__()
        self._scope = scope

    def get_queryset(self):
        return super().get_queryset().filter(scope=self._scope)

    def deconstruct(self):  # مایگریشن manager را ذخیره نکند
        raise ValueError("unserializable")


class CourseDiscountCode(DiscountCode):
    """نمای ادمین: فقط کدهای تخفیف «دوره‌ها»."""

    objects = _ScopedManager(DiscountCode.SCOPE_COURSE)

    def save(self, *a, **kw):
        self.scope = DiscountCode.SCOPE_COURSE
        super().save(*a, **kw)

    class Meta:
        proxy = True
        verbose_name = "کد تخفیف دوره"
        verbose_name_plural = "کدهای تخفیف دوره‌ها"


class WebinarDiscountCode(DiscountCode):
    """نمای ادمین: فقط کدهای تخفیف «وبینارها»."""

    objects = _ScopedManager(DiscountCode.SCOPE_WEBINAR)

    def save(self, *a, **kw):
        self.scope = DiscountCode.SCOPE_WEBINAR
        super().save(*a, **kw)

    class Meta:
        proxy = True
        verbose_name = "کد تخفیف وبینار"
        verbose_name_plural = "کدهای تخفیف وبینارها"


class CourseDiscountRedemption(DiscountRedemption):
    class Meta:
        proxy = True
        verbose_name = "استفاده از کد تخفیف دوره"
        verbose_name_plural = "استفاده‌های کد تخفیف دوره‌ها"


class WebinarDiscountRedemption(DiscountRedemption):
    class Meta:
        proxy = True
        verbose_name = "استفاده از کد تخفیف وبینار"
        verbose_name_plural = "استفاده‌های کد تخفیف وبینارها"


# ═══════════════════════════════════════════════════════
#  وبینار
# ═══════════════════════════════════════════════════════
WEEKDAYS_FA = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]
# حروف بزرگ و اعداد؛ بدون حروف/اعداد شبیه هم (O/0 و I/1) تا روی کاغذ اشتباه خوانده نشود
RESERVATION_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RESERVATION_LENGTH = 8


def generate_reservation_code():
    for _ in range(50):
        code = "".join(
            secrets.choice(RESERVATION_ALPHABET) for _ in range(RESERVATION_LENGTH)
        )
        if not WebinarRegistration.objects.filter(reservation_code=code).exists():
            return code
    raise RuntimeError("تولید کد رزرو یکتا ممکن نشد.")


_NESHAN_HOSTS = ("nshn.ir", "neshan.org")


def _check_neshan_url(value):
    """فقط لینک https از دامنه‌های نشان پذیرفته می‌شود (جلوگیری از لینک/iframe دلخواه)."""
    value = (value or "").strip()
    if not value:
        return ""
    from urllib.parse import urlparse

    p = urlparse(value)
    host = (p.hostname or "").lower()
    ok_host = any(host == h or host.endswith("." + h) for h in _NESHAN_HOSTS)
    if p.scheme != "https" or not ok_host:
        return "فقط لینک https از نشان (nshn.ir یا neshan.org) پذیرفته می‌شود."
    return ""


_SPEAKER_HONORIFICS = ("دکتر", "مهندس", "استاد", "پروفسور", "خانم", "آقای", "دکتری")


def speaker_initial(name):
    """حرف اول نام (بدون عنوان‌هایی مثل «دکتر»/«مهندس») برای آواتار جایگزین عکس."""
    words = [w for w in (name or "").split() if w not in _SPEAKER_HONORIFICS]
    for w in words or (name or "").split():
        return w[0]
    return "؟"


class Webinar(models.Model):
    KIND_IN_PERSON = "in_person"
    KIND_ONLINE = "online"
    KIND_HYBRID = "hybrid"

    KIND_CHOICES = [
        (KIND_IN_PERSON, "حضوری"),
        (KIND_ONLINE, "آنلاین"),
        (KIND_HYBRID, "ترکیبی (حضوری + آنلاین)"),
    ]
    PLATFORM_CHOICES = [("aparat", "آپارات"), ("other", "سایر")]

    EVENT_WEBINAR = "webinar"
    EVENT_WORKSHOP = "workshop"
    EVENT_GAMIFICATION_WORKSHOP = "gamification_workshop"
    EVENT_STARTUP_WEEKEND = "startup_weekend"
    EVENT_OTHER = "other"
    EVENT_TYPE_CHOICES = [
        (EVENT_WEBINAR, "وبینار"),
        (EVENT_WORKSHOP, "کارگاه"),
        (EVENT_GAMIFICATION_WORKSHOP, "کارگاه آشنایی با گیمیفیکیشن"),
        (EVENT_STARTUP_WEEKEND, "استارتاپ‌ویکند"),
        (EVENT_OTHER, "رویداد"),
    ]

    title = models.CharField(max_length=150, verbose_name="عنوان وبینار")
    slug = models.SlugField(
        max_length=160,
        unique=True,
        verbose_name="آدرس صفحه (Slug)",
        help_text="فقط حروف انگلیسی، عدد و خط تیره. مثال: ai-future",
    )
    summary = models.TextField(
        max_length=400,
        verbose_name="توضیح کوتاه",
        help_text="برای کارت وبینار در صفحه‌ی لیست.",
    )
    description = models.TextField(verbose_name="توضیح کامل")
    cover_image = models.ImageField(
        upload_to="webinars/covers/", blank=True, null=True, verbose_name="تصویر کاور"
    )

    kind = models.CharField(
        max_length=10,
        choices=KIND_CHOICES,
        default=KIND_ONLINE,
        verbose_name="نوع برگزاری",
    )
    event_type = models.CharField(
        max_length=24,
        choices=EVENT_TYPE_CHOICES,
        default=EVENT_WEBINAR,
        verbose_name="نوع رویداد",
    )

    # ── فیلدهای قدیمیِ «یک استاد» ──
    # منسوخ‌اند: اساتید حالا در مدل WebinarSpeaker نگهداری می‌شوند (چند استاد برای هر وبینار).
    # این فیلدها فقط برای سازگاری با رکوردها/کدهای قدیمی مانده‌اند و در ادمین نمایش داده نمی‌شوند.
    speaker_name = models.CharField(
        max_length=100, blank=True, default="", verbose_name="نام استاد (قدیمی)"
    )
    speaker_title = models.CharField(
        max_length=150, blank=True, verbose_name="شغل / سمت استاد (قدیمی)"
    )
    speaker_bio = models.TextField(blank=True, verbose_name="معرفی استاد (قدیمی)")
    speaker_photo = models.ImageField(
        upload_to="webinars/speakers/",
        blank=True,
        null=True,
        verbose_name="عکس استاد (قدیمی)",
    )

    starts_at = models.DateTimeField(verbose_name="زمان برگزاری")
    duration_minutes = models.PositiveSmallIntegerField(
        default=90, verbose_name="مدت (دقیقه)"
    )

    venue_name = models.CharField(
        max_length=150, blank=True, verbose_name="نام محل (حضوری)"
    )
    venue_address = models.TextField(blank=True, verbose_name="آدرس (حضوری)")
    neshan_link = models.URLField(
        max_length=300,
        blank=True,
        verbose_name="لینک نشان (برای دکمه و نقشه)",
        help_text="لینک اشتراک‌گذاری مکان از نشان؛ مثال: https://nshn.ir/xxxxxxxx — دکمه‌ی «مسیریابی با نشان» "
        "و نقشه‌ی صفحه دقیقاً از همین لینک ساخته می‌شود. اگر خالی باشد از مختصات (پایین) استفاده می‌شود.",
    )
    neshan_embed_url = models.URLField(
        max_length=500,
        blank=True,
        verbose_name="آدرس iframe نشان (اختیاری)",
        help_text="فقط اگر نقشه با «لینک نشان» بالا در صفحه نمایش داده نشد: از گزینه‌ی جاسازی (embed) نشان، "
        "مقدار src کد iframe را اینجا بگذارید.",
    )
    venue_lat = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
        verbose_name="عرض جغرافیایی (lat)",
        help_text="برای دکمه‌ی «مسیریابی با نشان». در نقشه‌ی نشان روی محل بزنید و مختصات را کپی کنید؛ "
        "عدد اول (عرض) برای ایران حدود ۲۵ تا ۴۰ است. مثال: 35.700000",
    )
    venue_lng = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
        verbose_name="طول جغرافیایی (lng)",
        help_text="عدد دوم مختصات؛ برای ایران حدود ۴۴ تا ۶۴. مثال: 51.400000",
    )
    platform = models.CharField(
        max_length=10,
        choices=PLATFORM_CHOICES,
        default="aparat",
        verbose_name="پلتفرم پخش (مجازی)",
    )
    live_url = models.URLField(
        blank=True,
        verbose_name="لینک پخش زنده (مجازی)",
        help_text="فقط به ثبت‌نام‌شدگان نشان داده می‌شود.",
    )
    recording_url = models.URLField(
        blank=True,
        verbose_name="لینک ضبط وبینار",
        help_text="اختیاری؛ بعد از برگزاری به ثبت‌نام‌شدگان نشان داده می‌شود.",
    )

    capacity = models.PositiveIntegerField(
        default=50, verbose_name="ظرفیت", help_text="تعداد شرکت‌کننده‌ی مجاز."
    )
    price = models.PositiveIntegerField(
        default=0, verbose_name="قیمت (تومان)", help_text="صفر یعنی رایگان."
    )

    certificate_template = models.ImageField(
        upload_to="webinar_certificate_templates/",
        blank=True,
        null=True,
        verbose_name="قالب مدرک وبینار",
        help_text="تصویر قالب (هم‌اندازه‌ی قالب مدرک دوره‌ها: ۱۴۰۳×۹۹۲). مدرک وبینار همیشه رایگان است؛ "
        "اگر قالب آپلود نشود، مدرکی برای این وبینار صادر نمی‌شود.",
    )

    associations = models.ManyToManyField(
        "Association",
        blank=True,
        related_name="webinars",
        verbose_name="انجمن‌های همکار",
    )

    is_active = models.BooleanField(default=True, verbose_name="نمایش داده شود")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")

    class Meta:
        verbose_name = "وبینار"
        verbose_name_plural = "وبینارها"
        ordering = ["-starts_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("core:webinar_detail", args=[self.slug])

    def clean(self):
        errors = {}

        if self.kind in (self.KIND_IN_PERSON, self.KIND_HYBRID):
            if not (self.venue_address or "").strip():
                errors["venue_address"] = (
                    "برای وبینار حضوری یا ترکیبی، آدرس محل برگزاری را وارد کنید."
                )

        if self.kind == self.KIND_HYBRID:
            if not (self.live_url or "").strip():
                errors["live_url"] = "برای وبینار ترکیبی، لینک پخش زنده الزامی است."

        for fname in ("neshan_link", "neshan_embed_url"):
            err = _check_neshan_url(getattr(self, fname))
            if err:
                errors[fname] = err

        if (self.venue_lat is None) != (self.venue_lng is None):
            errors["venue_lng" if self.venue_lat is not None else "venue_lat"] = (
                "عرض و طول جغرافیایی را با هم وارد کنید (یا هر دو را خالی بگذارید)."
            )

        if errors:
            raise ValidationError(errors)

    # ── قیمت و ظرفیت ──
    @property
    def is_free(self):
        return self.price == 0

    @property
    def is_online(self):
        return self.kind in (self.KIND_ONLINE, self.KIND_HYBRID)

    @property
    def is_in_person(self):
        return self.kind in (self.KIND_IN_PERSON, self.KIND_HYBRID)

    @property
    def is_hybrid(self):
        return self.kind == self.KIND_HYBRID

    @property
    def has_certificate(self):
        return bool(self.certificate_template)

    @property
    def seats_taken(self):
        """صندلی‌های گرفته‌شده: تأییدشده + در انتظار پرداخت (تا ظرفیت دو نفر با هم نگیرند)."""
        annotated = getattr(self, "seats_taken_annotated", None)
        if annotated is not None:
            return annotated
        return self.registrations.exclude(status=WebinarRegistration.CANCELLED).count()

    @staticmethod
    def with_seats(queryset):
        """صندلی‌های گرفته‌شده را در همان کوئری اصلی می‌شمارد (فقط برای صفحه‌های نمایشی)."""
        return queryset.annotate(
            seats_taken_annotated=models.Count(
                "registrations",
                filter=~models.Q(registrations__status=WebinarRegistration.CANCELLED),
                distinct=True,
            )
        )

    @property
    def seats_left(self):
        return max(0, self.capacity - self.seats_taken)

    @property
    def is_full(self):
        return self.seats_left <= 0

    # ── زمان ──
    @property
    def ends_at(self):
        return self.starts_at + datetime.timedelta(minutes=self.duration_minutes)

    @property
    def duration_text(self):
        """زیر یک روز: «90 دقیقه» (مثل قبل)؛ رویداد چندروزه: «2 روز و 3 ساعت»."""
        minutes = self.duration_minutes
        if minutes < 1440:
            return f"{minutes} دقیقه"
        days, rest = divmod(minutes, 1440)
        hours, mins = divmod(rest, 60)
        parts = [f"{days} روز"]
        if hours:
            parts.append(f"{hours} ساعت")
        if mins:
            parts.append(f"{mins} دقیقه")
        return " و ".join(parts)

    @property
    def is_multi_day(self):
        """آیا تاریخ پایان (به وقت محلی) با تاریخ شروع فرق دارد؟ (استارتاپ‌ویکند و ...)"""
        return timezone.localtime(self.ends_at).date() != self.local_start.date()

    @property
    def date_range_text(self):
        """چهارشنبه 1405/12/12 تا جمعه 1405/12/14 (برای رویداد چندروزه)."""
        import jdatetime

        end = timezone.localtime(self.ends_at).date()
        j_end = jdatetime.date.fromgregorian(date=end)
        return (
            f"{self.weekday_fa} {self.jalali_date} تا "
            f"{WEEKDAYS_FA[j_end.weekday()]} {j_end.strftime('%Y/%m/%d')}"
        )

    # ── اساتید ──
    def get_speakers(self):
        """لیست اساتید به ترتیب نمایش (با prefetch_related('speakers') کوئری اضافه نمی‌زند).

        رکوردهای قدیمی که فقط فیلد speaker_name دارند هم به‌شکل یک استاد برگردانده می‌شوند.
        """
        if self.pk:
            speakers = list(self.speakers.all())
            if speakers:
                return speakers
        name = (self.speaker_name or "").strip()
        if not name:
            return []
        return [
            SimpleNamespace(
                name=name,
                title=(self.speaker_title or "").strip(),
                bio=(self.speaker_bio or "").strip(),
                photo=self.speaker_photo,
                initial=speaker_initial(name),
            )
        ]

    @property
    def speakers_text(self):
        """نام اساتید با «،» جدا شده: «دکتر احمدی، مهندس کریمی»"""
        return "، ".join(sp.name for sp in self.get_speakers())

    @property
    def speakers_line(self):
        """برای فاکتور: «دکتر احمدی — مدیر فنی؛ مهندس کریمی»"""
        return "؛ ".join(
            f"{sp.name} — {sp.title}" if sp.title else sp.name
            for sp in self.get_speakers()
        )

    # ── نقشه (نشان) ──
    @property
    def has_map_point(self):
        return self.venue_lat is not None and self.venue_lng is not None

    @property
    def neshan_url(self):
        """لینک نقطه‌ی محل روی نشان (وب و اندروید؛ اگر اپ نصب باشد در اپ باز می‌شود)."""
        if (self.neshan_link or "").strip():
            return self.neshan_link.strip()
        if not self.has_map_point:
            return ""
        return f"https://nshn.ir/?lat={self.venue_lat}&lng={self.venue_lng}"

    @property
    def osm_embed_url(self):
        """آدرس iframe نقشه (OpenStreetMap، بدون کلید API) با پین روی مختصات."""
        if not self.has_map_point:
            return ""
        lat, lng = float(self.venue_lat), float(self.venue_lng)
        bbox = f"{lng - 0.006:.6f},{lat - 0.0035:.6f},{lng + 0.006:.6f},{lat + 0.0035:.6f}"
        return (
            "https://www.openstreetmap.org/export/embed.html"
            f"?bbox={bbox}&layer=mapnik&marker={lat:.6f},{lng:.6f}"
        )

    @property
    def map_embed_url(self):
        """src نقشه‌ی iframe: آدرس iframe نشان ← لینک نشان ← (اگر هیچ‌کدام نبود) نقشه‌ی OSM از روی مختصات."""
        return (
            (self.neshan_embed_url or "").strip()
            or (self.neshan_link or "").strip()
            or self.osm_embed_url
        )

    @property
    def neshan_ios_url(self):
        """دیپ‌لینک iOS نشان (فقط وقتی از مختصات استفاده می‌شود؛ با لینک دستی همان لینک باز می‌شود)."""
        if (self.neshan_link or "").strip() or not self.has_map_point:
            return ""
        return f"neshan://?ll={self.venue_lat},{self.venue_lng}"

    # ── تقویم ──
    @property
    def google_calendar_url(self):
        """لینک «افزودن به Google Calendar» با زمان شروع و پایان."""
        fmt = "%Y%m%dT%H%M%SZ"
        utc = datetime.timezone.utc
        start = self.starts_at.astimezone(utc).strftime(fmt)
        end = self.ends_at.astimezone(utc).strftime(fmt)
        params = {
            "action": "TEMPLATE",
            "text": self.title,
            "dates": f"{start}/{end}",
            "details": self.summary,
            "location": self.place_text,
        }
        return "https://calendar.google.com/calendar/render?" + urlencode(params)

    def partner_associations(self):
        """انجمن‌های فعالِ همکار (با prefetch_related('associations') بدون کوئری اضافه)."""
        return [a for a in self.associations.all() if a.is_active]

    @property
    def is_started(self):
        return self.starts_at <= timezone.now()

    @property
    def is_past(self):
        return self.ends_at <= timezone.now()

    @property
    def registration_open(self):
        return self.is_active and not self.is_started and not self.is_full

    @property
    def local_start(self):
        return timezone.localtime(self.starts_at)

    @property
    def jalali_date(self):
        """۱۴۰۵/۱۲/۱۲ با ارقام لاتین: 1405/12/12"""
        import jdatetime

        return jdatetime.date.fromgregorian(date=self.local_start.date()).strftime(
            "%Y/%m/%d"
        )

    @property
    def weekday_fa(self):
        import jdatetime

        return WEEKDAYS_FA[
            jdatetime.date.fromgregorian(date=self.local_start.date()).weekday()
        ]

    @property
    def time_text(self):
        return self.local_start.strftime("%H:%M")

    @property
    def when_text(self):
        """شنبه 1405/12/12 — ساعت 18:30"""
        return f"{self.weekday_fa} {self.jalali_date} — ساعت {self.time_text}"

    @property
    def place_text(self):
        name = (self.venue_name or "").strip()
        addr = (self.venue_address or "").strip()

        if self.is_hybrid:
            physical = f"{name}، {addr}" if name and addr else (name or addr)
            online = f"آنلاین — پخش زنده در {self.get_platform_display()}"
            return f"{physical} | {online}"

        if self.is_online:
            return f"مجازی — پخش زنده در {self.get_platform_display()}"

        return f"{name}، {addr}" if name and addr else (name or addr)


class WebinarSpeaker(models.Model):
    """استادِ یک وبینار؛ هر وبینار می‌تواند چند استاد داشته باشد."""

    webinar = models.ForeignKey(
        Webinar,
        on_delete=models.CASCADE,
        related_name="speakers",
        verbose_name="وبینار",
    )
    name = models.CharField(max_length=100, verbose_name="نام استاد")
    title = models.CharField(max_length=150, blank=True, verbose_name="شغل / سمت")
    bio = models.TextField(
        blank=True,
        verbose_name="معرفی",
        help_text="تحصیلات، سوابق و توضیحات دیگر.",
    )
    photo = models.ImageField(
        upload_to="webinars/speakers/", blank=True, null=True, verbose_name="عکس"
    )
    order = models.PositiveSmallIntegerField(
        default=0,
        verbose_name="ترتیب نمایش",
        help_text="عدد کوچک‌تر زودتر نمایش داده می‌شود.",
    )

    class Meta:
        verbose_name = "استاد وبینار"
        verbose_name_plural = "اساتید وبینار"
        ordering = ["order", "id"]

    def __str__(self):
        return self.name

    @property
    def initial(self):
        return speaker_initial(self.name)


class WebinarRegistration(models.Model):
    PENDING = "pending"  # در انتظار پرداخت/تأیید پرداخت
    CONFIRMED = "confirmed"  # تأییدشده؛ کد رزرو دارد
    CANCELLED = "cancelled"  # لغوشده؛ ظرفیت آزاد است
    STATUS_CHOICES = [
        (PENDING, "در انتظار پرداخت"),
        (CONFIRMED, "تأیید شده"),
        (CANCELLED, "لغو شده"),
    ]

    webinar = models.ForeignKey(
        Webinar,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name="وبینار",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="webinar_registrations",
        verbose_name="کاربر",
    )
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default=PENDING,
        verbose_name="وضعیت",
        db_index=True,
    )
    reservation_code = models.CharField(
        max_length=RESERVATION_LENGTH,
        unique=True,
        null=True,
        blank=True,
        verbose_name="کد رزرو",
    )
    amount_due = models.PositiveIntegerField(default=0, verbose_name="مبلغ (تومان)")
    tracking_code = models.CharField(
        max_length=50, blank=True, verbose_name="کد پیگیری پرداخت"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت‌نام")
    confirmed_at = models.DateTimeField(
        null=True, blank=True, verbose_name="تاریخ تأیید"
    )
    cancelled_at = models.DateTimeField(null=True, blank=True, verbose_name="تاریخ لغو")

    # مدرک (همیشه رایگان؛ بعد از برگزاری وبینار)
    certificate_name = models.CharField(
        max_length=100, blank=True, verbose_name="نام روی مدرک"
    )
    certificate_file = models.ImageField(
        upload_to="webinar_certificates/",
        blank=True,
        null=True,
        verbose_name="فایل مدرک",
    )
    certificate_tracking_code = models.CharField(
        max_length=7, blank=True, db_index=True, verbose_name="کد رهگیری مدرک"
    )
    certificate_issued_at = models.DateTimeField(
        null=True, blank=True, verbose_name="تاریخ صدور مدرک"
    )

    class Meta:
        verbose_name = "ثبت‌نام وبینار"
        verbose_name_plural = "ثبت‌نام‌های وبینار"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["webinar", "student"], name="unique_webinar_student"
            ),
        ]

    def __str__(self):
        return f"{self.student.name} — {self.webinar.title}"

    @property
    def is_confirmed(self):
        return self.status == self.CONFIRMED

    @property
    def is_pending(self):
        return self.status == self.PENDING

    @property
    def is_cancelled(self):
        return self.status == self.CANCELLED

    @property
    def can_cancel(self):
        return (
            self.status in (self.PENDING, self.CONFIRMED)
            and not self.webinar.is_started
        )

    @property
    def has_certificate(self):
        return bool(self.certificate_file and self.certificate_issued_at)

    @property
    def can_get_certificate(self):
        """مدرک: ثبت‌نام تأییدشده + وبینار برگزار شده + قالب آپلود شده."""
        return (
            self.is_confirmed and self.webinar.is_past and self.webinar.has_certificate
        )

    def confirm(self, save=True):
        """تأیید ثبت‌نام و صدور کد رزرو (اگر هنوز ندارد)."""
        if not self.reservation_code:
            self.reservation_code = generate_reservation_code()
        self.status = self.CONFIRMED
        self.confirmed_at = timezone.now()
        self.cancelled_at = None
        if save:
            self.save()

    def cancel(self, save=True):
        self.status = self.CANCELLED
        self.cancelled_at = timezone.now()
        self.reservation_code = None  # کد لغوشده دیگر معتبر نیست
        if save:
            self.save()
            # ظرفیت کد تخفیف هم آزاد می‌شود
            DiscountRedemption.objects.filter(webinar_registration=self).delete()


class AssociationPost(models.Model):
    """پوستر، اطلاعیه یا تبلیغ منتشرشده توسط یک انجمن همکار."""

    KIND_POSTER = "poster"
    KIND_ANNOUNCEMENT = "announcement"
    KIND_PROMO = "promo"
    KIND_CHOICES = [
        (KIND_POSTER, "پوستر"),
        (KIND_ANNOUNCEMENT, "اطلاعیه"),
        (KIND_PROMO, "معرفی و تبلیغ"),
    ]

    MODERATION_PENDING = "pending"
    MODERATION_APPROVED = "approved"
    MODERATION_REJECTED = "rejected"
    MODERATION_CHOICES = [
        (MODERATION_PENDING, "در انتظار تأیید"),
        (MODERATION_APPROVED, "تأیید شده"),
        (MODERATION_REJECTED, "رد شده"),
    ]

    association = models.ForeignKey(
        Association,
        on_delete=models.CASCADE,
        related_name="posts",
        verbose_name="انجمن",
    )
    kind = models.CharField(
        max_length=20,
        choices=KIND_CHOICES,
        default=KIND_POSTER,
        verbose_name="نوع محتوا",
    )
    title = models.CharField(max_length=200, verbose_name="عنوان")
    body = models.TextField(verbose_name="توضیحات")
    poster_image = models.ImageField(
        upload_to="association_posts/",
        blank=True,
        null=True,
        verbose_name="تصویر پوستر",
    )
    external_url = models.URLField(blank=True, verbose_name="لینک مرتبط")
    is_published = models.BooleanField(
        default=True,
        verbose_name="منتشر شده",
        help_text="نماینده می‌تواند پست تأییدشده را موقتاً مخفی کند. "
        "نمایش عمومی فقط با «تأیید شده» + «منتشر شده» است.",
    )
    status = models.CharField(
        max_length=20,
        choices=MODERATION_CHOICES,
        default=MODERATION_PENDING,
        verbose_name="وضعیت تأیید",
        help_text="هیچ پستی بدون تأیید مدیر سایت نمایش عمومی ندارد.",
    )
    rejection_reason = models.TextField(
        blank=True,
        verbose_name="دلیل رد",
        help_text="برای نماینده انجمن نمایش داده می‌شود.",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان بررسی")
    reviewed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_association_posts",
        verbose_name="بررسی‌شده توسط",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")

    class Meta:
        verbose_name = "پوستر / اطلاعیه انجمن"
        verbose_name_plural = "پوسترها و اطلاعیه‌های انجمن‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.association.name})"

    @classmethod
    def public(cls):
        """پست‌های قابل نمایش عمومی: فقط تأییدشده + منتشرشده + انجمن فعال."""
        return cls.objects.filter(
            status=cls.MODERATION_APPROVED,
            is_published=True,
            association__is_active=True,
        )

    @property
    def is_public(self):
        return (
            self.status == self.MODERATION_APPROVED
            and self.is_published
            and self.association.is_active
        )


class AssociationPostComment(models.Model):
    """نظر یک نماینده‌ی انجمن زیر پستِ منتشرشده‌ی انجمنی دیگر (گفت‌وگوی بین انجمن‌ها)."""

    post = models.ForeignKey(
        AssociationPost,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="پست",
    )
    author = models.ForeignKey(
        Association,
        on_delete=models.CASCADE,
        related_name="post_comments",
        verbose_name="انجمن نویسنده",
    )
    body = models.TextField(verbose_name="متن نظر")
    status = models.CharField(
        max_length=20,
        choices=AssociationPost.MODERATION_CHOICES,
        default=AssociationPost.MODERATION_APPROVED,
        verbose_name="وضعیت",
        help_text="نظرها فقط برای نمایندگان واردشده قابل مشاهده‌اند.",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")

    class Meta:
        verbose_name = "نظر زیر پست انجمن"
        verbose_name_plural = "نظرهای زیر پست‌های انجمن‌ها"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author.name} ← {self.post.title}"


class AssociationCollaborationRequest(models.Model):
    """درخواست همکاری ثبت‌شده توسط نماینده انجمن از پنل."""

    TOPIC_JOINT_COURSE = "joint_course"
    TOPIC_WORKSHOP_EVENT = "workshop_event"
    TOPIC_GAMIFICATION_WORKSHOP = "gamification_workshop"
    TOPIC_CONTENT_COOP = "content_coop"
    TOPIC_STARTUP_WEEKEND = "startup_weekend"
    TOPIC_PERK_REQUEST = "perk_request"
    TOPIC_CHOICES = [
        (TOPIC_JOINT_COURSE, "برگزاری دوره یا بوت‌کمپ مشترک"),
        (TOPIC_WORKSHOP_EVENT, "برگزاری کارگاه یا رویداد مشترک (وبینار)"),
        (TOPIC_GAMIFICATION_WORKSHOP, "کارگاه آشنایی با گیمیفیکیشن در آموزش"),
        (TOPIC_CONTENT_COOP, "همکاری در تولید محتوای آموزشی تعاملی"),
        (TOPIC_STARTUP_WEEKEND, "برگزاری استارتاپ‌ویکند یا رویداد مشترک"),
        (TOPIC_PERK_REQUEST, "درخواست تخفیف یا امتیاز ویژه برای اعضای انجمن"),
    ]

    STATUS_PENDING = "pending"
    STATUS_IN_REVIEW = "in_review"
    STATUS_APPROVED = "approved"
    STATUS_DECLINED = "declined"
    STATUS_CHOICES = [
        (STATUS_PENDING, "در انتظار بررسی"),
        (STATUS_IN_REVIEW, "در حال بررسی"),
        (STATUS_APPROVED, "تأیید شده"),
        (STATUS_DECLINED, "رد شده"),
    ]

    association = models.ForeignKey(
        Association,
        on_delete=models.CASCADE,
        related_name="collaboration_requests",
        verbose_name="انجمن",
    )
    topic = models.CharField(
        max_length=32,
        choices=TOPIC_CHOICES,
        default=TOPIC_WORKSHOP_EVENT,
        verbose_name="محور همکاری",
    )
    title = models.CharField(max_length=200, verbose_name="عنوان پیشنهاد")
    description = models.TextField(verbose_name="جزئیات و زمان‌بندی پیشنهادی")
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        verbose_name="وضعیت",
    )
    admin_reply = models.TextField(blank=True, verbose_name="پاسخ تیم پارس ایکس")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ارسال")

    class Meta:
        verbose_name = "درخواست همکاری انجمن"
        verbose_name_plural = "درخواست‌های همکاری انجمن‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} — {self.association.name}"


class AssociationJoinRequest(models.Model):
    """درخواست عضویت یک انجمن جدید (فرم عمومی)؛ فقط با تأیید ادمین «انجمن» ساخته می‌شود."""

    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_PENDING, "در انتظار بررسی"),
        (STATUS_APPROVED, "تأیید شد و انجمن ساخته شد"),
        (STATUS_REJECTED, "رد شد"),
    ]

    name = models.CharField(max_length=150, verbose_name="نام انجمن")
    organization = models.CharField(
        max_length=150, blank=True, verbose_name="دانشگاه / سازمان"
    )
    city = models.CharField(max_length=100, blank=True, verbose_name="شهر")
    contact_name = models.CharField(max_length=100, verbose_name="نام نماینده")
    contact_phone = models.CharField(
        max_length=11,
        validators=[
            RegexValidator(
                regex=r"^09\d{9}$",
                message="شماره تلفن صحیح نیست، حتما با اعداد انگلیسی وارد کنید.",
            )
        ],
        verbose_name="موبایل نماینده",
        help_text="با این شماره وارد پنل انجمن می‌شوید.",
    )
    contact_email = models.EmailField(blank=True, verbose_name="ایمیل نماینده")
    description = models.TextField(blank=True, verbose_name="معرفی کوتاه انجمن")
    telegram_url = models.URLField(
        blank=True, verbose_name="لینک تلگرام یا کانال انجمن"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        verbose_name="وضعیت",
    )
    admin_note = models.TextField(blank=True, verbose_name="یادداشت ادمین")
    association = models.ForeignKey(
        Association,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="join_requests",
        verbose_name="انجمن ساخته‌شده",
    )
    reviewed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_association_join_requests",
        verbose_name="بررسی‌شده توسط",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان بررسی")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ درخواست")

    class Meta:
        verbose_name = "درخواست عضویت انجمن"
        verbose_name_plural = "درخواست‌های عضویت انجمن‌ها"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.get_status_display()})"


class AssociationHubSettings(models.Model):
    """تنظیمات سراسری هاب انجمن‌ها (فقط یک ردیف): لینک گروه نمایندگان و متن خوش‌آمد."""

    reps_bale_url = models.URLField(
        blank=True, verbose_name="لینک گروه نمایندگان در بله"
    )
    reps_telegram_url = models.URLField(
        blank=True, verbose_name="لینک گروه نمایندگان در تلگرام"
    )
    welcome_text = models.TextField(
        blank=True,
        verbose_name="متن خوش‌آمد / راهنما",
        help_text="در صفحه‌ی ورود و پنل انجمن نمایش داده می‌شود.",
    )
    posts_enabled = models.BooleanField(
        default=False,
        verbose_name="پوستر و اطلاعیه‌ی انجمن‌ها فعال باشد",
        help_text="خاموش = در سایت و پنل «به‌زودی» نمایش داده می‌شود و هیچ انجمنی نمی‌تواند پوستر ثبت کند. داده‌های قبلی پاک نمی‌شوند.",
    )
    comments_enabled = models.BooleanField(
        default=False,
        verbose_name="گفت‌وگوی نمایندگان (نظر زیر پست‌ها) فعال باشد",
        help_text="خاموش = بخش گفت‌وگو «به‌زودی» نمایش داده می‌شود و نظر جدیدی ثبت نمی‌شود.",
    )
    collab_enabled = models.BooleanField(
        default=False,
        verbose_name="ارسال درخواست همکاری از پنل فعال باشد",
        help_text="خاموش = بخش درخواست همکاری در پنل «به‌زودی» نمایش داده می‌شود.",
    )
    comments_require_approval = models.BooleanField(
        default=False,
        verbose_name="نظرها قبل از نمایش تأیید ادمین بخواهند",
        help_text="اگر فعال باشد، نظر جدید «در انتظار تأیید» ثبت می‌شود و فقط پس از تأیید برای بقیه‌ی نمایندگان دیده می‌شود.",
    )

    class Meta:
        verbose_name = "تنظیمات هاب انجمن‌ها"
        verbose_name_plural = "تنظیمات هاب انجمن‌ها"

    def __str__(self):
        return "تنظیمات هاب انجمن‌ها"

    def save(self, *args, **kwargs):
        self.pk = 1  # singleton
        super().save(*args, **kwargs)

    @classmethod
    def current(cls):
        """تنظیمات فعلی یا None (بدون ساخت ردیف هنگام GET)."""
        return cls.objects.filter(pk=1).first()
