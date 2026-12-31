from django.db import migrations

# نام نشان‌های سطح با عنوان‌های جدید سطح‌ها هماهنگ می‌شود.
RENAMES = {
    'level-3': ('مار جوان', 'کاوشگر'),
    'level-5': ('اژدها', 'پیشرو'),
    'level-8': ('پادشاه', 'مهارت‌جو'),
}


def rename(apps, schema_editor):
    Badge = apps.get_model('core', 'Badge')
    for code, (old, new) in RENAMES.items():
        # اگر ادمین نام را دستی عوض کرده باشد، دست نمی‌خورد
        Badge.objects.filter(code=code, title=old).update(title=new)


class Migration(migrations.Migration):

    dependencies = [('core', '0045_remove_duration_sec')]

    operations = [migrations.RunPython(rename, migrations.RunPython.noop)]
