from django.db import migrations, models


class Migration(migrations.Migration):
    """مرحله ۶: محدودکردن کد تخفیف به دوره‌ها / وبینارهای مشخص (خالی = همه)."""

    dependencies = [
        ("core", "0031_association_post_comments"),
    ]

    operations = [
        migrations.AddField(
            model_name="discountcode",
            name="allowed_bootcamps",
            field=models.ManyToManyField(
                blank=True,
                help_text="خالی = همه‌ی دوره‌ها. فقط برای «کد دوره» معنی دارد.",
                related_name="restricted_discount_codes",
                to="core.bootcamp",
                verbose_name="فقط برای این دوره‌ها",
            ),
        ),
        migrations.AddField(
            model_name="discountcode",
            name="allowed_webinars",
            field=models.ManyToManyField(
                blank=True,
                help_text="خالی = همه‌ی وبینارها. فقط برای «کد وبینار» معنی دارد.",
                related_name="restricted_discount_codes",
                to="core.webinar",
                verbose_name="فقط برای این وبینارها / رویدادها",
            ),
        ),
    ]
