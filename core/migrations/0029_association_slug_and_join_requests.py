import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """مرحله ۴ — گام ۱ از ۲: فیلد slug انجمن + مدل درخواست عضویت انجمن."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0028_joint_associations_finalize"),
    ]

    operations = [
        migrations.AddField(
            model_name="association",
            name="slug",
            field=models.SlugField(
                allow_unicode=True,
                blank=True,
                help_text="خودکار از نام ساخته می‌شود؛ در صورت نیاز می‌توانید تغییر دهید.",
                max_length=80,
                null=True,
                unique=True,
                verbose_name="نشانی صفحه (slug)",
            ),
        ),
        migrations.CreateModel(
            name="AssociationJoinRequest",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=150, verbose_name="نام انجمن")),
                (
                    "organization",
                    models.CharField(
                        blank=True, max_length=150, verbose_name="دانشگاه / سازمان"
                    ),
                ),
                (
                    "city",
                    models.CharField(blank=True, max_length=100, verbose_name="شهر"),
                ),
                (
                    "contact_name",
                    models.CharField(max_length=100, verbose_name="نام نماینده"),
                ),
                (
                    "contact_phone",
                    models.CharField(
                        help_text="با این شماره وارد پنل انجمن می‌شوید.",
                        max_length=11,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="شماره تلفن صحیح نیست، حتما با اعداد انگلیسی وارد کنید.",
                                regex="^09\\d{9}$",
                            )
                        ],
                        verbose_name="موبایل نماینده",
                    ),
                ),
                (
                    "contact_email",
                    models.EmailField(
                        blank=True, max_length=254, verbose_name="ایمیل نماینده"
                    ),
                ),
                (
                    "description",
                    models.TextField(blank=True, verbose_name="معرفی کوتاه انجمن"),
                ),
                (
                    "telegram_url",
                    models.URLField(
                        blank=True, verbose_name="لینک تلگرام یا کانال انجمن"
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "در انتظار بررسی"),
                            ("approved", "تأیید شد و انجمن ساخته شد"),
                            ("rejected", "رد شد"),
                        ],
                        default="pending",
                        max_length=20,
                        verbose_name="وضعیت",
                    ),
                ),
                (
                    "admin_note",
                    models.TextField(blank=True, verbose_name="یادداشت ادمین"),
                ),
                (
                    "reviewed_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="زمان بررسی"
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        auto_now_add=True, verbose_name="تاریخ درخواست"
                    ),
                ),
                (
                    "association",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="join_requests",
                        to="core.association",
                        verbose_name="انجمن ساخته‌شده",
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_association_join_requests",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="بررسی‌شده توسط",
                    ),
                ),
            ],
            options={
                "verbose_name": "درخواست عضویت انجمن",
                "verbose_name_plural": "درخواست‌های عضویت انجمن‌ها",
                "ordering": ["-created_at"],
            },
        ),
    ]
