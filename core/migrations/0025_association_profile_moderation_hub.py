import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0024_association_portal_and_hub"),
    ]

    operations = [
        # ---- پروفایل انجمن ----
        migrations.AddField(
            model_name="association",
            name="description",
            field=models.TextField(
                blank=True,
                help_text="در فهرست عمومی انجمن‌ها نمایش داده می‌شود (فقط ادمین ویرایش می‌کند).",
                verbose_name="معرفی کوتاه انجمن",
            ),
        ),
        migrations.AddField(
            model_name="association",
            name="logo",
            field=models.ImageField(
                blank=True,
                null=True,
                upload_to="association_logos/",
                verbose_name="لوگو",
            ),
        ),
        migrations.AddField(
            model_name="association",
            name="telegram_url",
            field=models.URLField(blank=True, verbose_name="لینک تلگرام"),
        ),
        migrations.AddField(
            model_name="association",
            name="bale_url",
            field=models.URLField(blank=True, verbose_name="لینک بله"),
        ),
        migrations.AddField(
            model_name="association",
            name="instagram_url",
            field=models.URLField(blank=True, verbose_name="لینک اینستاگرام"),
        ),
        migrations.AddField(
            model_name="association",
            name="website_url",
            field=models.URLField(blank=True, verbose_name="وب‌سایت"),
        ),
        # ---- تأیید ادمین برای پست‌ها (پست‌های موجود هم «در انتظار تأیید» می‌شوند) ----
        migrations.AlterField(
            model_name="associationpost",
            name="is_published",
            field=models.BooleanField(
                default=True,
                help_text="نماینده می‌تواند پست تأییدشده را موقتاً مخفی کند. نمایش عمومی فقط با «تأیید شده» + «منتشر شده» است.",
                verbose_name="منتشر شده",
            ),
        ),
        migrations.AddField(
            model_name="associationpost",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "در انتظار تأیید"),
                    ("approved", "تأیید شده"),
                    ("rejected", "رد شده"),
                ],
                default="pending",
                help_text="هیچ پستی بدون تأیید مدیر سایت نمایش عمومی ندارد.",
                max_length=20,
                verbose_name="وضعیت تأیید",
            ),
        ),
        migrations.AddField(
            model_name="associationpost",
            name="rejection_reason",
            field=models.TextField(
                blank=True,
                help_text="برای نماینده انجمن نمایش داده می‌شود.",
                verbose_name="دلیل رد",
            ),
        ),
        migrations.AddField(
            model_name="associationpost",
            name="reviewed_at",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="زمان بررسی"
            ),
        ),
        migrations.AddField(
            model_name="associationpost",
            name="reviewed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="reviewed_association_posts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="بررسی‌شده توسط",
            ),
        ),
        # ---- موضوع‌های جدید درخواست همکاری ----
        migrations.AlterField(
            model_name="associationcollaborationrequest",
            name="topic",
            field=models.CharField(
                choices=[
                    ("joint_course", "برگزاری دوره یا بوت‌کمپ مشترک"),
                    ("workshop_event", "برگزاری کارگاه یا رویداد مشترک (وبینار)"),
                    ("gamification_workshop", "کارگاه آشنایی با گیمیفیکیشن در آموزش"),
                    ("content_coop", "همکاری در تولید محتوای آموزشی تعاملی"),
                    ("startup_weekend", "برگزاری استارتاپ‌ویکند یا رویداد مشترک"),
                    ("perk_request", "درخواست تخفیف یا امتیاز ویژه برای اعضای انجمن"),
                ],
                default="workshop_event",
                max_length=32,
                verbose_name="محور همکاری",
            ),
        ),
        # ---- تنظیمات هاب ----
        migrations.CreateModel(
            name="AssociationHubSettings",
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
                (
                    "reps_bale_url",
                    models.URLField(
                        blank=True, verbose_name="لینک گروه نمایندگان در بله"
                    ),
                ),
                (
                    "reps_telegram_url",
                    models.URLField(
                        blank=True, verbose_name="لینک گروه نمایندگان در تلگرام"
                    ),
                ),
                (
                    "welcome_text",
                    models.TextField(
                        blank=True,
                        help_text="در صفحه‌ی ورود و پنل انجمن نمایش داده می‌شود.",
                        verbose_name="متن خوش‌آمد / راهنما",
                    ),
                ),
            ],
            options={
                "verbose_name": "تنظیمات هاب انجمن‌ها",
                "verbose_name_plural": "تنظیمات هاب انجمن‌ها",
            },
        ),
    ]
