import datetime
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from core.models import Bootcamp, Session


class SyllabusExpandTests(TestCase):
    """باگ قدیمی: «مشاهده‌ی همه‌ی جلسات» سقف ثابت ۵۰۰۰px داشت و در موبایل با ۴۰–۵۰ جلسه، جلسات آخر بریده می‌شدند."""

    def setUp(self):
        self.bc = Bootcamp.objects.create(title='دوره‌ی بلند', slug='long-demo', summary='s', description='d',
                                          price=0, is_active=True)
        for i in range(1, 61):
            Session.objects.create(bootcamp=self.bc, number=i, title=f'جلسه‌ی شماره {i} با عنوان نسبتاً بلند',
                                   date=datetime.date(2026, 1, 1) + datetime.timedelta(days=i))

    def test_all_sessions_are_in_the_page(self):
        r = self.client.get(reverse('core:bootcamp_detail', args=[self.bc.slug]))
        self.assertEqual(r.status_code, 200)
        for i in (1, 30, 60):
            self.assertContains(r, f'جلسه‌ی شماره {i} با عنوان')

    def test_expand_has_no_fixed_height_cap(self):
        html = (Path(settings.BASE_DIR) / 'templates' / 'bootcamp_detail.html').read_text(encoding='utf-8')
        self.assertNotIn('5000px', html)                 # سقف ثابت قدیمی
        self.assertIn('target.scrollHeight', html)       # ارتفاع از روی محتوای واقعی
        self.assertIn("maxHeight = 'none'", html)        # بعد از انیمیشن سقف برداشته می‌شود

    def test_grids_can_shrink_on_narrow_phones(self):
        """1fr به‌تنهایی min-content دارد و با دکمه‌ی nowrap در موبایل ۳۶۰px اسکرول افقی می‌ساخت؛ باید minmax(0, ...) باشد."""
        html = (Path(settings.BASE_DIR) / 'templates' / 'bootcamp_detail.html').read_text(encoding='utf-8')
        self.assertIn('grid-template-columns: minmax(0, 1fr) minmax(0, 1fr)', html)
        self.assertIn('grid-template-columns: minmax(0, 2fr) minmax(0, 1fr)', html)
        self.assertNotRegex(html, r'grid-template-columns:\s*1fr\s*;')
