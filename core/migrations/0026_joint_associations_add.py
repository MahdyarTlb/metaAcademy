from django.db import migrations, models


class Migration(migrations.Migration):
    """گام ۱ از ۳: افزودن فیلد چندبه‌چند (موقتاً با related_name جدا) و نوع رویداد وبینار."""

    dependencies = [
        ("core", "0025_association_profile_moderation_hub"),
    ]

    operations = [
        migrations.AddField(
            model_name="bootcamp",
            name="associations",
            field=models.ManyToManyField(
                blank=True,
                related_name="bootcamps_m2m_tmp",
                to="core.association",
                verbose_name="انجمن‌های همکار",
            ),
        ),
        migrations.AddField(
            model_name="webinar",
            name="associations",
            field=models.ManyToManyField(
                blank=True,
                related_name="webinars_m2m_tmp",
                to="core.association",
                verbose_name="انجمن‌های همکار",
            ),
        ),
        migrations.AddField(
            model_name="webinar",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("webinar", "وبینار"),
                    ("workshop", "کارگاه"),
                    ("gamification_workshop", "کارگاه آشنایی با گیمیفیکیشن"),
                    ("startup_weekend", "استارتاپ‌ویکند"),
                    ("other", "رویداد"),
                ],
                default="webinar",
                max_length=24,
                verbose_name="نوع رویداد",
            ),
        ),
    ]
