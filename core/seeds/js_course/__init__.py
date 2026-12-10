"""
دوره‌ی کامل جاوااسکریپت (۱۰ جلسه) برای seed.

هر جلسه یک «ماجرا» دارد و مأموریت‌ها و کوییزهایش در همان فضا نوشته شده‌اند.
ساختار داده‌ها همان است که seed_gamify_demo می‌خواند؛ برای افزودن محتوا فقط به
فایل جلسه‌ی مربوطه یک مورد اضافه کن.
"""
from .base import CONCEPTS, SESSIONS  # noqa: F401
from . import s01_s03, s04_s06, s07_s10

CHALLENGES = s01_s03.CHALLENGES + s04_s06.CHALLENGES + s07_s10.CHALLENGES
QUESTIONS = s01_s03.QUESTIONS + s04_s06.QUESTIONS + s07_s10.QUESTIONS
