from django.db import migrations, models


class Migration(migrations.Migration):
    """قابلیت‌های انجمن‌ها (پوستر، گفت‌وگو، درخواست همکاری) با کلید روشن/خاموش؛ پیش‌فرض: خاموش («به‌زودی»)."""

    dependencies = [
        ("core", "0033_webinar_hybrid_kind"),
    ]

    operations = [
        migrations.AddField(
            model_name="associationhubsettings",
            name="posts_enabled",
            field=models.BooleanField(
                default=False,
                help_text="خاموش = در سایت و پنل «به‌زودی» نمایش داده می‌شود و هیچ انجمنی نمی‌تواند پوستر ثبت کند. داده‌های قبلی پاک نمی‌شوند.",
                verbose_name="پوستر و اطلاعیه‌ی انجمن‌ها فعال باشد",
            ),
        ),
        migrations.AddField(
            model_name="associationhubsettings",
            name="comments_enabled",
            field=models.BooleanField(
                default=False,
                help_text="خاموش = بخش گفت‌وگو «به‌زودی» نمایش داده می‌شود و نظر جدیدی ثبت نمی‌شود.",
                verbose_name="گفت‌وگوی نمایندگان (نظر زیر پست‌ها) فعال باشد",
            ),
        ),
        migrations.AddField(
            model_name="associationhubsettings",
            name="collab_enabled",
            field=models.BooleanField(
                default=False,
                help_text="خاموش = بخش درخواست همکاری در پنل «به‌زودی» نمایش داده می‌شود.",
                verbose_name="ارسال درخواست همکاری از پنل فعال باشد",
            ),
        ),
    ]
