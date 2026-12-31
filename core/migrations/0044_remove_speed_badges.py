from django.db import migrations


def remove_speed_badges(apps, schema_editor):
    """نشان‌های سرعت (و سابقه‌ی کسب آن‌ها) همراه تایمر حذف می‌شوند."""
    apps.get_model('core', 'Badge').objects.filter(rule='fast_solves').delete()


class Migration(migrations.Migration):

    dependencies = [('core', '0043_concept_group')]

    operations = [migrations.RunPython(remove_speed_badges, migrations.RunPython.noop)]
