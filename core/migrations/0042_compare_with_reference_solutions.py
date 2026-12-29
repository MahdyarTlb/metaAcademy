from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [("core", "0041_challengetest_friendly_kinds")]

    operations = [
        migrations.AddField(
            model_name="challenge",
            name="sample_calls",
            field=models.TextField(
                blank=True,
                help_text="فقط برای مأموریت‌های تابع. هر خط یک فراخوانی، مثلاً sum(2, 3)",
                verbose_name="ورودی‌های نمونه‌ی تابع",
            ),
        ),
        migrations.CreateModel(
            name="ChallengeSolution",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.TextField(verbose_name="راه‌حل")),
                ("order", models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب")),
                ("challenge", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="extra_solutions", to="core.challenge", verbose_name="مأموریت")),
            ],
            options={
                "verbose_name": "راه‌حل مرجع دیگر",
                "verbose_name_plural": "راه‌حل‌های مرجع دیگر",
                "ordering": ["order", "id"],
            },
        ),
    ]
