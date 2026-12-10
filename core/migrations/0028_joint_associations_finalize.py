from django.db import migrations, models


class Migration(migrations.Migration):
    """گام ۳ از ۳: حذف FK قدیمی و نهایی‌کردن related_name فیلد چندبه‌چند."""

    dependencies = [
        ("core", "0027_joint_associations_copy"),
    ]

    operations = [
        migrations.RemoveField(model_name="bootcamp", name="association"),
        migrations.RemoveField(model_name="webinar", name="association"),
        migrations.AlterField(
            model_name="bootcamp",
            name="associations",
            field=models.ManyToManyField(
                blank=True,
                related_name="bootcamps",
                to="core.association",
                verbose_name="انجمن‌های همکار",
            ),
        ),
        migrations.AlterField(
            model_name="webinar",
            name="associations",
            field=models.ManyToManyField(
                blank=True,
                related_name="webinars",
                to="core.association",
                verbose_name="انجمن‌های همکار",
            ),
        ),
    ]
