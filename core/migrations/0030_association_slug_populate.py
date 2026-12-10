from django.db import migrations
from django.utils.text import slugify

RESERVED = {"login", "logout", "panel", "join"}


def populate_slugs(apps, schema_editor):
    """برای انجمن‌های موجود (بدون slug) نشانی یکتا از نام می‌سازد."""
    Association = apps.get_model("core", "Association")
    taken = set(
        Association.objects.exclude(slug__isnull=True).values_list("slug", flat=True)
    )
    for assoc in Association.objects.filter(slug__isnull=True).order_by("pk"):
        base = slugify(assoc.name or "", allow_unicode=True)[:70].strip("-") or "association"
        if base in RESERVED:
            base = f"{base}-assoc"
        slug, n = base, 2
        while slug in taken:
            slug = f"{base}-{n}"
            n += 1
        taken.add(slug)
        Association.objects.filter(pk=assoc.pk).update(slug=slug)


class Migration(migrations.Migration):
    """مرحله ۴ — گام ۲ از ۲: ساخت slug برای انجمن‌های موجود (تراکنش جدا)."""

    dependencies = [
        ("core", "0029_association_slug_and_join_requests"),
    ]

    operations = [
        migrations.RunPython(populate_slugs, migrations.RunPython.noop),
    ]
