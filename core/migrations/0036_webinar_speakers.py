import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """گام ۱ از ۲: ساخت جدول اساتید وبینار (چند استاد برای هر وبینار)."""

    dependencies = [
        ("core", "0035_alter_webinar_kind"),
    ]

    operations = [
        migrations.AlterField(
            model_name="webinar",
            name="speaker_name",
            field=models.CharField(
                blank=True,
                default="",
                max_length=100,
                verbose_name="نام استاد (قدیمی)",
            ),
        ),
        migrations.AlterField(
            model_name="webinar",
            name="speaker_title",
            field=models.CharField(
                blank=True,
                max_length=150,
                verbose_name="شغل / سمت استاد (قدیمی)",
            ),
        ),
        migrations.AlterField(
            model_name="webinar",
            name="speaker_bio",
            field=models.TextField(blank=True, verbose_name="معرفی استاد (قدیمی)"),
        ),
        migrations.AlterField(
            model_name="webinar",
            name="speaker_photo",
            field=models.ImageField(
                blank=True,
                null=True,
                upload_to="webinars/speakers/",
                verbose_name="عکس استاد (قدیمی)",
            ),
        ),
        migrations.CreateModel(
            name="WebinarSpeaker",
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
                ("name", models.CharField(max_length=100, verbose_name="نام استاد")),
                (
                    "title",
                    models.CharField(
                        blank=True, max_length=150, verbose_name="شغل / سمت"
                    ),
                ),
                (
                    "bio",
                    models.TextField(
                        blank=True,
                        help_text="تحصیلات، سوابق و توضیحات دیگر.",
                        verbose_name="معرفی",
                    ),
                ),
                (
                    "photo",
                    models.ImageField(
                        blank=True,
                        null=True,
                        upload_to="webinars/speakers/",
                        verbose_name="عکس",
                    ),
                ),
                (
                    "order",
                    models.PositiveSmallIntegerField(
                        default=0,
                        help_text="عدد کوچک‌تر زودتر نمایش داده می‌شود.",
                        verbose_name="ترتیب نمایش",
                    ),
                ),
                (
                    "webinar",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="speakers",
                        to="core.webinar",
                        verbose_name="وبینار",
                    ),
                ),
            ],
            options={
                "verbose_name": "استاد وبینار",
                "verbose_name_plural": "اساتید وبینار",
                "ordering": ["order", "id"],
            },
        ),
    ]
