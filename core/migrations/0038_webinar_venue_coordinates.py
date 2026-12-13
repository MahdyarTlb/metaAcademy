import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    """مختصات محل برگزاری (برای دکمه‌ی مسیریابی با نشان)."""

    dependencies = [
        ("core", "0037_webinar_speakers_copy"),
    ]

    operations = [
        migrations.AddField(
            model_name="webinar",
            name="venue_lat",
            field=models.DecimalField(
                blank=True,
                decimal_places=6,
                help_text="برای دکمه‌ی «مسیریابی با نشان». در نقشه‌ی نشان روی محل بزنید و مختصات را کپی کنید؛ "
                "عدد اول (عرض) برای ایران حدود ۲۵ تا ۴۰ است. مثال: 35.700000",
                max_digits=9,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(-90),
                    django.core.validators.MaxValueValidator(90),
                ],
                verbose_name="عرض جغرافیایی (lat)",
            ),
        ),
        migrations.AddField(
            model_name="webinar",
            name="venue_lng",
            field=models.DecimalField(
                blank=True,
                decimal_places=6,
                help_text="عدد دوم مختصات؛ برای ایران حدود ۴۴ تا ۶۴. مثال: 51.400000",
                max_digits=9,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(-180),
                    django.core.validators.MaxValueValidator(180),
                ],
                verbose_name="طول جغرافیایی (lng)",
            ),
        ),
    ]
