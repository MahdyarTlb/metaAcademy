from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('core', '0044_remove_speed_badges')]

    operations = [
        migrations.RemoveField(model_name='challengeattempt', name='duration_sec'),
        migrations.RemoveField(model_name='quizattempt', name='duration_sec'),
        migrations.AlterField(
            model_name='badge',
            name='rule',
            field=models.CharField(
                choices=[
                    ('challenges_solved', 'تعداد مأموریت\u200cهای حل\u200cشده (مختلف)'),
                    ('challenges_no_hint', 'تعداد مأموریت\u200cهای حل\u200cشده بدون راهنما (مختلف)'),
                    ('quiz_correct', 'تعداد سوال\u200cهای کوییزِ درست\u200cجواب\u200cداده\u200cشده (مختلف)'),
                    ('quiz_completed', 'تعداد دفعاتی که یک کوییز را کامل درست زده'),
                    ('streak', 'تعداد روزهای پیاپی تمرین (بهترین streak)'),
                    ('total_xp', 'مجموع XP (سراسری)'),
                    ('level', 'رسیدن به سطح (سراسری)'),
                    ('mastery', 'درصد تسلط روی یک مفهوم'),
                    ('first_try', 'تعداد مأموریت\u200cهای حل\u200cشده در اولین تلاش'),
                    ('hard_solved', 'تعداد مأموریت\u200cهای «سخت» حل\u200cشده'),
                    ('persistence', 'تعداد مأموریت\u200cهایی که بعد از ۳ تلاش یا بیشتر حل شده'),
                    ('concepts_mastered', 'تعداد مفهوم\u200cهای مسلط\u200cشده (تسلط ۷۰٪ به بالا)'),
                ],
                default='challenges_solved',
                max_length=20,
                verbose_name='شرط دریافت',
            ),
        ),
    ]
