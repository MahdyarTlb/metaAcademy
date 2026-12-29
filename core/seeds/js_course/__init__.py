"""
دوره‌ی کامل جاوااسکریپت (۴۴ جلسه، هر جلسه یک مفهوم) برای seed.

مأموریت‌های جلسه‌های ۳۱ تا ۴۴ (DOM، رویداد، localStorage) روی مرورگر شبیه‌سازی‌شده
(static/js/gamify-dom.js) اجرا می‌شوند. برای افزودن محتوا فقط به فایل مربوطه یک مورد
اضافه کن.
"""
from . import c01_c11, c12_c21, c22_c30, c31_c44

LESSONS = c01_c11.LESSONS + c12_c21.LESSONS + c22_c30.LESSONS + c31_c44.LESSONS

# (slug, نام, پیش‌نیازها) — هر مفهوم پیش‌نیازِ مفهوم بعدی است
CONCEPTS = [(l['slug'], l['title'], [LESSONS[i - 1]['slug']] if i else [])
            for i, l in enumerate(LESSONS)]

# نام دسته → شماره‌ی آخرین جلسه‌ی آن (برای خلاصه‌ی نقشه‌ی مهارت‌ها)
_GROUPS = [('مبانی', 8), ('آرایه و آبجکت', 16), ('توابع', 21), ('شرط و حلقه', 27),
           ('متدهای آرایه', 30), ('DOM', 35), ('رویدادها', 40), ('ذخیره و پروژه', 44)]
GROUPS = {l['slug']: next(name for name, last in _GROUPS if n <= last)
          for n, l in enumerate(LESSONS, start=1)}

# (شماره، عنوان، توضیح، روز نسبت به امروز) — همه برگزار شده‌اند تا قابل امتحان باشند
SESSIONS = [(n, l['title'], l['blurb'], n - len(LESSONS) - 1) for n, l in enumerate(LESSONS, start=1)]

CHALLENGES = [dict(m, session=n, concept=l['slug'])
              for n, l in enumerate(LESSONS, start=1) for m in l['missions']]
QUESTIONS = [dict(q, session=n, concept=l['slug'])
             for n, l in enumerate(LESSONS, start=1) for q in l['quiz']]
