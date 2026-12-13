from django.db import migrations


def copy_single_speaker(apps, schema_editor):
    """استادِ قدیمیِ هر وبینار را به جدول اساتید منتقل می‌کند و فیلدهای قدیمی را خالی می‌کند."""
    Webinar = apps.get_model("core", "Webinar")
    WebinarSpeaker = apps.get_model("core", "WebinarSpeaker")
    for w in Webinar.objects.exclude(speaker_name="").iterator():
        if WebinarSpeaker.objects.filter(webinar_id=w.pk).exists():
            continue
        photo_name = w.speaker_photo.name if w.speaker_photo else None
        WebinarSpeaker.objects.create(
            webinar_id=w.pk,
            name=w.speaker_name,
            title=w.speaker_title,
            bio=w.speaker_bio,
            photo=photo_name,
            order=0,
        )
        Webinar.objects.filter(pk=w.pk).update(
            speaker_name="", speaker_title="", speaker_bio="", speaker_photo=None
        )


def restore_first_speaker(apps, schema_editor):
    """برگشت: اولین استاد (بر اساس ترتیب) دوباره در فیلدهای قدیمی وبینار نوشته می‌شود."""
    Webinar = apps.get_model("core", "Webinar")
    WebinarSpeaker = apps.get_model("core", "WebinarSpeaker")
    for w in Webinar.objects.all().iterator():
        first = (
            WebinarSpeaker.objects.filter(webinar_id=w.pk).order_by("order", "id").first()
        )
        if first is not None:
            Webinar.objects.filter(pk=w.pk).update(
                speaker_name=first.name,
                speaker_title=first.title,
                speaker_bio=first.bio,
                speaker_photo=first.photo.name if first.photo else None,
            )


class Migration(migrations.Migration):
    """گام ۲ از ۲: انتقال داده (جدا از تغییرات ساختاری، مثل مایگریشن‌های ۰۰۲۶ تا ۰۰۲۸)."""

    dependencies = [
        ("core", "0036_webinar_speakers"),
    ]

    operations = [
        migrations.RunPython(copy_single_speaker, restore_first_speaker),
    ]
