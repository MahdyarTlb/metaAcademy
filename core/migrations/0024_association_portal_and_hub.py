from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0023_associations"),
    ]

    operations = [
        migrations.AddField(
            model_name="bootcamp",
            name="association",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="bootcamps",
                to="core.association",
                verbose_name="انجمن همکار",
            ),
        ),
        migrations.AddField(
            model_name="webinar",
            name="association",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="webinars",
                to="core.association",
                verbose_name="انجمن همکار",
            ),
        ),
        migrations.CreateModel(
            name="AssociationPost",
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
                    "kind",
                    models.CharField(
                        choices=[
                            ("poster", "پوستر"),
                            ("announcement", "اطلاعیه"),
                            ("promo", "معرفی و تبلیغ"),
                        ],
                        default="poster",
                        max_length=20,
                        verbose_name="نوع محتوا",
                    ),
                ),
                ("title", models.CharField(max_length=200, verbose_name="عنوان")),
                ("body", models.TextField(verbose_name="توضیحات")),
                (
                    "poster_image",
                    models.ImageField(
                        blank=True,
                        null=True,
                        upload_to="association_posts/",
                        verbose_name="تصویر پوستر",
                    ),
                ),
                (
                    "external_url",
                    models.URLField(blank=True, verbose_name="لینک مرتبط"),
                ),
                (
                    "is_published",
                    models.BooleanField(default=True, verbose_name="منتشر شده"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت"),
                ),
                (
                    "association",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="posts",
                        to="core.association",
                        verbose_name="انجمن",
                    ),
                ),
            ],
            options={
                "verbose_name": "پوستر / اطلاعیه انجمن",
                "verbose_name_plural": "پوسترها و اطلاعیه‌های انجمن‌ها",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="AssociationCollaborationRequest",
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
                    "topic",
                    models.CharField(
                        choices=[
                            ("joint_course", "برگزاری دوره یا بوت‌کمپ مشترک"),
                            (
                                "workshop_event",
                                "برگزاری کارگاه یا رویداد مشترک (وبینار)",
                            ),
                            (
                                "gamification_workshop",
                                "کارگاه آشنایی با گیمیفیکیشن در آموزش",
                            ),
                            ("content_coop", "همکاری در تولید محتوای آموزشی تعاملی"),
                        ],
                        default="workshop_event",
                        max_length=32,
                        verbose_name="محور همکاری",
                    ),
                ),
                (
                    "title",
                    models.CharField(max_length=200, verbose_name="عنوان پیشنهاد"),
                ),
                (
                    "description",
                    models.TextField(verbose_name="جزئیات و زمان‌بندی پیشنهادی"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "در انتظار بررسی"),
                            ("in_review", "در حال بررسی"),
                            ("approved", "تأیید شده"),
                            ("declined", "رد شده"),
                        ],
                        default="pending",
                        max_length=20,
                        verbose_name="وضعیت",
                    ),
                ),
                (
                    "admin_reply",
                    models.TextField(blank=True, verbose_name="پاسخ تیم پارس ایکس"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ارسال"),
                ),
                (
                    "association",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="collaboration_requests",
                        to="core.association",
                        verbose_name="انجمن",
                    ),
                ),
            ],
            options={
                "verbose_name": "درخواست همکاری انجمن",
                "verbose_name_plural": "درخواست‌های همکاری انجمن‌ها",
                "ordering": ["-created_at"],
            },
        ),
    ]
