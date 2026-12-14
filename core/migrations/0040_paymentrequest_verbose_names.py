from django.db import migrations


class Migration(migrations.Migration):
    """فقط نام نمایشی: «پرداخت‌های مدرک» (این مدل پرداخت پول مدرک است، نه پول دوره)."""

    dependencies = [
        ("core", "0039_webinar_neshan_link"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="paymentrequest",
            options={"verbose_name": "پرداخت مدرک", "verbose_name_plural": "پرداخت‌های مدرک"},
        ),
    ]
