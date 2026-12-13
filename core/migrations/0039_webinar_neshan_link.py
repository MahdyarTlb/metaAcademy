from django.db import migrations, models


class Migration(migrations.Migration):
    """لینک نشان که ادمین دستی می‌گذارد (دکمه‌ی مسیریابی و iframe)."""

    dependencies = [
        ("core", "0038_webinar_venue_coordinates"),
    ]

    operations = [
        migrations.AddField(
            model_name="webinar",
            name="neshan_link",
            field=models.URLField(
                blank=True,
                help_text="لینک اشتراک‌گذاری مکان از نشان؛ مثال: https://nshn.ir/xxxxxxxx — دکمه‌ی «مسیریابی با نشان» "
                "و نقشه‌ی صفحه دقیقاً از همین لینک ساخته می‌شود. اگر خالی باشد از مختصات (پایین) استفاده می‌شود.",
                max_length=300,
                verbose_name="لینک نشان (برای دکمه و نقشه)",
            ),
        ),
        migrations.AddField(
            model_name="webinar",
            name="neshan_embed_url",
            field=models.URLField(
                blank=True,
                help_text="فقط اگر نقشه با «لینک نشان» بالا در صفحه نمایش داده نشد: از گزینه‌ی جاسازی (embed) نشان، "
                "مقدار src کد iframe را اینجا بگذارید.",
                max_length=500,
                verbose_name="آدرس iframe نشان (اختیاری)",
            ),
        ),
    ]
