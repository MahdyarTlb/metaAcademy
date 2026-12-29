from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("core", "0040_paymentrequest_verbose_names")]

    operations = [
        migrations.AlterField(
            model_name="challengetest",
            name="kind",
            field=models.CharField(
        max_length=20, choices=[('log_line', 'console.log: خط شماره\u200cی N برابر باشد با'), ('log_has', 'console.log: یکی از خط\u200cها برابر باشد با'), ('log_count', 'console.log: تعداد خط\u200cها'), ('var', 'متغیر: مقدار'), ('var_type', 'متغیر: نوع'), ('prop', 'آبجکت: مقدار یک ویژگی'), ('length', 'آرایه یا رشته: طول'), ('includes', 'آرایه یا رشته: شامل باشد'), ('simple', 'تابع: خروجی'), ('func_type', 'تابع: نوع خروجی'), ('func_exists', 'تابع: تعریف شده باشد'), ('throws', 'تابع: خطا بدهد (throw)'), ('uses', 'ساختار کد: باید استفاده شود'), ('not_uses', 'ساختار کد: نباید استفاده شود'), ('code', 'پیشرفته: کد تست (JavaScript)')], default="code", verbose_name="نوع تست"
    ),
        ),
        migrations.AlterField(
            model_name="challengetest",
            name="func_name",
            field=models.CharField(
        max_length=60, blank=True, verbose_name="نام متغیر یا تابع"
    ),
        ),
        migrations.AlterField(
            model_name="challengetest",
            name="args_json",
            field=models.CharField(
        max_length=300,
        blank=True,
        default="[]",
        verbose_name="ورودی‌های تابع",
        help_text='با ویرگول جدا کن: 2, 3 یا "علی". برای یک ورودیِ آرایه: [[1, 2]]',
    ),
        ),
        migrations.AlterField(
            model_name="challengetest",
            name="expected_json",
            field=models.CharField(
        max_length=300,
        blank=True,
        verbose_name="مقدار مورد انتظار",
        help_text="متن را بدون کوتیشن بنویس (نوع مقدار: متن).",
    ),
        ),
        migrations.AddField(
            model_name="challengetest",
            name="prop_name",
            field=models.CharField(
        max_length=60, blank=True, verbose_name="نام ویژگی",
        help_text="مثلاً name یا address.city",
    ),
        ),
        migrations.AddField(
            model_name="challengetest",
            name="position",
            field=models.PositiveSmallIntegerField(default=1, verbose_name="شماره‌ی خط console.log"),
        ),
        migrations.AddField(
            model_name="challengetest",
            name="value_type",
            field=models.CharField(
        max_length=10, choices=[('auto', 'تشخیص خودکار'), ('text', 'متن'), ('number', 'عدد'), ('bool', 'درست / غلط'), ('json', 'آرایه یا آبجکت (JSON)'), ('null', 'null'), ('undefined', 'undefined')], default="auto", verbose_name="نوع مقدار"
    ),
        ),
        migrations.AddField(
            model_name="challengetest",
            name="type_name",
            field=models.CharField(
        max_length=10, choices=[('number', 'عدد (number)'), ('string', 'رشته (string)'), ('boolean', 'بولین (boolean)'), ('array', 'آرایه (array)'), ('object', 'آبجکت (object)'), ('function', 'تابع (function)'), ('undefined', 'undefined'), ('null', 'null')], blank=True, verbose_name="نوع مورد انتظار"
    ),
        ),
        migrations.AddField(
            model_name="challengetest",
            name="keyword",
            field=models.CharField(
        max_length=10, choices=[('const', 'const'), ('let', 'let'), ('var', 'var'), ('if', 'if'), ('else', 'else'), ('switch', 'switch'), ('for', 'for'), ('while', 'while'), ('function', 'function'), ('arrow', 'تابع پیکانی =>'), ('return', 'return'), ('template', 'template literal (بک\u200cتیک)'), ('map', '.map()'), ('filter', '.filter()'), ('reduce', '.reduce()'), ('forEach', '.forEach()')], blank=True, verbose_name="دستور"
    ),
        ),
    ]
