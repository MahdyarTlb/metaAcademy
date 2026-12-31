from django.db import migrations

# آیکن نشان‌های سطح با آیکن گروهِ همان سطح هماهنگ می‌شود.
ICONS = {
    'level-3': ('🐍', '🧭'),
    'level-5': ('🐲', '🔍'),
    'level-8': ('👑', '🔍'),
}


def change(apps, schema_editor):
    Badge = apps.get_model('core', 'Badge')
    for code, (old, new) in ICONS.items():
        # اگر ادمین آیکن را دستی عوض کرده باشد، دست نمی‌خورد
        Badge.objects.filter(code=code, icon=old).update(icon=new)


class Migration(migrations.Migration):

    dependencies = [('core', '0046_rename_level_badges')]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
