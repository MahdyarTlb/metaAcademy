import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """مرحله ۵: نظر زیر پست انجمن‌ها + گزینه‌ی «نظرها نیاز به تأیید ادمین دارند» در تنظیمات هاب."""

    dependencies = [
        ("core", "0030_association_slug_populate"),
    ]

    operations = [
        migrations.AddField(
            model_name="associationhubsettings",
            name="comments_require_approval",
            field=models.BooleanField(
                default=False,
                help_text="اگر فعال باشد، نظر جدید «در انتظار تأیید» ثبت می‌شود و فقط پس از تأیید برای بقیه‌ی نمایندگان دیده می‌شود.",
                verbose_name="نظرها قبل از نمایش تأیید ادمین بخواهند",
            ),
        ),
        migrations.CreateModel(
            name="AssociationPostComment",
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
                ("body", models.TextField(verbose_name="متن نظر")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "در انتظار تأیید"),
                            ("approved", "تأیید شده"),
                            ("rejected", "رد شده"),
                        ],
                        default="approved",
                        help_text="نظرها فقط برای نمایندگان واردشده قابل مشاهده‌اند.",
                        max_length=20,
                        verbose_name="وضعیت",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت"),
                ),
                (
                    "author",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="post_comments",
                        to="core.association",
                        verbose_name="انجمن نویسنده",
                    ),
                ),
                (
                    "post",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="comments",
                        to="core.associationpost",
                        verbose_name="پست",
                    ),
                ),
            ],
            options={
                "verbose_name": "نظر زیر پست انجمن",
                "verbose_name_plural": "نظرهای زیر پست‌های انجمن‌ها",
                "ordering": ["created_at"],
            },
        ),
    ]
