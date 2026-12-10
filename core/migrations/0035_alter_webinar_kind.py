from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0034_hub_feature_flags"),
    ]

    operations = [
        migrations.AlterField(
            model_name="webinar",
            name="kind",
            field=models.CharField(
                choices=[
                    ("in_person", "حضوری"),
                    ("online", "آنلاین"),
                    ("hybrid", "ترکیبی (حضوری + آنلاین)"),
                ],
                default="online",
                max_length=10,
                verbose_name="نوع برگزاری",
            ),
        ),
    ]
