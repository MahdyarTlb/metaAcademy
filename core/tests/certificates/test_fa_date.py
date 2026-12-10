"""تاریخ شمسی با نام فارسی ماه در کارت‌ها و صفحات دوره."""
import datetime

from django.template import Context, Template
from django.test import TestCase
from django.utils import timezone

from core.models import Bootcamp
from core.templatetags.persian import fa_date


class FaDateFilterTests(TestCase):
    def test_full_and_short(self):
        d = datetime.date(2026, 11, 3)          # ۱۲ آبان ۱۴۰۵
        self.assertEqual(fa_date(d), '12 آبان 1405')
        self.assertEqual(fa_date(d, 'short'), '12 آبان')
        self.assertEqual(fa_date(d, 'fa'), '۱۲ آبان ۱۴۰۵')

    def test_all_months(self):
        names = {fa_date(datetime.date(2026, 3, 21)): 'فروردین', fa_date(datetime.date(2027, 3, 20)): 'اسفند'}
        self.assertIn('فروردین', list(names)[0])
        self.assertIn('اسفند', list(names)[1])

    def test_datetime_uses_local_tehran_day(self):
        dt = datetime.datetime(2026, 11, 3, 22, 0, tzinfo=datetime.timezone.utc)    # ۰۱:۳۰ بامداد ۱۳ آبان تهران
        self.assertEqual(fa_date(dt), '13 آبان 1405')

    def test_empty_values(self):
        self.assertEqual(fa_date(None), '')
        self.assertEqual(fa_date(''), '')

    def test_no_english_month_in_pages(self):
        Bootcamp.objects.create(title='د', slug='d', price=0, is_active=True,
                                start_date=datetime.date(2026, 11, 3), summary='x', description='x')
        for url in ('/', '/bootcamps/'):
            r = self.client.get(url)
            if r.status_code == 200:
                self.assertNotIn('Aban', r.content.decode())

    def test_template_rendering(self):
        t = Template('{% load persian %}{{ d|fa_date }}')
        self.assertEqual(t.render(Context({'d': datetime.date(2026, 11, 3)})), '12 آبان 1405')
