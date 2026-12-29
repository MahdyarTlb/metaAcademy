from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0042_compare_with_reference_solutions"),
    ]

    operations = [
        migrations.AddField(
            model_name="concept",
            name="group",
            field=models.CharField(
                blank=True,
                help_text="برای خلاصه‌کردن نقشه‌ی مهارت‌ها وقتی مفهوم‌ها زیادند. مثلاً: توابع",
                max_length=40,
                verbose_name="دسته",
            ),
        ),
    ]
