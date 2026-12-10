from django.db import migrations


def copy_fk_to_m2m(apps, schema_editor):
    """انجمن همکارِ قبلی (FK) هر بوت‌کمپ/وبینار را به فیلد چندبه‌چند منتقل می‌کند."""
    for model_name in ("Bootcamp", "Webinar"):
        Model = apps.get_model("core", model_name)
        for obj in Model.objects.exclude(association__isnull=True).iterator():
            obj.associations.add(obj.association_id)


def copy_m2m_to_fk(apps, schema_editor):
    """برگشت: اولین انجمن همکار (بر اساس id) به FK برمی‌گردد."""
    for model_name in ("Bootcamp", "Webinar"):
        Model = apps.get_model("core", model_name)
        for obj in Model.objects.all().iterator():
            first = obj.associations.order_by("pk").first()
            if first is not None:
                Model.objects.filter(pk=obj.pk).update(association_id=first.pk)


class Migration(migrations.Migration):
    """گام ۲ از ۳: انتقال داده (در تراکنش جدا از تغییرات ساختاری)."""

    dependencies = [
        ("core", "0026_joint_associations_add"),
    ]

    operations = [
        migrations.RunPython(copy_fk_to_m2m, copy_m2m_to_fk),
    ]
